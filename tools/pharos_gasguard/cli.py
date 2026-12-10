"""CLI entrypoint for pharos-gasguard."""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from typing import List, Optional

from eth_account import Account
from eth_utils import to_checksum_address

from .constants import (
    ATLANTIC_CHAIN_ID,
    ATLANTIC_RPC_URL,
    CHALLENGE_SPONSOR_ADDRESS,
    CORE_SPONSOR_ADDRESS,
    SPONSOR_REGISTRY_ADDRESS,
    WARMUP_SPONSOR_ADDRESS,
)
from .monitor import format_prometheus, monitor_pools, serve_prometheus_and_alerts
from .preflight import classify_rpc_error, run_preflight
from .reconciler import format_markdown_table, inspect_tx_attribution, verify_proof_bundle
from .rpc import PharosRpc, RpcError, selector_of
from .tx0x53 import SponsoredTx, decode_signed, payer_digest, sender_digest, sign_sender, tx_hash

# Official Pharos EIP golden vector (PharosNetwork/pharos-proposal/proposals/sponsored_transaction.md)
GOLDEN_PAYER_DIGEST = "0xa869aff4d1e5e7842591555af8f4d4ae957f4f16ce67846dae43ce4917401143"
GOLDEN_SENDER_DIGEST = "0xbcdd6a47eb61aebd0bf0c10495715e0b79117e7574f9c29232a13c1dd469e761"
GOLDEN_SIGNED_TX = (
    "0x53f8aa82053980010a82c3508080826000c0941563915e194d8cfba1943570603f7606a3115508"
    "b8418db884349cab407ff72e20e2210dce9c197fb20972669e5229c63b6797a9786813be0756a50d"
    "40116344bea784813e3edc06c12297b69c28bb517609c3da324f0001a095792930f25103b264d021"
    "4d94b1474761e60ac682fcf4fb872025f7fc0464d0a04ada0eb20f64b5be56c19f9c34fcf0260791"
    "29a9393da5d5171ab398a1d441eb"
)
GOLDEN_TX_HASH = "0xc66e09ea428485b2dbf61a7c74b39acaf302aa8670b3dd7d4f212c06709607fe"


def run_golden_vector() -> dict:
    decoded, recovered_sender = decode_signed(GOLDEN_SIGNED_TX)
    pd = "0x" + payer_digest(
        decoded.chain_id,
        recovered_sender,
        decoded.nonce,
        decoded.max_priority_fee_per_gas,
        decoded.max_fee_per_gas,
        decoded.gas_limit,
    ).hex()
    sd = "0x" + sender_digest(decoded).hex()
    re_encoded = "0x" + encode_signed_hex(decoded)
    computed_hash = tx_hash(re_encoded)
    assert pd == GOLDEN_PAYER_DIGEST, f"payer_digest mismatch: {pd}"
    assert sd == GOLDEN_SENDER_DIGEST, f"sender_digest mismatch: {sd}"
    assert re_encoded == GOLDEN_SIGNED_TX, f"encoded tx mismatch: {re_encoded}"
    assert computed_hash == GOLDEN_TX_HASH, f"tx hash mismatch: {computed_hash}"
    return {
        "ok": True,
        "recovered_sender": recovered_sender,
        "payer": decoded.payer,
        "payer_digest": pd,
        "sender_digest": sd,
        "transaction_hash": computed_hash,
    }


def encode_signed_hex(tx: SponsoredTx) -> str:
    from .tx0x53 import encode_signed

    return encode_signed(tx).hex()


def cmd_golden(args: argparse.Namespace) -> int:
    res = run_golden_vector()
    print(json.dumps(res, indent=2))
    return 0


def cmd_monitor(args: argparse.Namespace) -> int:
    pairs: List[tuple[str, Optional[float]]] = []
    if args.sponsor:
        for item in args.sponsor:
            if ":" in item:
                addr, gwei = item.split(":", 1)
                pairs.append((addr, float(gwei)))
            else:
                pairs.append((item, args.max_gas_price_gwei))
    else:
        pairs = [
            (CHALLENGE_SPONSOR_ADDRESS, args.max_gas_price_gwei),
            (WARMUP_SPONSOR_ADDRESS, args.max_gas_price_gwei),
            (CORE_SPONSOR_ADDRESS, args.max_gas_price_gwei),
        ]
    if args.serve_port is not None:
        serve_prometheus_and_alerts(
            args.rpc,
            pairs,
            port=args.serve_port,
            interval_sec=args.interval,
            webhook_url=args.webhook,
        )
        return 0
    rpc = PharosRpc(args.rpc)
    try:
        snaps = monitor_pools(rpc, pairs)
        if args.prometheus:
            print(format_prometheus(snaps), end="")
        else:
            print(json.dumps([s.to_dict() for s in snaps], indent=2))
        return 0
    finally:
        rpc.close()


def cmd_status(args: argparse.Namespace) -> int:
    rpc = PharosRpc(args.rpc)
    try:
        addr = to_checksum_address(args.address)
        proof = rpc.get_account_proof(addr)
        nonce = rpc.get_nonce(addr)
        bal = rpc.get_balance(addr)
        code = rpc.get_code(addr)
        out: dict = {
            "address": addr,
            "is_exist": bool(proof.get("isExist", nonce > 0 or bal > 0)),
            "nonce": nonce,
            "balance_wei": bal,
            "balance_pros": bal / 1e18,
            "code_size": len(code),
            "challenge_sponsor_quota": rpc.read_challenge_quota(addr),
            "warmup_allowance": rpc.read_warmup_allowance(addr),
        }
        reg = rpc.read_registry_state(addr)
        if reg["locked_balance_wei"] > 0 or reg["max_gas_price_wei"] > 0:
            out["sponsor_registry"] = reg
        print(json.dumps(out, indent=2))
        return 0
    finally:
        rpc.close()


def cmd_verify_proofs(args: argparse.Namespace) -> int:
    bundle = json.loads(Path(args.proof_file).read_text())
    proofs = bundle["tx_proofs"] if isinstance(bundle, dict) else bundle
    rpc = PharosRpc(args.rpc)
    try:
        report = verify_proof_bundle(rpc, proofs)
        print(json.dumps({"all_ok": report["all_ok"], "passed": report["passed"], "total": report["total"]}, indent=2))
        attrs = []
        for r in report["results"]:
            if not r["ok"]:
                print(f"MISMATCH {r['name']}: {r['mismatches']}", file=sys.stderr)
        from .reconciler import TxAttribution

        for r in report["results"]:
            attrs.append(TxAttribution(**r["attribution"]))
        print(format_markdown_table(attrs))
        return 0 if report["all_ok"] else 1
    finally:
        rpc.close()


def cmd_ui(args: argparse.Namespace) -> int:
    web_dir = Path(args.dir) if args.dir else Path(__file__).resolve().parents[2] / "web"
    handler = partial(SimpleHTTPRequestHandler, directory=str(web_dir))
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"Serving pharos-gasguard console from {web_dir} at http://127.0.0.1:{args.port}", flush=True)
    srv.serve_forever()
    return 0


def cmd_preflight(args: argparse.Namespace) -> int:
    rpc = PharosRpc(args.rpc)
    try:
        sender = to_checksum_address(args.sender)
        nonce = args.nonce if args.nonce is not None else rpc.get_nonce(sender)
        tx = SponsoredTx(
            chain_id=args.chain_id,
            nonce=nonce,
            max_priority_fee_per_gas=args.max_priority_fee_wei,
            max_fee_per_gas=args.max_fee_wei,
            gas_limit=args.gas_limit,
            to=args.to,
            value=args.value_wei,
            data=args.data,
            payer=args.payer,
            payer_data=args.payer_data,
        )
        rep = run_preflight(
            rpc,
            tx,
            sender_address=sender,
            assumed_payer_max_gas_price=args.payer_max_gas_price_wei,
        )
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.verdict == "ALLOW" else (2 if rep.verdict == "WARN_REVERT_QUOTA_RISK" else 1)
    finally:
        rpc.close()


def cmd_send(args: argparse.Namespace) -> int:
    rpc = PharosRpc(args.rpc)
    try:
        acct = Account.from_key(args.private_key)
        nonce = args.nonce if args.nonce is not None else rpc.get_nonce(acct.address)
        tx = SponsoredTx(
            chain_id=args.chain_id,
            nonce=nonce,
            max_priority_fee_per_gas=args.max_priority_fee_wei,
            max_fee_per_gas=args.max_fee_wei,
            gas_limit=args.gas_limit,
            to=args.to,
            value=args.value_wei,
            data=args.data,
            payer=args.payer,
            payer_data=args.payer_data,
        )
        sign_sender(tx, args.private_key)
        if not args.skip_preflight:
            rep = run_preflight(rpc, tx, sender_address=acct.address)
            if rep.verdict == "BLOCK" and not args.force:
                print(json.dumps({"aborted": True, "preflight": rep.to_dict()}, indent=2))
                return 1
            if rep.verdict == "WARN_REVERT_QUOTA_RISK" and not args.allow_revert:
                print(json.dumps({"aborted": True, "preflight": rep.to_dict()}, indent=2))
                return 2

        raw_hex = "0x" + encode_signed_hex(tx)
        try:
            h = rpc.send_raw_transaction(raw_hex)
            rc = rpc.wait_for_receipt(h, timeout=45.0)
            attr = inspect_tx_attribution(rpc, h)
            print(json.dumps({"tx_hash": h, "receipt_status": int(rc["status"], 16), "attribution": attr.to_dict()}, indent=2))
            return 0
        except RpcError as exc:
            print(json.dumps({"rpc_error": exc.message, "classified": classify_rpc_error(exc.message), "code": exc.code}, indent=2))
            return 1
    finally:
        rpc.close()


def cmd_reconcile(args: argparse.Namespace) -> int:
    rpc = PharosRpc(args.rpc)
    try:
        rows = [inspect_tx_attribution(rpc, h) for h in args.tx_hashes]
        if args.markdown:
            print(format_markdown_table(rows))
        else:
            print(json.dumps([r.to_dict() for r in rows], indent=2))
        return 0
    finally:
        rpc.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pharos-gasguard")
    p.add_argument("--rpc", default=ATLANTIC_RPC_URL)
    sub = p.add_subparsers(dest="cmd", required=True)

    s_gold = sub.add_parser("golden-test", help="Verify byte-for-byte Pharos 0x53 EIP golden test vector")
    s_gold.set_defaults(func=cmd_golden)

    s_mon = sub.add_parser("monitor", help="Monitor SponsorRegistry locked balances and water-level headroom")
    s_mon.add_argument("--sponsor", action="append", help="Address or Address:MaxGasPriceGwei")
    s_mon.add_argument("--max-gas-price-gwei", type=float, default=None)
    s_mon.add_argument("--prometheus", action="store_true", help="Emit Prometheus text format metrics")
    s_mon.add_argument("--serve-port", type=int, default=None, help="Run /metrics HTTP exporter on port")
    s_mon.add_argument("--webhook", default=None, help="POST JSON alert webhook on non-HEALTHY transitions")
    s_mon.add_argument("--interval", type=float, default=30.0, help="Exporter poll interval in seconds")
    s_mon.set_defaults(func=cmd_monitor)

    s_stat = sub.add_parser("status", help="Inspect account activation (eth_getProof.isExist), allowance, and vault state")
    s_stat.add_argument("address")
    s_stat.set_defaults(func=cmd_status)

    s_pre = sub.add_parser("preflight", help="Run 7-stage protocol-exact preflight guard for a 0x53 sponsored tx")
    s_pre.add_argument("--chain-id", type=int, default=ATLANTIC_CHAIN_ID)
    s_pre.add_argument("--sender", required=True)
    s_pre.add_argument("--nonce", type=int)
    s_pre.add_argument("--to", required=True)
    s_pre.add_argument("--value-wei", type=int, default=0)
    s_pre.add_argument("--data", default="0x")
    s_pre.add_argument("--payer", required=True)
    s_pre.add_argument("--payer-data", default="0x")
    s_pre.add_argument("--gas-limit", type=int, default=200_000)
    s_pre.add_argument("--max-fee-wei", type=int, default=1_000_000_000)
    s_pre.add_argument("--max-priority-fee-wei", type=int, default=1_000_000_000)
    s_pre.add_argument("--payer-max-gas-price-wei", type=int)
    s_pre.set_defaults(func=cmd_preflight)

    s_send = sub.add_parser("send-0x53", help="Preflight, sign, broadcast, and reconcile a 0x53 sponsored tx")
    s_send.add_argument("--chain-id", type=int, default=ATLANTIC_CHAIN_ID)
    s_send.add_argument("--private-key", required=True)
    s_send.add_argument("--nonce", type=int)
    s_send.add_argument("--to", required=True)
    s_send.add_argument("--value-wei", type=int, default=0)
    s_send.add_argument("--data", default="0x")
    s_send.add_argument("--payer", required=True)
    s_send.add_argument("--payer-data", default="0x")
    s_send.add_argument("--gas-limit", type=int, default=200_000)
    s_send.add_argument("--max-fee-wei", type=int, default=1_000_000_000)
    s_send.add_argument("--max-priority-fee-wei", type=int, default=1_000_000_000)
    s_send.add_argument("--skip-preflight", action="store_true")
    s_send.add_argument("--allow-revert", action="store_true")
    s_send.add_argument("--force", action="store_true")
    s_send.set_defaults(func=cmd_send)

    s_rec = sub.add_parser("reconcile", help="Reconcile fee bearer and gas charges for confirmed tx hashes")
    s_rec.add_argument("tx_hashes", nargs="+")
    s_rec.add_argument("--markdown", action="store_true")
    s_rec.set_defaults(func=cmd_reconcile)

    s_vp = sub.add_parser("verify-proofs", help="Verify recorded TX proof bundle against live Atlantic RPC")
    s_vp.add_argument("proof_file", nargs="?", default="evidence/atlantic_proofs.json")
    s_vp.set_defaults(func=cmd_verify_proofs)

    s_ui = sub.add_parser("ui", help="Serve the local browser console against Atlantic RPC")
    s_ui.add_argument("--port", type=int, default=4353)
    s_ui.add_argument("--dir", default=None)
    s_ui.set_defaults(func=cmd_ui)

    return p


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
