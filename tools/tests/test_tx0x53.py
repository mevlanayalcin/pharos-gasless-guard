"""Unit tests for 0x53 RLP encoding, EIP golden vector, EIP-712 vouchers, preflight, monitor, and reconciler."""

from __future__ import annotations

from typing import Any, Dict

from eth_abi import decode
from eth_account import Account
from eth_utils import keccak

from pharos_gasguard.cli import (
    GOLDEN_PAYER_DIGEST,
    GOLDEN_SENDER_DIGEST,
    GOLDEN_TX_HASH,
    run_golden_vector,
)
from pharos_gasguard.constants import ATLANTIC_CHAIN_ID, CORE_SPONSOR_ADDRESS, WARMUP_SPONSOR_ADDRESS
from pharos_gasguard.monitor import format_prometheus, snapshot_sponsor
from pharos_gasguard.preflight import classify_rpc_error, compute_water_level, run_preflight
from pharos_gasguard.reconciler import format_markdown_table, inspect_tx_attribution, verify_proof_bundle
from pharos_gasguard.rpc import PharosRpc, RpcError
from pharos_gasguard.tx0x53 import (
    SponsoredTx,
    decode_signed,
    encode_signed,
    recover_eoa_payer,
    sign_eoa_payer,
    sign_sender,
    tx_hash,
)
from pharos_gasguard.voucher import sign_voucher_payer_data


class FakeRpc:
    def __init__(
        self,
        *,
        locked_wei: int = 1000 * 10**18,
        max_gas_price_wei: int = 20_000_000_000,
        base_fee_wei: int = 1_000_000_000,
        will_pay_ok: bool = True,
        inner_reverts: bool = False,
        nonce: int = 1,
        bal_wei: int = 10**16,
        is_exist: bool | None = None,
    ):
        self.locked_wei = locked_wei
        self.max_gas_price_wei = max_gas_price_wei
        self.base_fee_wei = base_fee_wei
        self.will_pay_ok = will_pay_ok
        self.inner_reverts = inner_reverts
        self.nonce = nonce
        self.bal_wei = bal_wei
        self.is_exist = (nonce > 0 or bal_wei > 0) if is_exist is None else is_exist

    def get_account_proof(self, addr: str, tag: str | int = "latest") -> Dict[str, Any]:
        return {"address": addr, "nonce": hex(self.nonce), "balance": hex(self.bal_wei), "isExist": self.is_exist}

    def get_nonce(self, addr: str, tag: str = "latest") -> int:
        return self.nonce

    def get_balance(self, addr: str, tag: str | int = "latest") -> int:
        # Simulate historical block delta checks for reconciler cases
        if tag == 99:
            return 5_000_000_000_000_000
        if tag == 100:  # SPONSORED_SUCCESS (delta=0)
            return 5_000_000_000_000_000
        if tag == 101:
            return 5_000_000_000_000_000
        if tag == 102:  # SPONSORED_APP_REVERT (delta=0)
            return 5_000_000_000_000_000
        if tag == 103:
            return 5_000_000_000_000_000
        if tag == 104:  # SPONSOR_REJECTED_ON_CHAIN (delta=-45_000_000_000_000)
            return 5_000_000_000_000_000 - 45_000_000_000_000
        if tag == 105:
            return 5_000_000_000_000_000
        if tag == 106:  # SELF_PAID_SUCCESS (delta=-45_000_000_000_000)
            return 5_000_000_000_000_000 - 45_000_000_000_000
        return self.bal_wei

    def get_code(self, addr: str, tag: str = "latest") -> bytes:
        if addr.lower() in (WARMUP_SPONSOR_ADDRESS.lower(), CORE_SPONSOR_ADDRESS.lower()):
            return b"\x60\x80"
        return b""

    def get_block(self, tag: str = "latest") -> Dict[str, Any]:
        return {"number": hex(34_120_000), "baseFeePerGas": hex(self.base_fee_wei)}

    def read_chain_config(self) -> Dict[str, str]:
        return {"sponsor.enabled": "true", "consensus.max_block_txs_size": "1000"}

    def read_locked_balance_at(self, payer: str, block_tag: str | int = "latest") -> int:
        if block_tag in (99, 101, 103, 104, 105, 106):
            return 1000 * 10**18
        if block_tag in (100, 102):
            return 1000 * 10**18 - 45_000_000_000_000
        return self.locked_wei

    def read_registry_state(self, payer: str, registry: str = "") -> Dict[str, Any]:
        return {
            "registry": registry,
            "payer": payer,
            "paused": False,
            "locked_balance_wei": self.locked_wei,
            "max_gas_price_wei": self.max_gas_price_wei,
            "withdraw_pending_amount_wei": 0,
            "withdraw_unlock_time": 0,
        }

    def call_will_pay(self, **kwargs) -> tuple[bool, str]:
        if self.will_pay_ok:
            return True, "willPay returned canonical true"
        return False, "willPay returned false"

    def eth_call(self, tx_obj: Dict[str, Any], block_tag: str = "latest") -> bytes:
        if self.inner_reverts and not tx_obj.get("data", "").startswith("0x1e0cf379"):
            raise RpcError(3, "execution reverted: ZeroValueNotAllowed()", "0x")
        return b"\x00" * 32

    def get_tx(self, h: str) -> Dict[str, Any]:
        if h == "0xsp_ok":
            return {"type": "0x53", "from": "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", "to": "0x1111111111111111111111111111111111111111", "payer": WARMUP_SPONSOR_ADDRESS}
        if h == "0xsp_app_rev":
            return {"type": "0x53", "from": "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", "to": "0x1111111111111111111111111111111111111111", "payer": WARMUP_SPONSOR_ADDRESS}
        if h == "0xsp_rej":
            return {"type": "0x53", "from": "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", "to": "0x1111111111111111111111111111111111111111", "payer": CORE_SPONSOR_ADDRESS}
        return {"type": "0x2", "from": "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", "to": "0x2222222222222222222222222222222222222222"}

    def get_receipt(self, h: str) -> Dict[str, Any]:
        mapping = {
            "0xsp_ok": (100, 1),
            "0xsp_app_rev": (102, 0),
            "0xsp_rej": (104, 0),
            "0xself": (106, 1),
        }
        blk, st = mapping[h]
        return {
            "blockNumber": hex(blk),
            "transactionIndex": hex(0),
            "status": hex(st),
            "gasUsed": hex(45_000),
            "effectiveGasPrice": hex(1_000_000_000),
            "logs": [],
        }


def test_eip_golden_vector_exact_match() -> None:
    res = run_golden_vector()
    assert res["ok"] is True
    assert res["recovered_sender"].lower() == "0x19e7e376e7c213b7e7e7e46cc70a5dd086daff2a"
    assert res["payer"].lower() == "0x1563915e194d8cfba1943570603f7606a3115508"
    assert res["payer_digest"] == GOLDEN_PAYER_DIGEST
    assert res["sender_digest"] == GOLDEN_SENDER_DIGEST
    assert res["transaction_hash"] == GOLDEN_TX_HASH


def test_eoa_sponsor_roundtrip_and_domain_separation() -> None:
    sender_acct = Account.create()
    payer_acct = Account.create()
    pdata = sign_eoa_payer(
        payer_acct.key.hex(),
        chain_id=ATLANTIC_CHAIN_ID,
        sender=sender_acct.address,
        nonce=3,
        max_priority_fee_per_gas=1_000_000_000,
        max_fee_per_gas=1_000_000_000,
        gas_limit=100_000,
    )
    assert len(pdata) == 65
    tx = SponsoredTx(
        chain_id=ATLANTIC_CHAIN_ID,
        nonce=3,
        max_priority_fee_per_gas=1_000_000_000,
        max_fee_per_gas=1_000_000_000,
        gas_limit=100_000,
        to="0x000000000000000000000000000000000000dEaD",
        value=0,
        data=b"\x12\x34",
        payer=payer_acct.address,
        payer_data=pdata,
    )
    sign_sender(tx, sender_acct.key.hex())
    raw = encode_signed(tx)
    assert raw[0] == 0x53
    dec, rec_sender = decode_signed(raw)
    assert rec_sender == sender_acct.address
    assert recover_eoa_payer(dec, rec_sender) == payer_acct.address
    assert tx_hash(raw).startswith("0x") and len(tx_hash(raw)) == 66


def test_voucher_encoding_structure() -> None:
    signer = Account.create()
    sender = Account.create()
    target = "0x3dF046586E67937b2dC1cBBD376DA36a23503bae"
    sel = keccak(text="execute(uint256)")[:4]
    blob = sign_voucher_payer_data(
        signer.key.hex(),
        ATLANTIC_CHAIN_ID,
        CORE_SPONSOR_ADDRESS,
        sender.address,
        0,
        target,
        sel,
        0,
        200_000,
        1_800_000_000,
        77,
    )
    deadline, max_gas, v_id, sig = decode(["uint64", "uint64", "uint64", "bytes"], blob)
    assert deadline == 1_800_000_000
    assert max_gas == 200_000
    assert v_id == 77
    assert len(sig) == 65


def test_preflight_blocks_below_water_level_and_warns_on_revert() -> None:
    sender = Account.create().address
    tx = SponsoredTx(
        chain_id=ATLANTIC_CHAIN_ID,
        nonce=1,
        max_priority_fee_per_gas=1_000_000_000,
        max_fee_per_gas=1_000_000_000,
        gas_limit=150_000,
        to="0x000000000000000000000000000000000000dEaD",
        value=0,
        data=b"\x01\x02\x03\x04",
        payer=WARMUP_SPONSOR_ADDRESS,
    )
    # 0.64 PHRS < 20 PHRS water level at 1 Gwei (M=1000, G=20M, P=1 Gwei) -> BLOCK!
    rep_low = run_preflight(FakeRpc(locked_wei=64 * 10**16), tx, sender_address=sender)
    assert rep_low.verdict == "BLOCK"
    assert "BELOW_WATER_LEVEL" in rep_low.summary

    rep_rev = run_preflight(FakeRpc(locked_wei=1000 * 10**18, inner_reverts=True), tx, sender_address=sender)
    assert rep_rev.verdict == "WARN_REVERT_QUOTA_RISK"

    rep_ok = run_preflight(FakeRpc(locked_wei=1000 * 10**18, inner_reverts=False), tx, sender_address=sender)
    assert rep_ok.verdict == "ALLOW"


def test_monitor_and_reconciler_four_outcomes() -> None:
    rpc = FakeRpc(locked_wei=1000 * 10**18)
    snap_ok = snapshot_sponsor(rpc, WARMUP_SPONSOR_ADDRESS, assumed_max_gas_price_gwei=20.0)
    assert snap_ok.status == "HEALTHY"
    snap_low = snapshot_sponsor(FakeRpc(locked_wei=5 * 10**15), WARMUP_SPONSOR_ADDRESS, assumed_max_gas_price_gwei=1.0)
    assert snap_low.status == "CRITICAL_BELOW_WATER_LEVEL"
    assert compute_water_level(1000, 20_000_000, 10**9) == 20 * 10**18

    r_ok = inspect_tx_attribution(rpc, "0xsp_ok")
    r_app = inspect_tx_attribution(rpc, "0xsp_app_rev")
    r_rej = inspect_tx_attribution(rpc, "0xsp_rej")
    r_self = inspect_tx_attribution(rpc, "0xself")

    assert r_ok.outcome == "SPONSORED_SUCCESS" and r_ok.fee_bearer == "SPONSOR_VAULT"
    assert r_app.outcome == "SPONSORED_APP_REVERT" and r_app.fee_bearer == "SPONSOR_VAULT"
    assert r_rej.outcome == "SPONSOR_REJECTED_ON_CHAIN" and r_rej.fee_bearer == "SENDER_EOA"
    assert r_self.outcome == "SELF_PAID_SUCCESS" and r_self.fee_bearer == "SENDER_EOA"

    md = format_markdown_table([r_ok, r_app, r_rej, r_self])
    assert "SPONSORED_APP_REVERT" in md and "SPONSOR_REJECTED_ON_CHAIN" in md
    assert "SPONSOR_BELOW_WATER_LEVEL" in classify_rpc_error("TX_SPONSOR_BELOW_WATER_LEVEL")
    assert "ACCOUNT_NOT_ACTIVATED (80004)" in classify_rpc_error("errcode: 80004, errmsg: INVALID_ACCOUNT_ADDRESS")
    assert "SPONSOR_GASPRICE_TOO_HIGH (165)" in classify_rpc_error("errcode: 165, errmsg: TX_SPONSOR_GASPRICE_TOO_HIGH")


def test_activation_is_exist_and_admission_precedence() -> None:
    sender = Account.create().address
    tx = SponsoredTx(
        chain_id=ATLANTIC_CHAIN_ID,
        nonce=0,
        max_priority_fee_per_gas=1_000_000_000,
        max_fee_per_gas=1_000_000_000,
        gas_limit=150_000,
        to="0x000000000000000000000000000000000000dEaD",
        value=0,
        data=b"\x01\x02\x03\x04",
        payer=WARMUP_SPONSOR_ADDRESS,
    )
    # 1. isExist=False at nonce=0, bal=0 -> 80004 block
    rep_unact = run_preflight(FakeRpc(nonce=0, bal_wei=0, is_exist=False), tx, sender_address=sender)
    assert rep_unact.verdict == "BLOCK"
    assert "80004" in rep_unact.summary

    # 2. Activated via 0.001 PHRS transfer while nonce still 0 -> PASS
    rep_nonce0_ok = run_preflight(FakeRpc(nonce=0, bal_wei=10**15, is_exist=True), tx, sender_address=sender)
    assert rep_nonce0_ok.verdict == "ALLOW"

    # 3. Water-level (164) takes precedence over maxGasPrice (165) when locked=3.85 PHRS, maxGasPrice=0.2 gwei, tx.maxFee=1 gwei
    rep_164 = run_preflight(
        FakeRpc(locked_wei=385 * 10**16, max_gas_price_wei=200_000_000, nonce=0, bal_wei=10**15, is_exist=True),
        tx,
        sender_address=sender,
    )
    assert rep_164.verdict == "BLOCK"
    assert "BELOW_WATER_LEVEL (164)" in rep_164.summary

    # 4. Once locked >= W (W = 3.85 PHRS at P=0.1925 gwei), tx.maxFee=1 gwei hits 165
    rep_165 = run_preflight(
        FakeRpc(locked_wei=4 * 10**18, max_gas_price_wei=192_500_000, nonce=0, bal_wei=10**15, is_exist=True),
        tx,
        sender_address=sender,
    )
    assert rep_165.verdict == "BLOCK"
    assert "TX_SPONSOR_GASPRICE_TOO_HIGH (165)" in rep_165.summary

    # 4b. Unregistered / EOA sponsor with locked=0, maxGasPriceOf=0 -> W=0 passes 164, hits 165
    rep_eoa_165 = run_preflight(
        FakeRpc(locked_wei=0, max_gas_price_wei=0, nonce=0, bal_wei=10**15, is_exist=True),
        tx,
        sender_address=sender,
    )
    assert rep_eoa_165.verdict == "BLOCK"
    assert "TX_SPONSOR_GASPRICE_TOO_HIGH (165)" in rep_eoa_165.summary

    # 5. Below baseFee hits fee_floor first
    tx_low_fee = SponsoredTx(
        chain_id=ATLANTIC_CHAIN_ID,
        nonce=0,
        max_priority_fee_per_gas=200_000_000,
        max_fee_per_gas=200_000_000,
        gas_limit=150_000,
        to="0x000000000000000000000000000000000000dEaD",
        value=0,
        data=b"\x01\x02\x03\x04",
        payer=WARMUP_SPONSOR_ADDRESS,
    )
    rep_floor = run_preflight(
        FakeRpc(locked_wei=4 * 10**18, max_gas_price_wei=200_000_000, nonce=0, bal_wei=10**15, is_exist=True),
        tx_low_fee,
        sender_address=sender,
    )
    assert rep_floor.verdict == "BLOCK"
    assert "FEE_BELOW_BASE_FEE" in rep_floor.summary


def test_call_will_pay_forwards_gas_price_and_state_override() -> None:
    rpc = PharosRpc("http://127.0.0.1:1")
    recorded = []

    def fake_call(method: str, params: list) -> Any:
        recorded.append((method, params))
        if len(params) == 3:
            return "0x" + ("00" * 32)
        return "0x"

    rpc.call = fake_call  # type: ignore[method-assign]
    try:
        sender = Account.create().address
        ok, msg = rpc.call_will_pay(
            payer=WARMUP_SPONSOR_ADDRESS,
            chain_id=ATLANTIC_CHAIN_ID,
            sender=sender,
            nonce=0,
            gas_limit=15_000_000,
            max_fee_per_gas=1_000_000_000,
            max_priority_fee_per_gas=1_000_000_000,
            to=WARMUP_SPONSOR_ADDRESS,
            value=0,
            data=b"\x12\x34",
            payer_data=b"",
        )
        assert ok is False and "false" in msg
        assert len(recorded) == 1
        method, params = recorded[0]
        assert method == "eth_call"
        assert params[0]["gasPrice"] == hex(1_000_000_000)
        assert sender in params[2] and int(params[2][sender]["balance"], 16) >= 10**18
    finally:
        rpc.close()


def test_prometheus_and_verify_proof_bundle() -> None:
    rpc = FakeRpc(locked_wei=1000 * 10**18, max_gas_price_wei=20_000_000_000)
    snap = snapshot_sponsor(rpc, WARMUP_SPONSOR_ADDRESS)
    prom = format_prometheus([snap])
    assert "pharos_sponsor_locked_wei{" in prom
    assert "pharos_sponsor_water_level_wei{" in prom
    assert 'pharos_sponsor_healthy{sponsor="' in prom

    good = verify_proof_bundle(
        rpc,
        [
            {
                "name": "ok",
                "tx_hash": "0xsp_ok",
                "expected_status": 1,
                "expected_outcome": "SPONSORED_SUCCESS",
                "expected_fee_bearer": "SPONSOR_VAULT",
                "expected_sender_delta_wei": 0,
                "expected_vault_delta_wei": -45_000_000_000_000,
            }
        ],
    )
    assert good["all_ok"] is True and good["passed"] == 1

    bad = verify_proof_bundle(
        rpc,
        [
            {
                "name": "bad",
                "tx_hash": "0xsp_rej",
                "expected_fee_bearer": "SPONSOR_VAULT",
            }
        ],
    )
    assert bad["all_ok"] is False and bad["passed"] == 0


def test_challenge_sponsor_check_payment_and_quota_reserved_forensics() -> None:
    from eth_abi import encode
    from pharos_gasguard.constants import CHALLENGE_SPONSOR_ADDRESS, QUOTA_RESERVED_TOPIC

    class ChallengeFakeRpc(FakeRpc):
        def get_code(self, addr: str, tag: str = "latest") -> bytes:
            if addr.lower() == CHALLENGE_SPONSOR_ADDRESS.lower():
                return b"\x60\x80"
            return super().get_code(addr, tag)

        def read_challenge_quota(self, account: str, block_tag: str | int = "latest", challenge_addr: str = CHALLENGE_SPONSOR_ADDRESS) -> Dict[str, Any]:
            if block_tag == 199:
                return {"granted": True, "remaining_wei": 20_000_000_000_000_000, "remaining_pros": 0.02}
            if block_tag == 200:
                return {"granted": True, "remaining_wei": 19_850_000_000_000_000, "remaining_pros": 0.01985}
            return {"granted": False, "remaining_wei": 0, "remaining_pros": 0.0}

        def call_challenge_check_payment(self, **kwargs) -> Dict[str, Any]:
            return {
                "decision_code": 9,
                "decision": "InsufficientBudget",
                "approved": False,
                "reserve_wei": 150_000_000_000_000,
                "remaining_wei": 0,
            }

        def get_tx(self, h: str) -> Dict[str, Any]:
            return {
                "type": "0x53",
                "from": "0x745Fb15AA3E33a6B240955B053c971667F3A3f24",
                "to": "0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983",
                "payer": CHALLENGE_SPONSOR_ADDRESS,
            }

        def get_receipt(self, h: str) -> Dict[str, Any]:
            log_data = "0x" + encode(["uint256", "uint256"], [150_000_000_000_000, 19_850_000_000_000_000]).hex()
            return {
                "blockNumber": hex(200),
                "transactionIndex": hex(0),
                "status": "0x0",
                "gasUsed": hex(48_000),
                "effectiveGasPrice": hex(1_000_000_000),
                "logs": [
                    {
                        "address": CHALLENGE_SPONSOR_ADDRESS,
                        "topics": [QUOTA_RESERVED_TOPIC],
                        "data": log_data,
                    }
                ],
            }

        def get_balance(self, addr: str, tag: str | int = "latest") -> int:
            return 19_979_000_000_000_000

    rpc = ChallengeFakeRpc(will_pay_ok=False)
    sender = "0x24495Ba84271e02B09AaaaaE28448A08c78957E5"
    tx = SponsoredTx(
        chain_id=ATLANTIC_CHAIN_ID,
        nonce=1,
        max_priority_fee_per_gas=0,
        max_fee_per_gas=1_000_000_000,
        gas_limit=150_000,
        to="0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983",
        value=0,
        data="0xa444f5e9" + "00" * 31 + "01",
        payer=CHALLENGE_SPONSOR_ADDRESS,
    )
    rep = run_preflight(rpc, tx, sender_address=sender)
    assert rep.verdict == "BLOCK"
    assert "InsufficientBudget" in rep.summary

    # Verify 3-layer QuotaReserved + archive remainingBudgetWei attribution on app revert
    attr = inspect_tx_attribution(rpc, "0xcs_revert")
    assert attr.outcome == "SPONSORED_APP_REVERT"
    assert attr.fee_bearer == "SPONSOR_VAULT"
    assert attr.sender_delta_wei == 0
    assert attr.quota_reserved_wei == 150_000_000_000_000
    assert attr.quota_before_wei == 20_000_000_000_000_000
    assert attr.quota_after_wei == 19_850_000_000_000_000
    assert attr.quota_delta_wei == -150_000_000_000_000
