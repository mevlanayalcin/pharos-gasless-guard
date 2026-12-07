// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {Call, PaymentContext} from "../src/interfaces/ISponsor.sol";
import {GasGuardSponsor} from "../src/GasGuardSponsor.sol";
import {ReferenceCounter} from "../src/ReferenceCounter.sol";
import {MockSponsorRegistry} from "./GasGuardSponsor.t.sol";

contract GasGuardHandler is Test {
    GasGuardSponsor public sponsor;
    ReferenceCounter public counter;
    address public accountA;
    address public accountB;
    address public accountC;

    constructor(GasGuardSponsor s, ReferenceCounter c, address a, address b, address cc) {
        sponsor = s;
        counter = c;
        accountA = a;
        accountB = b;
        accountC = cc;
    }

    function sendAsA(uint64 nonce, uint256 n, uint64 gasLim, bytes memory payerData) public {
        _send(accountA, nonce, address(counter), ReferenceCounter.execute.selector, 0, n, gasLim, payerData);
    }

    function sendAsC(uint64 nonce, uint256 n, uint64 gasLim, bytes memory payerData) public {
        _send(accountC, nonce, address(counter), ReferenceCounter.execute.selector, 0, n, gasLim, payerData);
    }

    function sendDisallowedAsA(uint64 nonce, uint256 n) public {
        _send(accountA, nonce, address(counter), ReferenceCounter.forbiddenAction.selector, 0, n, 120_000, "");
    }

    function sendMicroPoolAsA(uint64 nonce) public {
        _send(accountA, nonce, address(counter), bytes4(keccak256("poolPing(uint256)")), 0, 1, 120_000, "");
    }

    function sendMicroPoolAsC(uint64 nonce) public {
        _send(accountC, nonce, address(counter), bytes4(keccak256("poolPing(uint256)")), 0, 1, 120_000, "");
    }

    function _send(
        address sender,
        uint64 nonce,
        address target,
        bytes4 sel,
        uint256 value,
        uint256 arg,
        uint64 gasLim,
        bytes memory payerData
    ) internal {
        Call[] memory calls = new Call[](1);
        calls[0] = Call({to: target, value: value, data: abi.encodeWithSelector(sel, arg)});
        PaymentContext memory ctx = PaymentContext({
            chainId: block.chainid,
            sender: sender,
            nonce: nonce,
            gasLimit: gasLim,
            maxFeePerGas: 10 gwei,
            maxPriorityFeePerGas: 1 gwei,
            calls: calls,
            payerData: payerData
        });
        vm.prank(sender);
        sponsor.willPay(ctx);
    }
}

contract GasGuardInvariantTest is Test {
    GasGuardSponsor public sponsor;
    ReferenceCounter public counter;
    MockSponsorRegistry public registry;
    GasGuardHandler public handler;

    address internal accountA = address(0xAAA1);
    address internal accountB = address(0xBBB2);
    address internal accountC = address(0xCCC3);

    function setUp() public {
        registry = new MockSponsorRegistry();
        counter = new ReferenceCounter();
        sponsor = new GasGuardSponsor(address(this), address(registry), address(0x9999), 50 gwei, 10 gwei);

        sponsor.setCallPolicy(address(counter), ReferenceCounter.execute.selector, true, 300_000, 0, false, false);
        sponsor.setCallPolicy(
            address(counter), bytes4(keccak256("poolPing(uint256)")), true, 200_000, 0, false, true
        );
        sponsor.setQuota(accountA, 5, 0);
        sponsor.setQuota(accountB, 5, 0);

        address[] memory members = new address[](2);
        members[0] = accountA;
        members[1] = accountB;
        sponsor.configureMicroPool(2, members, true);

        handler = new GasGuardHandler(sponsor, counter, accountA, accountB, accountC);
        targetContract(address(handler));
    }

    function invariant_accountBQuotaNeverTouchedByAdversaries() public view {
        assertEq(sponsor.quotaOf(accountB).remaining, 5);
        assertEq(sponsor.quotaOf(accountB).used, 0);
    }

    function invariant_accountCZeroQuotaNeverApproved() public view {
        assertEq(sponsor.quotaOf(accountC).used, 0);
    }

    function invariant_microPoolNeverExceedsInitialCap() public view {
        assertLe(sponsor.totalMicroPoolApproved(), 2);
        assertEq(sponsor.totalMicroPoolApproved() + sponsor.microPoolSlotsRemaining(), 2);
    }
}
