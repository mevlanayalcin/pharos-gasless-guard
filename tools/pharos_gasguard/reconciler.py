"""Fee-attribution and quota reconciler for Pharos 0x53 vs 0x02 transactions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from eth_abi import decode
from eth_utils import to_checksum_address

from .constants import ATLANTIC_EXPLORER, CHALLENGE_SPONSOR_ADDRESS, QUOTA_RESERVED_TOPIC, TX_TYPE_SPONSORED
from .rpc import PharosRpc


@dataclass
class TxAttribution:
    tx_hash: str
    tx_type: int
    block_number: int
    tx_index: int
    status: int  # 1=success, 0=reverted
    outcome: str  # SPONSORED_SUCCESS | SPONSORED_APP_REVERT | SPONSOR_REJECTED_ON_CHAIN | SELF_PAID_SUCCESS | SELF_PAID_REVERT
    sender: str
    to: Optional[str]
    payer: Optional[str]
    gas_used: int
    effective_gas_price_wei: int
    fee_charged_wei: int
    sender_delta_wei: Optional[int]
    vault_delta_wei: Optional[int]
    fee_bearer: str  # SPONSOR_VAULT | SENDER_EOA | UNKNOWN_REVERT
    explorer_url: str
    quota_reserved_wei: Optional[int] = None
    quota_remaining_after_log_wei: Optional[int] = None
    quota_before_wei: Optional[int] = None
    quota_after_wei: Optional[int] = None
    quota_delta_wei: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _extract_quota_reserved(logs: List[Dict[str, Any]], payer: Optional[str]) -> tuple[Optional[int], Optional[int]]:
    for lg in logs:
        topics = lg.get("topics") or []
        if not topics or str(topics[0]).lower() != QUOTA_RESERVED_TOPIC.lower():
            continue
        if payer and lg.get("address") and str(lg["address"]).lower() != payer.lower():
            continue
        raw_data = str(lg.get("data") or "0x")
        if len(raw_data) >= 2 + 128:
            reserved_wei, remaining_wei = decode(["uint256", "uint256"], bytes.fromhex(raw_data[2:]))
            return int(reserved_wei), int(remaining_wei)
    return None, None


def inspect_tx_attribution(rpc: PharosRpc, tx_hash: str) -> TxAttribution:
    tx = rpc.get_tx(tx_hash)
    if tx is None:
        raise ValueError(f"Transaction not found: {tx_hash}")
    rc = rpc.get_receipt(tx_hash)
    if rc is None:
        raise ValueError(f"Receipt not yet available for: {tx_hash}")

    tx_type = int(tx.get("type", "0x0"), 16)
    block_num = int(rc["blockNumber"], 16)
    tx_idx = int(rc["transactionIndex"], 16)
    status = int(rc["status"], 16)
    sender = to_checksum_address(tx["from"])
    to_addr = to_checksum_address(tx["to"]) if tx.get("to") else None
    payer_raw = tx.get("payer")
    payer = to_checksum_address(payer_raw) if payer_raw else None
    tx_value = int(tx.get("value", "0x0"), 16)

    gas_used = int(rc["gasUsed"], 16)
    eff_price = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
    fee_wei = gas_used * eff_price

    sender_delta: Optional[int] = None
    vault_delta: Optional[int] = None
    quota_before: Optional[int] = None
    quota_after: Optional[int] = None
    quota_delta: Optional[int] = None
    quota_reserved, quota_rem_log = _extract_quota_reserved(rc.get("logs") or [], payer)

    if block_num > 0:
        try:
            b_prev = rpc.get_balance(sender, block_num - 1)
            b_curr = rpc.get_balance(sender, block_num)
            sender_delta = b_curr - b_prev
        except Exception:
            sender_delta = None
        if payer is not None:
            try:
                v_prev = rpc.read_locked_balance_at(payer, block_num - 1)
                v_curr = rpc.read_locked_balance_at(payer, block_num)
                vault_delta = v_curr - v_prev
            except Exception:
                vault_delta = None
            if (
                hasattr(rpc, "read_challenge_quota")
                and (
                    payer.lower() == CHALLENGE_SPONSOR_ADDRESS.lower()
                    or (to_addr and to_addr.lower() == CHALLENGE_SPONSOR_ADDRESS.lower())
                    or quota_reserved is not None
                )
            ):
                target_cs = payer if payer.lower() == CHALLENGE_SPONSOR_ADDRESS.lower() else CHALLENGE_SPONSOR_ADDRESS
                try:
                    q_prev = rpc.read_challenge_quota(sender, block_num - 1, target_cs)["remaining_wei"]
                    q_curr = rpc.read_challenge_quota(sender, block_num, target_cs)["remaining_wei"]
                    quota_before = int(q_prev)
                    quota_after = int(q_curr)
                    quota_delta = quota_after - quota_before
                except Exception:
                    pass
        elif (
            hasattr(rpc, "read_challenge_quota")
            and to_addr is not None
            and to_addr.lower() == CHALLENGE_SPONSOR_ADDRESS.lower()
        ):
            try:
                q_prev = rpc.read_challenge_quota(sender, block_num - 1, CHALLENGE_SPONSOR_ADDRESS)["remaining_wei"]
                q_curr = rpc.read_challenge_quota(sender, block_num, CHALLENGE_SPONSOR_ADDRESS)["remaining_wei"]
                quota_before = int(q_prev)
                quota_after = int(q_curr)
                quota_delta = quota_after - quota_before
            except Exception:
                pass

    if tx_type != TX_TYPE_SPONSORED:
        bearer = "SENDER_EOA"
        outcome = "SELF_PAID_SUCCESS" if status == 1 else "SELF_PAID_REVERT"
    elif status == 1:
        bearer = "SPONSOR_VAULT"
        outcome = "SPONSORED_SUCCESS"
    else:
        # 3-layer attribution: QuotaReserved log + ChallengeSponsor archive budget delta + sender balance delta.
        # Shared SponsorRegistry vault deltas alone are noisy under concurrent traffic.
        if quota_reserved is not None or (quota_delta is not None and quota_delta < 0):
            bearer = "SPONSOR_VAULT"
            outcome = "SPONSORED_APP_REVERT"
        elif sender_delta is not None and sender_delta <= -fee_wei and fee_wei > 0:
            bearer = "SENDER_EOA"
            outcome = "SPONSOR_REJECTED_ON_CHAIN"
        elif (vault_delta is not None and vault_delta <= -fee_wei and fee_wei > 0) or sender_delta == 0:
            bearer = "SPONSOR_VAULT"
            outcome = "SPONSORED_APP_REVERT"
        elif len(rc.get("logs", [])) > 0:
            bearer = "SPONSOR_VAULT"
            outcome = "SPONSORED_APP_REVERT"
        else:
            bearer = "UNKNOWN_REVERT"
            outcome = "SPONSORED_OR_REJECTED_REVERT"

    return TxAttribution(
        tx_hash=tx_hash,
        tx_type=tx_type,
        block_number=block_num,
        tx_index=tx_idx,
        status=status,
        outcome=outcome,
        sender=sender,
        to=to_addr,
        payer=payer,
        gas_used=gas_used,
        effective_gas_price_wei=eff_price,
        fee_charged_wei=fee_wei,
        sender_delta_wei=sender_delta,
        vault_delta_wei=vault_delta,
        fee_bearer=bearer,
        explorer_url=f"{ATLANTIC_EXPLORER}/tx/{tx_hash}",
        quota_reserved_wei=quota_reserved,
        quota_remaining_after_log_wei=quota_rem_log,
        quota_before_wei=quota_before,
        quota_after_wei=quota_after,
        quota_delta_wei=quota_delta,
    )


def format_markdown_table(rows: List[TxAttribution]) -> str:
    lines = [
        "| TX Hash | Type | Block | Status | Outcome | Sender Δ (wei) | Vault Δ (wei) | Fee Charged (PROS) | Fee Bearer |",
        "| --- | :---: | :---: | :---: | --- | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        short = f"[`{r.tx_hash[:10]}...{r.tx_hash[-6:]}`]({r.explorer_url})"
        t_str = f"`0x{r.tx_type:02x}`"
        st_str = "1" if r.status == 1 else "0"
        sd_str = f"{r.sender_delta_wei:,}" if r.sender_delta_wei is not None else "n/a"
        vd_str = f"{r.vault_delta_wei:,}" if r.vault_delta_wei is not None else "n/a"
        lines.append(
            f"| {short} | {t_str} | {r.block_number} | {st_str} | `{r.outcome}` | {sd_str} | {vd_str} | {r.fee_charged_wei / 1e18:.8f} | **{r.fee_bearer}** |"
        )
    return "\n".join(lines)


def verify_proof_bundle(rpc: PharosRpc, proofs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Re-verify recorded live proofs against on-chain Atlantic state and deltas."""
    results: List[Dict[str, Any]] = []
    passed = 0
    for item in proofs:
        txh = item["tx_hash"]
        attr = inspect_tx_attribution(rpc, txh)
        mismatches: List[str] = []
        if "expected_status" in item and attr.status != int(item["expected_status"]):
            mismatches.append(f"status {attr.status} != {item['expected_status']}")
        if "expected_outcome" in item and attr.outcome != item["expected_outcome"]:
            mismatches.append(f"outcome {attr.outcome} != {item['expected_outcome']}")
        if "expected_fee_bearer" in item and attr.fee_bearer != item["expected_fee_bearer"]:
            mismatches.append(f"fee_bearer {attr.fee_bearer} != {item['expected_fee_bearer']}")
        if "expected_sender_delta_wei" in item and attr.sender_delta_wei != int(item["expected_sender_delta_wei"]):
            mismatches.append(f"sender_delta {attr.sender_delta_wei} != {item['expected_sender_delta_wei']}")
        if "expected_vault_delta_wei" in item and item["expected_vault_delta_wei"] is not None:
            if attr.vault_delta_wei != int(item["expected_vault_delta_wei"]):
                mismatches.append(f"vault_delta {attr.vault_delta_wei} != {item['expected_vault_delta_wei']}")
        if "expected_quota_reserved_wei" in item:
            exp_qr = item["expected_quota_reserved_wei"]
            if (exp_qr is None and attr.quota_reserved_wei is not None) or (
                exp_qr is not None and attr.quota_reserved_wei != int(exp_qr)
            ):
                mismatches.append(f"quota_reserved {attr.quota_reserved_wei} != {exp_qr}")
        if "expected_quota_delta_wei" in item and item["expected_quota_delta_wei"] is not None:
            if attr.quota_delta_wei != int(item["expected_quota_delta_wei"]):
                mismatches.append(f"quota_delta {attr.quota_delta_wei} != {item['expected_quota_delta_wei']}")
        ok = len(mismatches) == 0
        if ok:
            passed += 1
        results.append({"name": item.get("name", txh), "tx_hash": txh, "ok": ok, "mismatches": mismatches, "attribution": attr.to_dict()})
    return {"all_ok": passed == len(proofs), "total": len(proofs), "passed": passed, "results": results}
