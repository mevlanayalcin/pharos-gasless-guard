// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {Call, IERC165, ISponsor, PaymentContext} from "../src/interfaces/ISponsor.sol";
import {GasGuardSponsor} from "../src/GasGuardSponsor.sol";
import {ReferenceCounter} from "../src/ReferenceCounter.sol";
import {MockSponsorRegistry} from "./GasGuardSponsor.t.sol";

contract GasGuardFuzzTest is Test {
    GasGuardSponsor public sponsor;
    ReferenceCounter public counter;
    MockSponsorRegistry public registry;

    uint256 internal voucherPk = 0xA11CE;
    address internal voucherSigner;
    address internal owner = address(this);
    address internal accountA = address(0xAAA1);
    address internal accountB = address(0xBBB2);

    function setUp() public {
        vm.warp(1_796_640_000);
        voucherSigner = vm.addr(voucherPk);
        registry = new MockSponsorRegistry();
        counter = new ReferenceCounter();
        sponsor = new GasGuardSponsor(owner, address(registry), voucherSigner, 50 gwei, 10 gwei);
        sponsor.setCallPolicy(address(counter), ReferenceCounter.execute.selector, true, 300_000, 0, false, false);
        sponsor.setQuota(accountA, 5, 0);
        sponsor.setQuota(accountB, 5, 0);
    }

    function _staticProbe(bytes4 interfaceId) internal view returns (bool ok, bool supported, uint256 gasUsed) {
        bytes memory cd = abi.encodeWithSelector(IERC165.supportsInterface.selector, interfaceId);
        uint256 g0 = gasleft();
        (bool callOk, bytes memory ret) = address(sponsor).staticcall{gas: 30_000}(cd);
        uint256 g1 = gasleft();
        gasUsed = g0 - g1;
        if (!callOk || ret.length != 32) {
            return (false, false, gasUsed);
        }
        return (true, abi.decode(ret, (bool)), gasUsed);
    }

    function test_ERC165ProbesUnder30kGas() public view {
        (bool ok1, bool sup1, uint256 g1) = _staticProbe(0x01ffc9a7);
        assertTrue(ok1 && sup1);
        assertLt(g1, 30_000);

        (bool ok2, bool sup2, uint256 g2) = _staticProbe(0x1e0cf379);
        assertTrue(ok2 && sup2);
        assertLt(g2, 30_000);

        (bool ok3, bool sup3, uint256 g3) = _staticProbe(0xffffffff);
        assertTrue(ok3 && !sup3);
        assertLt(g3, 30_000);
    }

    function testFuzz_AccountIsolationAndCaps(
        address attacker,
        uint64 gasLimit,
        uint256 maxFee,
        uint256 value
    ) public {
        vm.assume(attacker != accountA && attacker != accountB && attacker != address(0));

        Call[] memory calls = new Call[](1);
        calls[0] = Call({
            to: address(counter),
            value: value,
            data: abi.encodeWithSelector(ReferenceCounter.execute.selector, uint256(1))
        });

        // Unfunded attacker can never gain approval regardless of fuzz gas/fee/value
        PaymentContext memory atkCtx = PaymentContext({
            chainId: block.chainid,
            sender: attacker,
            nonce: 0,
            gasLimit: gasLimit,
            maxFeePerGas: maxFee,
            maxPriorityFeePerGas: 1 gwei,
            calls: calls,
            payerData: ""
        });
        vm.prank(attacker);
        assertFalse(sponsor.willPay(atkCtx));

        // Account A violating gasLimit, fee cap, or nonzero value must also fail
        if (gasLimit == 0 || gasLimit > 300_000 || maxFee > 50 gwei || value > 0) {
            PaymentContext memory badACtx = PaymentContext({
                chainId: block.chainid,
                sender: accountA,
                nonce: 0,
                gasLimit: gasLimit,
                maxFeePerGas: maxFee,
                maxPriorityFeePerGas: 1 gwei,
                calls: calls,
                payerData: ""
            });
            vm.prank(accountA);
            assertFalse(sponsor.willPay(badACtx));
        }

        // Control account B quota remains strictly untouched
        assertEq(sponsor.quotaOf(accountB).remaining, 5);
        assertEq(sponsor.quotaOf(accountB).used, 0);
    }

    function testFuzz_MicroPoolNeverOverdraws(uint8 attempts, uint64 gasLimit) public {
        uint256 boundedAttempts = bound(uint256(attempts), 1, 20);
        uint64 boundedGas = uint64(bound(uint256(gasLimit), 50_000, 300_000));

        address[] memory members = new address[](1);
        members[0] = accountA;
        sponsor.configureMicroPool(5, members, true);
        sponsor.setCallPolicy(address(counter), ReferenceCounter.execute.selector, true, 300_000, 0, false, true);

        Call[] memory calls = new Call[](1);
        calls[0] = Call({
            to: address(counter),
            value: 0,
            data: abi.encodeWithSelector(ReferenceCounter.execute.selector, uint256(42))
        });

        for (uint256 i = 0; i < boundedAttempts; i++) {
            PaymentContext memory ctx = PaymentContext({
                chainId: block.chainid,
                sender: accountA,
                nonce: uint64(i),
                gasLimit: boundedGas,
                maxFeePerGas: 1 gwei,
                maxPriorityFeePerGas: 1 gwei,
                calls: calls,
                payerData: ""
            });
            vm.prank(accountA);
            bool ok = sponsor.willPay(ctx);
            if (i < 5) {
                assertTrue(ok);
            } else {
                assertFalse(ok);
            }
        }

        assertEq(uint256(sponsor.microPoolSlotsRemaining()) + uint256(sponsor.totalMicroPoolApproved()), 5);
        assertLe(sponsor.microPoolSlotsRemaining(), 5);
        assertEq(sponsor.quotaOf(accountB).remaining, 5);
    }

    function test_EIP712VoucherDigestParity() public {
        address deployedAddr = 0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e;
        vm.chainId(688689);
        deployCodeTo(
            "GasGuardSponsor.sol",
            abi.encode(owner, address(registry), voucherSigner, 50 gwei, 10 gwei),
            deployedAddr
        );
        GasGuardSponsor atlanticSponsor = GasGuardSponsor(payable(deployedAddr));
        bytes32 solDigest = atlanticSponsor.computeVoucherDigest(
            0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685,
            7,
            0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78,
            bytes4(0xfe0d94c1),
            0,
            200_000,
            1_800_000_000,
            99
        );
        assertEq(solDigest, bytes32(0x38a7e220c97aeb9fb3b3ed14455f249f4b17f218f524cc8bd996eb0f13e90fad));
    }
}
