// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Call, IERC165, ISponsor, PaymentContext} from "./interfaces/ISponsor.sol";
import {ISponsorRegistry} from "./interfaces/ISponsorRegistry.sol";

/// @title GasGuardSponsor
/// @notice Reusable policy-enforcing Pharos 0x53 sponsor contract with selector allowlists,
///         per-call gas/fee/value caps, isolated account quotas, EIP-712 sender-bound vouchers,
///         and a concurrency-safe shared micro-pool.
contract GasGuardSponsor is ISponsor, IERC165 {
    enum RejectReason {
        Ok,
        Paused,
        Disabled,
        WrongChainId,
        InvalidCallCount,
        EmptyCalldata,
        TargetOrSelectorNotAllowed,
        ValueExceedsPolicy,
        GasLimitExceedsPolicy,
        FeeCapExceeded,
        PriorityFeeCapExceeded,
        NoQuota,
        CooldownActive,
        InvalidVoucherFormat,
        VoucherExpired,
        VoucherGasExceeded,
        VoucherAlreadyUsed,
        InvalidVoucherSigner,
        MicroPoolNotMember,
        MicroPoolExhausted,
        SenderMismatch
    }

    struct CallPolicy {
        bool allowed;
        uint64 maxGasLimit;
        uint256 maxValue;
        bool requireVoucher;
        bool useMicroPool;
    }

    struct AccountQuota {
        uint64 remaining;
        uint64 used;
        uint32 cooldownSeconds;
        uint64 lastUsedAt;
    }

    bytes32 public constant EIP712_DOMAIN_TYPEHASH = keccak256(
        "EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
    );
    bytes32 public constant VOUCHER_TYPEHASH = keccak256(
        "GasVoucher(address sender,uint64 nonce,address target,bytes4 selector,uint256 value,uint64 maxGasLimit,uint64 deadline,uint64 voucherId)"
    );
    uint256 private constant SECP256K1_HALF_N =
        0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;

    address public owner;
    address public voucherSigner;
    ISponsorRegistry public immutable registry;
    uint256 public immutable deployedChainId;
    bytes32 public immutable domainSeparator;

    bool public paused;
    bool public sponsorshipEnabled = true;
    uint256 public maxAllowedFeePerGas;
    uint256 public maxAllowedPriorityFeePerGas;
    uint64 public microPoolSlotsRemaining;
    uint64 public totalMicroPoolApproved;

    mapping(address => mapping(bytes4 => CallPolicy)) private _callPolicies;
    mapping(address => AccountQuota) private _quotas;
    mapping(uint64 => bool) public usedVouchers;
    mapping(address => bool) public isMicroPoolMember;

    error NotOwner();
    error ZeroAddress();
    error TransferFailed();

    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);
    event VoucherSignerUpdated(address indexed signer);
    event FeeCapsUpdated(uint256 maxFeePerGas, uint256 maxPriorityFeePerGas);
    event CallPolicyUpdated(
        address indexed target,
        bytes4 indexed selector,
        bool allowed,
        uint64 maxGasLimit,
        uint256 maxValue,
        bool requireVoucher,
        bool useMicroPool
    );
    event QuotaConfigured(address indexed account, uint64 remaining, uint32 cooldownSeconds);
    event MicroPoolConfigured(uint64 slotsRemaining);
    event MicroPoolMemberUpdated(address indexed account, bool allowed);
    event SponsorshipApproved(
        address indexed sender,
        address indexed target,
        bytes4 indexed selector,
        uint64 nonce,
        uint64 gasLimit,
        uint64 remainingAfter,
        bool usedMicroPool
    );
    event SponsorshipRejected(
        address indexed sender,
        address indexed target,
        bytes4 indexed selector,
        RejectReason reason
    );
    event DirectAuditPing(address indexed caller, uint256 msgValue);

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(
        address owner_,
        address registry_,
        address voucherSigner_,
        uint256 maxAllowedFeePerGas_,
        uint256 maxAllowedPriorityFeePerGas_
    ) {
        if (owner_ == address(0) || registry_ == address(0) || voucherSigner_ == address(0)) {
            revert ZeroAddress();
        }
        owner = owner_;
        registry = ISponsorRegistry(registry_);
        voucherSigner = voucherSigner_;
        maxAllowedFeePerGas = maxAllowedFeePerGas_;
        maxAllowedPriorityFeePerGas = maxAllowedPriorityFeePerGas_;
        deployedChainId = block.chainid;
        domainSeparator = keccak256(
            abi.encode(
                EIP712_DOMAIN_TYPEHASH,
                keccak256("GasGuardSponsor"),
                keccak256("1"),
                block.chainid,
                address(this)
            )
        );
    }

    receive() external payable {}

    function supportsInterface(bytes4 interfaceId) external pure override returns (bool) {
        return interfaceId == type(IERC165).interfaceId || interfaceId == type(ISponsor).interfaceId;
    }

    function callPolicy(address target, bytes4 selector) external view returns (CallPolicy memory) {
        return _callPolicies[target][selector];
    }

    function quotaOf(address account) external view returns (AccountQuota memory) {
        return _quotas[account];
    }

    function lockedBalance() external view returns (uint256) {
        return registry.lockedBalanceOf(address(this));
    }

    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert ZeroAddress();
        emit OwnershipTransferred(owner, newOwner);
        owner = newOwner;
    }

    function setPaused(bool paused_) external onlyOwner {
        paused = paused_;
    }

    function setSponsorshipEnabled(bool enabled_) external onlyOwner {
        sponsorshipEnabled = enabled_;
    }

    function setVoucherSigner(address signer_) external onlyOwner {
        if (signer_ == address(0)) revert ZeroAddress();
        voucherSigner = signer_;
        emit VoucherSignerUpdated(signer_);
    }

    function setFeeCaps(uint256 maxFee_, uint256 maxPriority_) external onlyOwner {
        maxAllowedFeePerGas = maxFee_;
        maxAllowedPriorityFeePerGas = maxPriority_;
        emit FeeCapsUpdated(maxFee_, maxPriority_);
    }

    function setCallPolicy(
        address target,
        bytes4 selector,
        bool allowed,
        uint64 maxGasLimit,
        uint256 maxValue,
        bool requireVoucher,
        bool useMicroPool
    ) external onlyOwner {
        if (target == address(0)) revert ZeroAddress();
        _callPolicies[target][selector] = CallPolicy({
            allowed: allowed,
            maxGasLimit: maxGasLimit,
            maxValue: maxValue,
            requireVoucher: requireVoucher,
            useMicroPool: useMicroPool
        });
        emit CallPolicyUpdated(target, selector, allowed, maxGasLimit, maxValue, requireVoucher, useMicroPool);
    }

    function setQuota(address account, uint64 remaining, uint32 cooldownSeconds) external onlyOwner {
        if (account == address(0)) revert ZeroAddress();
        AccountQuota storage q = _quotas[account];
        q.remaining = remaining;
        q.cooldownSeconds = cooldownSeconds;
        emit QuotaConfigured(account, remaining, cooldownSeconds);
    }

    function configureMicroPool(uint64 slotsRemaining, address[] calldata members, bool allowed) external onlyOwner {
        microPoolSlotsRemaining = slotsRemaining;
        for (uint256 i = 0; i < members.length; i++) {
            isMicroPoolMember[members[i]] = allowed;
            emit MicroPoolMemberUpdated(members[i], allowed);
        }
        emit MicroPoolConfigured(slotsRemaining);
    }

    function fundAndLock() external payable onlyOwner {
        registry.lock{value: msg.value}();
    }

    function setRegistryMaxGasPrice(uint256 maxGasPrice) external onlyOwner {
        registry.setMaxGasPrice(maxGasPrice);
    }

    function requestWithdraw(uint256 amount) external onlyOwner {
        registry.withdraw(amount);
    }

    function claimWithdraw(address payable to) external onlyOwner {
        if (to == address(0)) revert ZeroAddress();
        uint256 beforeBal = address(this).balance;
        registry.claim();
        uint256 gained = address(this).balance - beforeBal;
        if (gained > 0) {
            (bool ok,) = to.call{value: gained}("");
            if (!ok) revert TransferFailed();
        }
    }

    /// @notice Diagnostic helper for self-paid EIP-1559 boundary comparisons.
    function directSelfPaidPing() external payable {
        emit DirectAuditPing(msg.sender, msg.value);
    }

    function simulateWillPay(PaymentContext calldata ctx)
        external
        view
        returns (bool willing, RejectReason reason)
    {
        (willing, reason,,,) = _evaluate(ctx);
    }

    function willPay(PaymentContext calldata ctx) external override returns (bool willing) {
        // Native 0x53 execution invokes willPay as the recovered sender; direct callers can only describe themselves.
        if (ctx.sender != msg.sender) {
            return false;
        }

        RejectReason reason;
        address target;
        bytes4 selector;
        uint64 voucherId;
        bool hasVoucher;
        (willing, reason, target, selector, voucherId) = _evaluate(ctx);
        hasVoucher = ctx.payerData.length > 0;

        if (!willing) {
            emit SponsorshipRejected(ctx.sender, target, selector, reason);
            return false;
        }

        CallPolicy memory pol = _callPolicies[target][selector];
        if (hasVoucher) {
            usedVouchers[voucherId] = true;
        }

        uint64 remainingAfter;
        if (pol.useMicroPool) {
            microPoolSlotsRemaining -= 1;
            totalMicroPoolApproved += 1;
            remainingAfter = microPoolSlotsRemaining;
        } else {
            // Parallel-execution safe: single SSTORE to the sender's own _quotas[msg.sender] slot
            // (no shared global counter, no block.timestamp read when cooldownSeconds == 0).
            AccountQuota memory q = _quotas[msg.sender];
            q.remaining -= 1;
            q.used += 1;
            if (q.cooldownSeconds > 0) {
                q.lastUsedAt = uint64(block.timestamp);
            }
            _quotas[msg.sender] = q;
            remainingAfter = q.remaining;
        }

        emit SponsorshipApproved(
            ctx.sender, target, selector, ctx.nonce, ctx.gasLimit, remainingAfter, pol.useMicroPool
        );
        return true;
    }

    function computeVoucherDigest(
        address sender,
        uint64 nonce,
        address target,
        bytes4 selector,
        uint256 value,
        uint64 maxGasLimit,
        uint64 deadline,
        uint64 voucherId
    ) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(
                VOUCHER_TYPEHASH,
                sender,
                nonce,
                target,
                selector,
                value,
                maxGasLimit,
                deadline,
                voucherId
            )
        );
        bytes32 activeDomain = block.chainid == deployedChainId
            ? domainSeparator
            : keccak256(
                abi.encode(
                    EIP712_DOMAIN_TYPEHASH,
                    keccak256("GasGuardSponsor"),
                    keccak256("1"),
                    block.chainid,
                    address(this)
                )
            );
        return keccak256(abi.encodePacked("\x19\x01", activeDomain, structHash));
    }

    function _evaluate(PaymentContext calldata ctx)
        internal
        view
        returns (
            bool willing,
            RejectReason reason,
            address target,
            bytes4 selector,
            uint64 voucherId
        )
    {
        if (paused) return (false, RejectReason.Paused, address(0), bytes4(0), 0);
        if (!sponsorshipEnabled) return (false, RejectReason.Disabled, address(0), bytes4(0), 0);
        if (ctx.chainId != block.chainid) return (false, RejectReason.WrongChainId, address(0), bytes4(0), 0);
        if (ctx.calls.length != 1) return (false, RejectReason.InvalidCallCount, address(0), bytes4(0), 0);

        Call calldata c = ctx.calls[0];
        target = c.to;
        if (c.data.length < 4) return (false, RejectReason.EmptyCalldata, target, bytes4(0), 0);
        selector = bytes4(c.data[:4]);

        CallPolicy memory pol = _callPolicies[target][selector];
        if (!pol.allowed) {
            return (false, RejectReason.TargetOrSelectorNotAllowed, target, selector, 0);
        }
        if (c.value > pol.maxValue) {
            return (false, RejectReason.ValueExceedsPolicy, target, selector, 0);
        }
        if (ctx.gasLimit == 0 || ctx.gasLimit > pol.maxGasLimit) {
            return (false, RejectReason.GasLimitExceedsPolicy, target, selector, 0);
        }
        if (ctx.maxFeePerGas > maxAllowedFeePerGas) {
            return (false, RejectReason.FeeCapExceeded, target, selector, 0);
        }
        if (ctx.maxPriorityFeePerGas > maxAllowedPriorityFeePerGas) {
            return (false, RejectReason.PriorityFeeCapExceeded, target, selector, 0);
        }

        if (pol.useMicroPool) {
            if (!isMicroPoolMember[ctx.sender]) {
                return (false, RejectReason.MicroPoolNotMember, target, selector, 0);
            }
            if (microPoolSlotsRemaining == 0) {
                return (false, RejectReason.MicroPoolExhausted, target, selector, 0);
            }
        } else {
            AccountQuota memory q = _quotas[ctx.sender];
            if (q.remaining == 0) {
                return (false, RejectReason.NoQuota, target, selector, 0);
            }
            if (q.cooldownSeconds > 0 && q.lastUsedAt > 0) {
                if (block.timestamp < uint256(q.lastUsedAt) + uint256(q.cooldownSeconds)) {
                    return (false, RejectReason.CooldownActive, target, selector, 0);
                }
            }
        }

        if (pol.requireVoucher || ctx.payerData.length > 0) {
            if (ctx.payerData.length < 160) {
                return (false, RejectReason.InvalidVoucherFormat, target, selector, 0);
            }
            (uint64 deadline, uint64 maxGas, uint64 vId, bytes memory sig) =
                abi.decode(ctx.payerData, (uint64, uint64, uint64, bytes));
            voucherId = vId;
            if (block.timestamp > deadline) {
                return (false, RejectReason.VoucherExpired, target, selector, vId);
            }
            if (ctx.gasLimit > maxGas) {
                return (false, RejectReason.VoucherGasExceeded, target, selector, vId);
            }
            if (usedVouchers[vId]) {
                return (false, RejectReason.VoucherAlreadyUsed, target, selector, vId);
            }
            bytes32 digest = computeVoucherDigest(
                ctx.sender, ctx.nonce, target, selector, c.value, maxGas, deadline, vId
            );
            address recovered = _recoverSigner(digest, sig);
            if (recovered == address(0) || recovered != voucherSigner) {
                return (false, RejectReason.InvalidVoucherSigner, target, selector, vId);
            }
        }

        return (true, RejectReason.Ok, target, selector, voucherId);
    }

    function _recoverSigner(bytes32 digest, bytes memory sig) internal pure returns (address) {
        if (sig.length != 65) return address(0);
        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := mload(add(sig, 32))
            s := mload(add(sig, 64))
            v := byte(0, mload(add(sig, 96)))
        }
        if (v < 27) v += 27;
        if (v != 27 && v != 28) return address(0);
        if (uint256(s) == 0 || uint256(s) > SECP256K1_HALF_N) return address(0);
        return ecrecover(digest, v, r, s);
    }
}
