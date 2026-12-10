// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {Call, IERC165, ISponsor, PaymentContext} from "../src/interfaces/ISponsor.sol";
import {ISponsorRegistry} from "../src/interfaces/ISponsorRegistry.sol";
import {GasGuardSponsor} from "../src/GasGuardSponsor.sol";
import {ReferenceCounter} from "../src/ReferenceCounter.sol";

contract MockSponsorRegistry is ISponsorRegistry {
    mapping(address => uint256) public locked;
    mapping(address => uint256) public maxGasPrices;
    mapping(address => uint256) public pendingAmt;
    mapping(address => uint64) public pendingTime;

    function lock() external payable override {
        _probe(msg.sender);
        locked[msg.sender] += msg.value;
    }

    function lockFor(address payer) external payable override {
        _probe(payer);
        locked[payer] += msg.value;
    }

    function setMaxGasPrice(uint256 maxGasPrice) external override {
        maxGasPrices[msg.sender] = maxGasPrice;
    }

    function withdraw(uint256 amount) external override {
        locked[msg.sender] -= amount;
        pendingAmt[msg.sender] += amount;
        pendingTime[msg.sender] = uint64(block.timestamp + 1 days);
    }

    function claim() external override {
        uint256 amt = pendingAmt[msg.sender];
        pendingAmt[msg.sender] = 0;
        (bool ok,) = msg.sender.call{value: amt}("");
        require(ok, "claim failed");
    }

    function lockedBalanceOf(address payer) external view override returns (uint256) {
        return locked[payer];
    }

    function maxGasPriceOf(address payer) external view override returns (uint256) {
        return maxGasPrices[payer];
    }

    function withdrawalOf(address payer) external view override returns (uint256, uint64) {
        return (pendingAmt[payer], pendingTime[payer]);
    }

    function cfg() external pure override returns (address) {
        return address(0x3100);
    }

    function paused() external pure override returns (bool) {
        return false;
    }

    function _probe(address payer) internal view {
        if (payer.code.length == 0) return;
        IERC165 erc165 = IERC165(payer);
        require(erc165.supportsInterface(0x01ffc9a7), "ERC165 false");
        require(!erc165.supportsInterface(0xffffffff), "ERC165 0xffffffff true");
        require(erc165.supportsInterface(0x1e0cf379), "ISponsor false");
    }
}

contract GasGuardSponsorTest is Test {
    GasGuardSponsor public sponsor;
    ReferenceCounter public counter;
    MockSponsorRegistry public registry;

    uint256 internal voucherPk = 0xA11CE;
    address internal voucherSigner;
    address internal owner = address(this);
    address internal accountA = address(0xAAA1);
    address internal accountB = address(0xBBB2);
    address internal accountC = address(0xCCC3);

    function setUp() public {
        vm.warp(1_796_640_000);
        voucherSigner = vm.addr(voucherPk);
        registry = new MockSponsorRegistry();
        counter = new ReferenceCounter();
        sponsor = new GasGuardSponsor(owner, address(registry), voucherSigner, 50 gwei, 10 gwei);

        sponsor.setCallPolicy(
            address(counter),
            ReferenceCounter.execute.selector,
            true,
            300_000,
            0,
            false,
            false
        );
        sponsor.setQuota(accountA, 5, 0);
        sponsor.setQuota(accountB, 5, 0);
        // accountC intentionally has 0 quota
    }

    function _ctx(
        address sender,
        uint64 nonce,
        address target,
        uint256 value,
        bytes memory data,
        uint64 gasLimit,
        bytes memory payerData
    ) internal view returns (PaymentContext memory) {
        Call[] memory calls = new Call[](1);
        calls[0] = Call({to: target, value: value, data: data});
        return PaymentContext({
            chainId: block.chainid,
            sender: sender,
            nonce: nonce,
            gasLimit: gasLimit,
            maxFeePerGas: 10 gwei,
            maxPriorityFeePerGas: 1 gwei,
            calls: calls,
            payerData: payerData
        });
    }

    function _signVoucher(
        address sender,
        uint64 nonce,
        address target,
        bytes4 selector,
        uint256 value,
        uint64 maxGas,
        uint64 deadline,
        uint64 voucherId
    ) internal view returns (bytes memory) {
        bytes32 digest = sponsor.computeVoucherDigest(
            sender, nonce, target, selector, value, maxGas, deadline, voucherId
        );
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(voucherPk, digest);
        bytes memory sig = abi.encodePacked(r, s, v);
        return abi.encode(deadline, maxGas, voucherId, sig);
    }

    function test_ExactWillPaySelectorAndERC165Probes() public {
        assertEq(ISponsor.willPay.selector, bytes4(0x1e0cf379));
        assertTrue(sponsor.supportsInterface(0x01ffc9a7));
        assertTrue(sponsor.supportsInterface(0x1e0cf379));
        assertFalse(sponsor.supportsInterface(0xffffffff));
        assertFalse(sponsor.supportsInterface(0xdeadbeef));

        // Live SponsorRegistry ERC-165 probe check on deposit
        sponsor.fundAndLock{value: 1 ether}();
        assertEq(sponsor.lockedBalance(), 1 ether);
    }

    function test_BoundaryA_VoucherSpoofingBlockedAndQuotasUntouched() public {
        bytes memory voucherA = _signVoucher(
            accountA,
            0,
            address(counter),
            ReferenceCounter.execute.selector,
            0,
            250_000,
            uint64(block.timestamp + 1 hours),
            42
        );

        // Account C replays Account A's valid voucher in payerData
        PaymentContext memory spoofCtx = _ctx(
            accountC,
            0,
            address(counter),
            0,
            abi.encodeCall(ReferenceCounter.execute, (42)),
            200_000,
            voucherA
        );

        // Give C quota temporarily too — even with quota, voucher bound to A must reject C!
        sponsor.setQuota(accountC, 2, 0);
        (bool simOk, GasGuardSponsor.RejectReason reason) = sponsor.simulateWillPay(spoofCtx);
        assertFalse(simOk);
        assertEq(uint256(reason), uint256(GasGuardSponsor.RejectReason.InvalidVoucherSigner));

        vm.prank(accountC);
        assertFalse(sponsor.willPay(spoofCtx));

        // Account A and Account B quotas remain 100% untouched
        assertEq(sponsor.quotaOf(accountA).remaining, 5);
        assertEq(sponsor.quotaOf(accountB).remaining, 5);
        assertEq(sponsor.quotaOf(accountC).remaining, 2);
        assertFalse(sponsor.usedVouchers(42));

        // Account A using its own voucher succeeds
        PaymentContext memory validCtxA = _ctx(
            accountA,
            0,
            address(counter),
            0,
            abi.encodeCall(ReferenceCounter.execute, (42)),
            200_000,
            voucherA
        );
        vm.prank(accountA);
        assertTrue(sponsor.willPay(validCtxA));
        assertEq(sponsor.quotaOf(accountA).remaining, 4);
        assertEq(sponsor.quotaOf(accountB).remaining, 5);
        assertTrue(sponsor.usedVouchers(42));
    }

    function test_BoundaryA_SelectorTargetValueAndGasCapIsolation() public {
        // 1. Disallowed selector (forbiddenAction)
        PaymentContext memory badSelector = _ctx(
            accountA, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.forbiddenAction, (1)), 150_000, ""
        );
        (bool ok1, GasGuardSponsor.RejectReason r1) = sponsor.simulateWillPay(badSelector);
        assertFalse(ok1);
        assertEq(uint256(r1), uint256(GasGuardSponsor.RejectReason.TargetOrSelectorNotAllowed));
        vm.prank(accountA);
        assertFalse(sponsor.willPay(badSelector));

        // 2. Nonzero value exceeds maxValue (0)
        PaymentContext memory badVal = _ctx(
            accountA, 0, address(counter), 1 wei, abi.encodeCall(ReferenceCounter.execute, (1)), 150_000, ""
        );
        (bool ok2, GasGuardSponsor.RejectReason r2) = sponsor.simulateWillPay(badVal);
        assertFalse(ok2);
        assertEq(uint256(r2), uint256(GasGuardSponsor.RejectReason.ValueExceedsPolicy));

        // 3. Over-cap gasLimit (> 300_000)
        PaymentContext memory badGas = _ctx(
            accountA, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.execute, (1)), 300_001, ""
        );
        (bool ok3, GasGuardSponsor.RejectReason r3) = sponsor.simulateWillPay(badGas);
        assertFalse(ok3);
        assertEq(uint256(r3), uint256(GasGuardSponsor.RejectReason.GasLimitExceedsPolicy));

        // Quotas untouched
        assertEq(sponsor.quotaOf(accountA).remaining, 5);
        assertEq(sponsor.quotaOf(accountB).remaining, 5);
    }

    function test_BoundaryB_RevertStillConsumesQuotaAndAccountBControlUnaffected() public {
        // Account A submits input 0 (willPay approves authorization frame, then app call reverts)
        PaymentContext memory revertCtx = _ctx(
            accountA, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.execute, (0)), 150_000, ""
        );
        vm.prank(accountA);
        assertTrue(sponsor.willPay(revertCtx));
        assertEq(sponsor.quotaOf(accountA).remaining, 4);
        assertEq(sponsor.quotaOf(accountA).used, 1);

        // Simulate body reverting (does NOT roll back accepted willPay authorization frame!)
        vm.prank(accountA);
        vm.expectRevert(ReferenceCounter.ZeroValueNotAllowed.selector);
        counter.execute(0);

        // Account B control remains fully usable
        PaymentContext memory ctrlB = _ctx(
            accountB, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.execute, (7)), 150_000, ""
        );
        vm.prank(accountB);
        assertTrue(sponsor.willPay(ctrlB));
        vm.prank(accountB);
        uint256 newCount = counter.execute(7);
        assertEq(newCount, 1);
        assertEq(sponsor.quotaOf(accountB).remaining, 4);
        assertEq(sponsor.quotaOf(accountA).remaining, 4);
    }

    function test_BoundaryC_MicroPoolConcurrencyIsolation() public {
        bytes4 poolSel = ReferenceCounter.forbiddenAction.selector;
        sponsor.setCallPolicy(address(counter), poolSel, true, 200_000, 0, false, true);
        address[] memory members = new address[](2);
        members[0] = accountA;
        members[1] = accountB;
        sponsor.configureMicroPool(1, members, true);

        PaymentContext memory reqA = _ctx(
            accountA, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.forbiddenAction, (1)), 150_000, ""
        );
        PaymentContext memory reqB = _ctx(
            accountB, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.forbiddenAction, (1)), 150_000, ""
        );

        vm.prank(accountA);
        assertTrue(sponsor.willPay(reqA));

        (bool simB, GasGuardSponsor.RejectReason reasonB) = sponsor.simulateWillPay(reqB);
        assertFalse(simB);
        assertEq(uint256(reasonB), uint256(GasGuardSponsor.RejectReason.MicroPoolExhausted));

        vm.prank(accountB);
        assertFalse(sponsor.willPay(reqB));
        assertEq(sponsor.microPoolSlotsRemaining(), 0);
        assertEq(sponsor.totalMicroPoolApproved(), 1);
    }

    function test_SenderMismatchRejected() public {
        // Account C directly calling willPay with ctx.sender == accountA must be declined without touching A's quota.
        PaymentContext memory spoofedSenderCtx = _ctx(
            accountA, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.execute, (1)), 150_000, ""
        );
        vm.prank(accountC);
        assertFalse(sponsor.willPay(spoofedSenderCtx));
        assertEq(sponsor.quotaOf(accountA).remaining, 5);
        assertEq(sponsor.quotaOf(accountA).used, 0);
    }

    function test_ParallelExecution_ZeroCrossSenderWriteSetContention() public {
        PaymentContext memory ctxA = _ctx(
            accountA, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.execute, (1)), 150_000, ""
        );
        PaymentContext memory ctxB = _ctx(
            accountB, 0, address(counter), 0, abi.encodeCall(ReferenceCounter.execute, (2)), 150_000, ""
        );

        vm.record();
        vm.prank(accountA);
        assertTrue(sponsor.willPay(ctxA));
        (, bytes32[] memory writesA) = vm.accesses(address(sponsor));

        vm.record();
        vm.prank(accountB);
        assertTrue(sponsor.willPay(ctxB));
        (, bytes32[] memory writesB) = vm.accesses(address(sponsor));

        assertEq(writesA.length, 1);
        assertEq(writesB.length, 1);
        for (uint256 i = 0; i < writesA.length; i++) {
            for (uint256 j = 0; j < writesB.length; j++) {
                assertTrue(writesA[i] != writesB[j], "Cross-sender write-set contention detected");
            }
        }
    }
}
