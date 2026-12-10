"""Rate-limit-safe Pharos JSON-RPC client and on-chain SponsorRegistry / ChainConfig / Sponsor readers."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional, Tuple

import httpx
from eth_abi import decode, encode
from eth_utils import keccak, to_checksum_address

from .constants import (
    ATLANTIC_RPC_URL,
    CHAIN_CONFIG_ADDRESS,
    CHALLENGE_DECISIONS,
    CHALLENGE_SPONSOR_ADDRESS,
    CORE_SPONSOR_ADDRESS,
    SPONSOR_REGISTRY_ADDRESS,
    WARMUP_SPONSOR_ADDRESS,
)


def selector_of(sig: str) -> bytes:
    return keccak(text=sig)[:4]


class RpcError(RuntimeError):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(f"RPC error {code}: {message} (data={data})")
        self.code = code
        self.message = message
        self.data = data


class PharosRpc:
    def __init__(
        self,
        rpc_url: str = ATLANTIC_RPC_URL,
        min_interval: float = 0.35,
        timeout: float = 20.0,
        max_retries: int = 5,
    ):
        self.rpc_url = rpc_url
        self.min_interval = min_interval
        self.max_retries = max_retries
        self._last_call = 0.0
        self._id = 1
        self._client = httpx.Client(
            timeout=timeout,
            headers={"Content-Type": "application/json", "User-Agent": "pharos-gasguard/0.1.0"},
        )

    def close(self) -> None:
        self._client.close()

    def _pace(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()

    def call(self, method: str, params: list[Any]) -> Any:
        backoff = 1.5
        for attempt in range(self.max_retries):
            self._pace()
            rid = self._id
            self._id += 1
            resp = self._client.post(
                self.rpc_url,
                json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params},
            )
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self.max_retries - 1:
                    resp.raise_for_status()
                time.sleep(backoff)
                backoff = min(backoff * 2.0, 20.0)
                continue
            resp.raise_for_status()
            payload = resp.json()
            if "error" in payload and payload["error"] is not None:
                err = payload["error"]
                raise RpcError(err.get("code", -1), err.get("message", "unknown"), err.get("data"))
            return payload.get("result")
        raise RuntimeError(f"Exhausted retries calling {method}")

    def chain_id(self) -> int:
        return int(self.call("eth_chainId", []), 16)

    def block_number(self) -> int:
        return int(self.call("eth_blockNumber", []), 16)

    def get_block(self, block_tag: str | int = "latest") -> Dict[str, Any]:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        return self.call("eth_getBlockByNumber", [tag, False])

    def get_balance(self, address: str, block_tag: str | int = "latest") -> int:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        return int(self.call("eth_getBalance", [to_checksum_address(address), tag]), 16)

    def get_nonce(self, address: str, block_tag: str | int = "latest") -> int:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        return int(self.call("eth_getTransactionCount", [to_checksum_address(address), tag]), 16)

    def get_code(self, address: str, block_tag: str | int = "latest") -> bytes:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        res = self.call("eth_getCode", [to_checksum_address(address), tag]) or "0x"
        return bytes.fromhex(res[2:])

    def gas_price(self) -> int:
        return int(self.call("eth_gasPrice", []), 16)

    def eth_call(
        self,
        tx_obj: Dict[str, Any],
        block_tag: str | int = "latest",
        state_override: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        if state_override:
            try:
                res = self.call("eth_call", [tx_obj, tag, state_override]) or "0x"
                return bytes.fromhex(res[2:])
            except RpcError as exc:
                if "invalid" not in exc.message.lower() and "param" not in exc.message.lower():
                    raise
        res = self.call("eth_call", [tx_obj, tag]) or "0x"
        return bytes.fromhex(res[2:])

    def get_account_proof(self, address: str, block_tag: str | int = "latest") -> Dict[str, Any]:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        res = self.call("eth_getProof", [to_checksum_address(address), [], tag])
        return res or {}

    def send_raw_transaction(self, raw_bytes_or_hex: bytes | str) -> str:
        raw_hex = raw_bytes_or_hex if isinstance(raw_bytes_or_hex, str) else "0x" + raw_bytes_or_hex.hex()
        if not raw_hex.startswith("0x"):
            raw_hex = "0x" + raw_hex
        return self.call("eth_sendRawTransaction", [raw_hex])

    def get_tx(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        return self.call("eth_getTransactionByHash", [tx_hash])

    def get_receipt(self, tx_hash: str) -> Optional[Dict[str, Any]]:
        return self.call("eth_getTransactionReceipt", [tx_hash])

    def wait_for_receipt(self, tx_hash: str, timeout: float = 45.0, poll_interval: float = 1.0) -> Dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rc = self.get_receipt(tx_hash)
            if rc is not None:
                return rc
            time.sleep(poll_interval)
        raise TimeoutError(f"Timed out waiting for receipt of {tx_hash}")

    def read_chain_config(self, cfg_addr: str = CHAIN_CONFIG_ADDRESS) -> Dict[str, str]:
        data = "0x" + selector_of("getConfigs()").hex()
        raw = self.eth_call({"to": to_checksum_address(cfg_addr), "data": data})
        pairs = decode(["(string,string)[]"], raw)[0]
        return {k: v for k, v in pairs}

    def read_locked_balance_at(
        self,
        payer: str,
        block_tag: str | int = "latest",
        registry_addr: str = SPONSOR_REGISTRY_ADDRESS,
    ) -> int:
        reg = to_checksum_address(registry_addr)
        payer_cs = to_checksum_address(payer)
        cd = "0x" + (selector_of("lockedBalanceOf(address)") + encode(["address"], [payer_cs])).hex()
        return decode(["uint256"], self.eth_call({"to": reg, "data": cd}, block_tag))[0]

    def read_max_gas_price(
        self,
        payer: str,
        block_tag: str | int = "latest",
        registry_addr: str = SPONSOR_REGISTRY_ADDRESS,
    ) -> int:
        reg = to_checksum_address(registry_addr)
        payer_cs = to_checksum_address(payer)
        cd = "0x" + (selector_of("maxGasPriceOf(address)") + encode(["address"], [payer_cs])).hex()
        raw = self.eth_call({"to": reg, "data": cd}, block_tag)
        return decode(["uint256"], raw)[0] if len(raw) == 32 else 0

    def read_registry_state(self, payer: str, registry_addr: str = SPONSOR_REGISTRY_ADDRESS) -> Dict[str, Any]:
        reg = to_checksum_address(registry_addr)
        payer_cs = to_checksum_address(payer)
        locked = self.read_locked_balance_at(payer_cs, "latest", reg)
        max_gp = self.read_max_gas_price(payer_cs, "latest", reg)
        w_raw = self.eth_call(
            {"to": reg, "data": "0x" + (selector_of("withdrawalOf(address)") + encode(["address"], [payer_cs])).hex()}
        )
        w_amt, w_unlock = decode(["uint256", "uint64"], w_raw)
        paused_raw = self.eth_call({"to": reg, "data": "0x" + selector_of("paused()").hex()})
        paused = decode(["bool"], paused_raw)[0]
        return {
            "registry": reg,
            "payer": payer_cs,
            "paused": paused,
            "locked_balance_wei": locked,
            "max_gas_price_wei": max_gp,
            "withdraw_pending_amount_wei": w_amt,
            "withdraw_unlock_time": w_unlock,
        }

    def read_warmup_allowance(self, account: str, warmup_addr: str = WARMUP_SPONSOR_ADDRESS) -> Dict[str, int]:
        raw = self.eth_call(
            {
                "to": to_checksum_address(warmup_addr),
                "data": "0x" + (selector_of("allowanceOf(address)") + encode(["address"], [to_checksum_address(account)])).hex(),
            }
        )
        rem, period = decode(["uint256", "uint256"], raw)
        return {"remaining_wei": rem, "period": period}

    def read_core_target(self, target: str, core_addr: str = CORE_SPONSOR_ADDRESS) -> str:
        raw = self.eth_call(
            {
                "to": to_checksum_address(core_addr),
                "data": "0x" + (selector_of("sponsoredTarget(address)") + encode(["address"], [to_checksum_address(target)])).hex(),
            }
        )
        return to_checksum_address(decode(["address"], raw)[0])

    def estimate_gas(self, tx_obj: Dict[str, Any], block_tag: str | int = "latest") -> int:
        tag = hex(block_tag) if isinstance(block_tag, int) else block_tag
        res = self.call("eth_estimateGas", [tx_obj, tag])
        return int(res, 16)

    def read_challenge_quota(
        self,
        account: str,
        block_tag: str | int = "latest",
        challenge_addr: str = CHALLENGE_SPONSOR_ADDRESS,
    ) -> Dict[str, Any]:
        acct = to_checksum_address(account)
        cs = to_checksum_address(challenge_addr)
        rem_raw = self.eth_call(
            {"to": cs, "data": "0x" + (selector_of("remainingBudgetWei(address)") + encode(["address"], [acct])).hex()},
            block_tag,
        )
        gr_raw = self.eth_call(
            {"to": cs, "data": "0x" + (selector_of("granted(address)") + encode(["address"], [acct])).hex()},
            block_tag,
        )
        rem = decode(["uint256"], rem_raw)[0] if len(rem_raw) == 32 else 0
        granted = decode(["bool"], gr_raw)[0] if len(gr_raw) == 32 else False
        return {"granted": granted, "remaining_wei": rem, "remaining_pros": rem / 1e18}

    def call_challenge_check_payment(
        self,
        payer: str,
        chain_id: int,
        sender: str,
        nonce: int,
        gas_limit: int,
        max_fee_per_gas: int,
        max_priority_fee_per_gas: int,
        to: Optional[str],
        value: int,
        data: bytes,
        payer_data: bytes,
        block_tag: str | int = "latest",
    ) -> Optional[Dict[str, Any]]:
        target = to_checksum_address(to) if to else "0x0000000000000000000000000000000000000000"
        calldata = selector_of(
            "checkPayment((uint256,address,uint64,uint64,uint256,uint256,(address,uint256,bytes)[],bytes))"
        ) + encode(
            ["(uint256,address,uint64,uint64,uint256,uint256,(address,uint256,bytes)[],bytes)"],
            [
                (
                    chain_id,
                    to_checksum_address(sender),
                    nonce,
                    gas_limit,
                    max_fee_per_gas,
                    max_priority_fee_per_gas,
                    [(target, value, data)],
                    payer_data,
                )
            ],
        )
        try:
            raw = self.eth_call(
                {"from": to_checksum_address(sender), "to": to_checksum_address(payer), "data": "0x" + calldata.hex()},
                block_tag=block_tag,
            )
            if len(raw) != 96:
                return None
            dec_idx, reserve_wei, remaining_wei = decode(["uint8", "uint256", "uint256"], raw)
            return {
                "decision_code": int(dec_idx),
                "decision": CHALLENGE_DECISIONS.get(int(dec_idx), f"Decision({dec_idx})"),
                "approved": int(dec_idx) == 0,
                "reserve_wei": int(reserve_wei),
                "remaining_wei": int(remaining_wei),
            }
        except Exception:
            return None

    def call_will_pay(
        self,
        payer: str,
        chain_id: int,
        sender: str,
        nonce: int,
        gas_limit: int,
        max_fee_per_gas: int,
        max_priority_fee_per_gas: int,
        to: Optional[str],
        value: int,
        data: bytes,
        payer_data: bytes,
        block_tag: str | int = "latest",
    ) -> Tuple[bool, str]:
        target = to_checksum_address(to) if to else "0x0000000000000000000000000000000000000000"
        calldata = selector_of(
            "willPay((uint256,address,uint64,uint64,uint256,uint256,(address,uint256,bytes)[],bytes))"
        ) + encode(
            ["(uint256,address,uint64,uint64,uint256,uint256,(address,uint256,bytes)[],bytes)"],
            [
                (
                    chain_id,
                    to_checksum_address(sender),
                    nonce,
                    gas_limit,
                    max_fee_per_gas,
                    max_priority_fee_per_gas,
                    [(target, value, data)],
                    payer_data,
                )
            ],
        )
        sender_cs = to_checksum_address(sender)
        override_bal = max(10**18, value + gas_limit * max(max_fee_per_gas, 1_000_000_000) * 2)
        call_obj: Dict[str, Any] = {
            "from": sender_cs,
            "to": to_checksum_address(payer),
            "data": "0x" + calldata.hex(),
        }
        if max_fee_per_gas > 0:
            call_obj["gasPrice"] = hex(max_fee_per_gas)
        try:
            res = self.eth_call(
                call_obj,
                block_tag=block_tag,
                state_override={sender_cs: {"balance": hex(override_bal)}},
            )
        except RpcError as exc:
            return False, f"willPay reverted: {exc.message} (data={exc.data})"
        if len(res) != 32:
            return False, f"Malformed willPay return length {len(res)} (expected 32)"
        if res == b"\x00" * 31 + b"\x01":
            return True, "willPay returned canonical true"
        if res == b"\x00" * 32:
            return False, "willPay returned false"
        return False, f"Non-canonical boolean return: 0x{res.hex()}"
