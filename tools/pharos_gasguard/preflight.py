"""7-stage protocol-exact preflight guard for Pharos 0x53 sponsored transactions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from eth_abi import decode, encode
from eth_utils import keccak, to_checksum_address

from .constants import DEFAULT_WATER_LEVEL_G, REJECT_REASONS, SPONSOR_REGISTRY_ADDRESS
from .rpc import PharosRpc, RpcError, selector_of
from .tx0x53 import SponsoredTx, _normalize_hex_bytes, recover_eoa_payer, recover_sender


@dataclass
class CheckResult:
    stage: str
    status: str  # PASS | WARN | FAIL
    detail: str
    metrics: Dict[str, Any]


@dataclass
class PreflightReport:
    verdict: str  # ALLOW | WARN_REVERT_QUOTA_RISK | BLOCK
    sender: str
    payer: str
    nonce: int
    checks: List[CheckResult]
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verdict": self.verdict,
            "sender": self.sender,
            "payer": self.payer,
            "nonce": self.nonce,
            "summary": self.summary,
            "checks": [asdict(c) for c in self.checks],
        }


def compute_water_level(max_block_txs: int, max_gas_per_tx: int, max_gas_price: int) -> int:
    raw = max_block_txs * max_gas_per_tx * max_gas_price
    return min(raw, (1 << 256) - 1)


def intrinsic_gas_estimate(data: bytes, payer_data: bytes, access_list: list) -> int:
    def _calldata_cost(b: bytes) -> int:
        zero_bytes = b.count(0)
        nonzero_bytes = len(b) - zero_bytes
        return zero_bytes * 4 + nonzero_bytes * 16

    base = 21_000
    base += _calldata_cost(data)
    base += _calldata_cost(payer_data)
    for _, keys in access_list:
        base += 2_400 + len(keys) * 1_900
    return base


def classify_rpc_error(message: str) -> str:
    low = message.lower()
    if "80004" in low or "invalid_account_address" in low:
        return "ACCOUNT_NOT_ACTIVATED (80004): Sender does not exist in chain state (eth_getProof.isExist=false); fund/activate once before sending 0x53."
    if "164" in low or "below_water_level" in low or "water" in low:
        return "SPONSOR_BELOW_WATER_LEVEL (164): SponsorRegistry lockedBalance < M * G * maxGasPriceOf(payer)."
    if "165" in low or "gasprice_too_high" in low:
        return "SPONSOR_GASPRICE_TOO_HIGH (165): tx.maxFeePerGas > SponsorRegistry.maxGasPriceOf(payer)."
    if "withdraw_pending" in low:
        return "SPONSOR_WITHDRAW_PENDING: Payer has a pending SponsorRegistry withdrawal and cannot sponsor until resolved."
    if "payer_auth_null" in low:
        return "TX_GAS_PAYER_AUTH_NULL: Malformed or missing payer authorization fields on 0x53 transaction."
    if "tx_decode_failed" in low:
        return "TX_DECODE_FAILED: Invalid 0x53 RLP encoding (check minimal big-endian r/s with leading zeros stripped)."
    if "effective gas price less than base fee" in low:
        return "FEE_BELOW_BASE_FEE: tx.maxFeePerGas < block baseFeePerGas."
    if "willpay" in low or "sponsor" in low:
        return "SPONSOR_POLICY_REJECTED: Contract payer willPay(ctx) returned false or reverted."
    if "nonce too low" in low:
        return "NONCE_TOO_LOW: Sender nonce already consumed on-chain."
    if "insufficient funds" in low:
        return "INSUFFICIENT_FUNDS: Sender ordinary balance cannot cover tx value (or unactivated sender)."
    if "activat" in low:
        return "ACCOUNT_NOT_ACTIVATED: Send an initial on-chain tx before sending 0x53 sponsored txs."
    return f"RPC_REJECTED: {message}"


def run_preflight(
    rpc: PharosRpc,
    tx: SponsoredTx,
    sender_address: Optional[str] = None,
    assumed_payer_max_gas_price: Optional[int] = None,
    water_level_g: int = DEFAULT_WATER_LEVEL_G,
    registry_address: str = SPONSOR_REGISTRY_ADDRESS,
) -> PreflightReport:
    checks: List[CheckResult] = []
    block_reason: Optional[str] = None
    warn_revert = False

    # 1. Envelope & signature integrity
    resolved_sender = sender_address
    try:
        if tx.y_parity is not None and tx.r is not None and tx.s is not None:
            rec = recover_sender(tx)
            if resolved_sender and to_checksum_address(resolved_sender) != rec:
                block_reason = f"Recovered sender {rec} != expected {resolved_sender}"
                checks.append(CheckResult("envelope", "FAIL", block_reason, {}))
            else:
                resolved_sender = rec
                checks.append(CheckResult("envelope", "PASS", f"Valid 0x53 envelope; sender={rec}", {"sender": rec}))
        else:
            tx.validate_unsigned()
            if not resolved_sender:
                raise ValueError("Provide sender_address for unsigned preflight")
            resolved_sender = to_checksum_address(resolved_sender)
            checks.append(CheckResult("envelope", "PASS", "Valid unsigned 0x53 fields", {"sender": resolved_sender}))
    except Exception as exc:
        return PreflightReport(
            verdict="BLOCK",
            sender=resolved_sender or "",
            payer=tx.payer,
            nonce=tx.nonce,
            checks=[CheckResult("envelope", "FAIL", str(exc), {})],
            summary=f"Blocked at envelope validation: {exc}",
        )

    assert resolved_sender is not None
    data_b = _normalize_hex_bytes(tx.data)
    pdata_b = _normalize_hex_bytes(tx.payer_data)
    payer_cs = to_checksum_address(tx.payer)

    # 2. Activation (eth_getProof.isExist), nonce, and value balance check
    onchain_nonce = rpc.get_nonce(resolved_sender)
    sender_bal = rpc.get_balance(resolved_sender)
    sender_code = rpc.get_code(resolved_sender)
    proof_exist: Optional[bool] = None
    if hasattr(rpc, "get_account_proof"):
        try:
            proof = rpc.get_account_proof(resolved_sender)
            if isinstance(proof, dict) and "isExist" in proof:
                proof_exist = bool(proof["isExist"])
        except Exception:
            proof_exist = None
    activated = proof_exist if proof_exist is not None else (onchain_nonce > 0 or sender_bal > 0)
    if not activated:
        msg = "INVALID_ACCOUNT_ADDRESS (80004): Sender does not exist in state (eth_getProof.isExist=false); activate once before 0x53."
        block_reason = block_reason or msg
        checks.append(
            CheckResult(
                "activation",
                "FAIL",
                msg,
                {"nonce": onchain_nonce, "balance_wei": sender_bal, "is_exist": proof_exist},
            )
        )
    elif tx.nonce < onchain_nonce:
        msg = f"Nonce too low: tx.nonce={tx.nonce} < onchain_nonce={onchain_nonce}"
        block_reason = block_reason or msg
        checks.append(CheckResult("activation", "FAIL", msg, {"tx_nonce": tx.nonce, "onchain_nonce": onchain_nonce}))
    elif sender_bal < tx.value:
        msg = f"Sender balance {sender_bal} wei < tx.value {tx.value} wei"
        block_reason = block_reason or msg
        checks.append(CheckResult("activation", "FAIL", msg, {"balance_wei": sender_bal, "value_wei": tx.value}))
    elif len(sender_code) > 0 and not sender_code.startswith(b"\xef\x01\x00"):
        msg = "Sender has non-delegation contract code; EIP requires empty or EIP-7702 delegation code."
        block_reason = block_reason or msg
        checks.append(CheckResult("activation", "FAIL", msg, {"code_len": len(sender_code)}))
    else:
        checks.append(
            CheckResult(
                "activation",
                "PASS",
                f"Account active (isExist={activated}, nonce={onchain_nonce}, bal={sender_bal / 1e18:.6f} PROS)",
                {"is_exist": activated, "onchain_nonce": onchain_nonce, "balance_wei": sender_bal},
            )
        )

    # 3. Block baseFee floor (admission precedence #1)
    latest_blk = rpc.get_block("latest")
    blk_num = int(latest_blk["number"], 16)
    base_fee = int(latest_blk.get("baseFeePerGas", "0x3b9aca00"), 16)
    if tx.max_fee_per_gas < base_fee:
        msg = f"FEE_BELOW_BASE_FEE: tx.max_fee_per_gas={tx.max_fee_per_gas} < baseFee={base_fee}"
        block_reason = block_reason or msg
        checks.append(CheckResult("fee_floor", "FAIL", msg, {"max_fee_wei": tx.max_fee_per_gas, "base_fee": base_fee}))
    else:
        checks.append(
            CheckResult(
                "fee_floor",
                "PASS",
                f"Fee floor OK: maxFee={tx.max_fee_per_gas / 1e9:.3f} Gwei >= baseFee={base_fee / 1e9:.3f} Gwei",
                {"max_fee_wei": tx.max_fee_per_gas, "base_fee": base_fee},
            )
        )

    # 4. SponsorRegistry water-level & maxGasPrice cap (admission precedence #2 -> #3)
    cfg = rpc.read_chain_config()
    sponsor_enabled = cfg.get("sponsor.enabled", "false").lower() == "true"
    max_block_txs = int(cfg.get("consensus.max_block_txs_size", "0"))
    reg_state = rpc.read_registry_state(payer_cs, registry_address)
    locked_wei = reg_state["locked_balance_wei"]
    pending_w = reg_state["withdraw_pending_amount_wei"]
    onchain_cap = int(reg_state["max_gas_price_wei"]) if "max_gas_price_wei" in reg_state else None
    if assumed_payer_max_gas_price is not None:
        cap_price = assumed_payer_max_gas_price
    elif onchain_cap is not None:
        cap_price = onchain_cap
    else:
        cap_price = max(tx.max_fee_per_gas, base_fee)
    water_level = compute_water_level(max_block_txs, water_level_g, cap_price)

    if not sponsor_enabled:
        msg = "ChainConfig sponsor.enabled is false"
        block_reason = block_reason or msg
        checks.append(CheckResult("registry_water_level", "FAIL", msg, {"block": blk_num}))
    elif reg_state["paused"]:
        msg = "SponsorRegistry is paused"
        block_reason = block_reason or msg
        checks.append(CheckResult("registry_water_level", "FAIL", msg, reg_state))
    elif pending_w > 0:
        msg = f"Payer has pending withdrawal ({pending_w} wei); sponsorship is blocked until resolved."
        block_reason = block_reason or msg
        checks.append(CheckResult("registry_water_level", "FAIL", msg, reg_state))
    elif locked_wei < water_level:
        msg = (
            f"BELOW_WATER_LEVEL (164): locked={locked_wei / 1e18:.6f} PROS < W={water_level / 1e18:.6f} PROS "
            f"(M={max_block_txs}, G={water_level_g}, P={cap_price / 1e9:.4f} Gwei)"
        )
        block_reason = block_reason or msg
        checks.append(
            CheckResult(
                "registry_water_level",
                "FAIL",
                msg,
                {"locked_wei": locked_wei, "water_level_wei": water_level, "cap_price_wei": cap_price},
            )
        )
    elif onchain_cap is not None and tx.max_fee_per_gas > onchain_cap:
        msg = (
            f"TX_SPONSOR_GASPRICE_TOO_HIGH (165): tx.max_fee_per_gas={tx.max_fee_per_gas / 1e9:.4f} Gwei "
            f"> registry.maxGasPrice={onchain_cap / 1e9:.4f} Gwei"
        )
        block_reason = block_reason or msg
        checks.append(
            CheckResult(
                "registry_water_level",
                "FAIL",
                msg,
                {"locked_wei": locked_wei, "water_level_wei": water_level, "max_gas_price_wei": onchain_cap},
            )
        )
    else:
        checks.append(
            CheckResult(
                "registry_water_level",
                "PASS",
                f"Registry OK: locked={locked_wei / 1e18:.4f} PROS >= W={water_level / 1e18:.4f} PROS, cap={cap_price / 1e9:.3f} Gwei (block #{blk_num})",
                {"locked_wei": locked_wei, "water_level_wei": water_level, "cap_price_wei": cap_price, "block": blk_num},
            )
        )

    # 4. Payer authorization (EOA vs Contract willPay)
    payer_code = rpc.get_code(payer_cs)
    if len(payer_code) == 0:
        try:
            rec_payer = recover_eoa_payer(tx, resolved_sender)
            if rec_payer != payer_cs:
                msg = f"EOA payer signature recovered {rec_payer} != {payer_cs}"
                block_reason = block_reason or msg
                checks.append(CheckResult("payer_auth", "FAIL", msg, {"recovered_payer": rec_payer}))
            else:
                checks.append(CheckResult("payer_auth", "PASS", f"Valid EOA payer signature for {payer_cs}", {}))
        except Exception as exc:
            msg = f"Invalid EOA payer_data: {exc}"
            block_reason = block_reason or msg
            checks.append(CheckResult("payer_auth", "FAIL", msg, {}))
    else:
        # Optional GasGuard simulateWillPay diagnostic for exact reason codes
        sim_reason = None
        try:
            target_addr = to_checksum_address(tx.to) if tx.to else "0x0000000000000000000000000000000000000000"
            sim_calldata = selector_of(
                "simulateWillPay((uint256,address,uint64,uint64,uint256,uint256,(address,uint256,bytes)[],bytes))"
            ) + encode(
                ["(uint256,address,uint64,uint64,uint256,uint256,(address,uint256,bytes)[],bytes)"],
                [(tx.chain_id, resolved_sender, tx.nonce, tx.gas_limit, tx.max_fee_per_gas, tx.max_priority_fee_per_gas, [(target_addr, tx.value, data_b)], pdata_b)],
            )
            sim_raw = rpc.eth_call({"from": resolved_sender, "to": payer_cs, "data": "0x" + sim_calldata.hex()})
            if len(sim_raw) == 64:
                sim_ok, reason_idx = decode(["bool", "uint8"], sim_raw)
                sim_reason = REJECT_REASONS.get(reason_idx, f"Code({reason_idx})")
        except Exception:
            pass

        # Optional ChallengeSponsor.checkPayment diagnostic (v0.19.0 / Step 2)
        challenge_preview = None
        if hasattr(rpc, "call_challenge_check_payment"):
            challenge_preview = rpc.call_challenge_check_payment(
                payer=payer_cs,
                chain_id=tx.chain_id,
                sender=resolved_sender,
                nonce=tx.nonce,
                gas_limit=tx.gas_limit,
                max_fee_per_gas=tx.max_fee_per_gas,
                max_priority_fee_per_gas=tx.max_priority_fee_per_gas,
                to=tx.to,
                value=tx.value,
                data=data_b,
                payer_data=pdata_b,
            )

        wp_ok, wp_msg = rpc.call_will_pay(
            payer=payer_cs,
            chain_id=tx.chain_id,
            sender=resolved_sender,
            nonce=tx.nonce,
            gas_limit=tx.gas_limit,
            max_fee_per_gas=tx.max_fee_per_gas,
            max_priority_fee_per_gas=tx.max_priority_fee_per_gas,
            to=tx.to,
            value=tx.value,
            data=data_b,
            payer_data=pdata_b,
        )
        diag_tags: List[str] = []
        if challenge_preview is not None:
            diag_tags.append(
                f"ChallengeSponsor.checkPayment={challenge_preview['decision']} "
                f"(reserve={challenge_preview['reserve_wei']}, remaining={challenge_preview['remaining_wei']})"
            )
        if sim_reason:
            diag_tags.append(f"GasGuard reason={sim_reason}")
        suffix = f" [{'; '.join(diag_tags)}]" if diag_tags else ""
        metrics = {"sim_reason": sim_reason, "challenge_preview": challenge_preview}
        if not wp_ok:
            full_msg = f"{wp_msg}{suffix}"
            block_reason = block_reason or full_msg
            checks.append(CheckResult("payer_auth", "FAIL", full_msg, metrics))
        else:
            checks.append(CheckResult("payer_auth", "PASS", f"{wp_msg}{suffix}", metrics))

    # 5. Inner target execution revert risk
    if tx.to:
        try:
            rpc.eth_call(
                {
                    "from": resolved_sender,
                    "to": to_checksum_address(tx.to),
                    "value": hex(tx.value),
                    "data": "0x" + data_b.hex(),
                }
            )
            checks.append(CheckResult("inner_call", "PASS", "Target eth_call succeeded without revert", {}))
        except RpcError as exc:
            warn_revert = True
            checks.append(
                CheckResult(
                    "inner_call",
                    "WARN",
                    f"INNER_CALL_REVERT_RISK: {exc.message} (data={exc.data}). Note: an included 0x53 revert STILL deducts sponsor quota and charges gas to payer!",
                    {"revert_data": exc.data},
                )
            )
    else:
        checks.append(CheckResult("inner_call", "PASS", "Contract creation payload (eth_call skipped)", {}))

    # 6. Gas sizing & Pharos refund-margin check
    intrinsic = intrinsic_gas_estimate(data_b, pdata_b, tx.access_list)
    min_recommended = intrinsic + (65_000 if len(payer_code) > 0 else 25_000)
    if tx.gas_limit < intrinsic:
        msg = f"gas_limit={tx.gas_limit} < intrinsic_gas={intrinsic}"
        block_reason = block_reason or msg
        checks.append(CheckResult("gas_sizing", "FAIL", msg, {"intrinsic": intrinsic, "gas_limit": tx.gas_limit}))
    elif tx.gas_limit < min_recommended:
        checks.append(
            CheckResult(
                "gas_sizing",
                "WARN",
                f"Tight gas_limit={tx.gas_limit} (intrinsic={intrinsic}, recommended>={min_recommended} with Pharos 20% refund buffer)",
                {"intrinsic": intrinsic, "recommended": min_recommended},
            )
        )
    else:
        checks.append(
            CheckResult(
                "gas_sizing",
                "PASS",
                f"Gas budget OK (gas_limit={tx.gas_limit}, intrinsic={intrinsic}, buffer={tx.gas_limit - intrinsic})",
                {"intrinsic": intrinsic, "gas_limit": tx.gas_limit},
            )
        )

    if block_reason is not None:
        return PreflightReport("BLOCK", resolved_sender, payer_cs, tx.nonce, checks, f"BLOCKED: {block_reason}")
    if warn_revert:
        return PreflightReport(
            "WARN_REVERT_QUOTA_RISK",
            resolved_sender,
            payer_cs,
            tx.nonce,
            checks,
            "WARNING: Sponsor willPay=true, but inner target call reverts and would burn sponsor quota/gas if broadcast.",
        )
    return PreflightReport("ALLOW", resolved_sender, payer_cs, tx.nonce, checks, "ALLOW: All 7 preflight checks passed.")
