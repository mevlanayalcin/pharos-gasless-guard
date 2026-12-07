"""EIP-2718 Type 0x53 Sponsored Transaction encoder, signer, and decoder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

import rlp
from eth_keys import keys
from eth_utils import keccak, to_checksum_address

from .constants import PAYER_AUTHORIZATION_MAGIC, SECP256K1_HALF_N, SECP256K1_N, TX_TYPE_SPONSORED


def _int_to_rlp_bytes(n: int) -> bytes:
    if n < 0:
        raise ValueError(f"Negative integer not allowed in RLP: {n}")
    if n == 0:
        return b""
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


def _rlp_bytes_to_int(b: bytes) -> int:
    if len(b) > 0 and b[0] == 0:
        raise ValueError("Non-canonical integer RLP encoding with leading zero byte")
    return int.from_bytes(b, "big") if b else 0


def _addr_to_bytes(addr: Optional[str]) -> bytes:
    if addr is None or addr == "" or addr == "0x":
        return b""
    clean = addr[2:] if addr.startswith(("0x", "0X")) else addr
    raw = bytes.fromhex(clean)
    if len(raw) != 20:
        raise ValueError(f"Expected 20-byte address, got {len(raw)} bytes: {addr}")
    return raw


def _bytes_to_hex(b: bytes) -> str:
    return "0x" + b.hex()


def _normalize_hex_bytes(val: bytes | str) -> bytes:
    if isinstance(val, (bytes, bytearray)):
        return bytes(val)
    clean = val[2:] if val.startswith(("0x", "0X")) else val
    return bytes.fromhex(clean)


def _encode_access_list(access_list: Sequence[Tuple[str, Sequence[bytes | str]]]) -> list:
    out = []
    for addr, keys_list in access_list:
        addr_b = _addr_to_bytes(addr)
        if len(addr_b) != 20:
            raise ValueError(f"Access list entry address must be 20 bytes: {addr}")
        encoded_keys = []
        for k in keys_list:
            kb = _normalize_hex_bytes(k)
            if len(kb) != 32:
                raise ValueError(f"Access list storage key must be 32 bytes, got {len(kb)}")
            encoded_keys.append(kb)
        out.append([addr_b, encoded_keys])
    return out


def _low_s_canonical(y_parity: int, r: int, s: int) -> Tuple[int, int, int]:
    if not (0 <= y_parity <= 1):
        raise ValueError(f"Invalid y_parity {y_parity}")
    if not (1 <= r < SECP256K1_N) or not (1 <= s < SECP256K1_N):
        raise ValueError("Signature r/s out of secp256k1 curve range")
    if s > SECP256K1_HALF_N:
        s = SECP256K1_N - s
        y_parity ^= 1
    return y_parity, r, s


@dataclass
class SponsoredTx:
    chain_id: int
    nonce: int
    max_priority_fee_per_gas: int
    max_fee_per_gas: int
    gas_limit: int
    to: Optional[str]
    value: int
    data: bytes | str
    payer: str
    payer_data: bytes | str = b""
    access_list: List[Tuple[str, List[bytes | str]]] = field(default_factory=list)
    y_parity: Optional[int] = None
    r: Optional[int] = None
    s: Optional[int] = None

    def validate_unsigned(self) -> None:
        for name, val in [
            ("chain_id", self.chain_id),
            ("nonce", self.nonce),
            ("max_priority_fee_per_gas", self.max_priority_fee_per_gas),
            ("max_fee_per_gas", self.max_fee_per_gas),
            ("gas_limit", self.gas_limit),
        ]:
            if not (0 <= val < 2**64):
                raise ValueError(f"{name} must fit uint64: {val}")
        if not (0 <= self.value < 2**256):
            raise ValueError(f"value must fit uint256: {self.value}")
        if self.max_fee_per_gas < self.max_priority_fee_per_gas:
            raise ValueError("max_fee_per_gas must be >= max_priority_fee_per_gas")
        payer_b = _addr_to_bytes(self.payer)
        if len(payer_b) != 20 or payer_b == b"\x00" * 20:
            raise ValueError(f"payer must be a non-zero 20-byte address: {self.payer}")


def sender_preimage(tx: SponsoredTx) -> bytes:
    tx.validate_unsigned()
    fields = [
        _int_to_rlp_bytes(tx.chain_id),
        _int_to_rlp_bytes(tx.nonce),
        _int_to_rlp_bytes(tx.max_priority_fee_per_gas),
        _int_to_rlp_bytes(tx.max_fee_per_gas),
        _int_to_rlp_bytes(tx.gas_limit),
        _addr_to_bytes(tx.to),
        _int_to_rlp_bytes(tx.value),
        _normalize_hex_bytes(tx.data),
        _encode_access_list(tx.access_list),
        _addr_to_bytes(tx.payer),
        _normalize_hex_bytes(tx.payer_data),
    ]
    return bytes([TX_TYPE_SPONSORED]) + rlp.encode(fields)


def sender_digest(tx: SponsoredTx) -> bytes:
    return keccak(sender_preimage(tx))


def payer_preimage(
    chain_id: int,
    sender: str,
    nonce: int,
    max_priority_fee_per_gas: int,
    max_fee_per_gas: int,
    gas_limit: int,
) -> bytes:
    fields = [
        _int_to_rlp_bytes(chain_id),
        _addr_to_bytes(sender),
        _int_to_rlp_bytes(nonce),
        _int_to_rlp_bytes(max_priority_fee_per_gas),
        _int_to_rlp_bytes(max_fee_per_gas),
        _int_to_rlp_bytes(gas_limit),
    ]
    return bytes([TX_TYPE_SPONSORED, PAYER_AUTHORIZATION_MAGIC]) + rlp.encode(fields)


def payer_digest(
    chain_id: int,
    sender: str,
    nonce: int,
    max_priority_fee_per_gas: int,
    max_fee_per_gas: int,
    gas_limit: int,
) -> bytes:
    return keccak(
        payer_preimage(chain_id, sender, nonce, max_priority_fee_per_gas, max_fee_per_gas, gas_limit)
    )


def sign_eoa_payer(
    payer_private_key: str,
    chain_id: int,
    sender: str,
    nonce: int,
    max_priority_fee_per_gas: int,
    max_fee_per_gas: int,
    gas_limit: int,
) -> bytes:
    pk_bytes = _normalize_hex_bytes(payer_private_key)
    priv = keys.PrivateKey(pk_bytes)
    digest = payer_digest(chain_id, sender, nonce, max_priority_fee_per_gas, max_fee_per_gas, gas_limit)
    sig = priv.sign_msg_hash(digest)
    y_parity, r, s = _low_s_canonical(sig.v, sig.r, sig.s)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big") + bytes([y_parity])


def sign_sender(tx: SponsoredTx, sender_private_key: str) -> SponsoredTx:
    pk_bytes = _normalize_hex_bytes(sender_private_key)
    priv = keys.PrivateKey(pk_bytes)
    digest = sender_digest(tx)
    sig = priv.sign_msg_hash(digest)
    y_parity, r, s = _low_s_canonical(sig.v, sig.r, sig.s)
    tx.y_parity = y_parity
    tx.r = r
    tx.s = s
    return tx


def encode_signed(tx: SponsoredTx) -> bytes:
    tx.validate_unsigned()
    if tx.y_parity is None or tx.r is None or tx.s is None:
        raise ValueError("Transaction is not signed by sender")
    if tx.y_parity not in (0, 1):
        raise ValueError(f"y_parity must be 0 or 1, got {tx.y_parity}")
    if not (1 <= tx.r < SECP256K1_N) or not (1 <= tx.s <= SECP256K1_HALF_N):
        raise ValueError("Sender signature violates EIP-2 low-s constraint")
    fields = [
        _int_to_rlp_bytes(tx.chain_id),
        _int_to_rlp_bytes(tx.nonce),
        _int_to_rlp_bytes(tx.max_priority_fee_per_gas),
        _int_to_rlp_bytes(tx.max_fee_per_gas),
        _int_to_rlp_bytes(tx.gas_limit),
        _addr_to_bytes(tx.to),
        _int_to_rlp_bytes(tx.value),
        _normalize_hex_bytes(tx.data),
        _encode_access_list(tx.access_list),
        _addr_to_bytes(tx.payer),
        _normalize_hex_bytes(tx.payer_data),
        _int_to_rlp_bytes(tx.y_parity),
        _int_to_rlp_bytes(tx.r),
        _int_to_rlp_bytes(tx.s),
    ]
    return bytes([TX_TYPE_SPONSORED]) + rlp.encode(fields)


def tx_hash(raw_signed: bytes | str) -> str:
    raw_b = _normalize_hex_bytes(raw_signed)
    return "0x" + keccak(raw_b).hex()


def recover_sender(tx: SponsoredTx) -> str:
    if tx.y_parity is None or tx.r is None or tx.s is None:
        raise ValueError("Missing sender signature")
    sig = keys.Signature(vrs=(tx.y_parity, tx.r, tx.s))
    pub = sig.recover_public_key_from_msg_hash(sender_digest(tx))
    return to_checksum_address(pub.to_address())


def recover_eoa_payer(tx: SponsoredTx, sender: Optional[str] = None) -> str:
    pdata = _normalize_hex_bytes(tx.payer_data)
    if len(pdata) != 65:
        raise ValueError(f"EOA payer_data must be 65 bytes, got {len(pdata)}")
    r = int.from_bytes(pdata[:32], "big")
    s = int.from_bytes(pdata[32:64], "big")
    y_parity = pdata[64]
    if y_parity not in (0, 1) or not (1 <= r < SECP256K1_N) or not (1 <= s <= SECP256K1_HALF_N):
        raise ValueError("Invalid EOA payer ECDSA signature")
    resolved_sender = sender or recover_sender(tx)
    digest = payer_digest(
        tx.chain_id,
        resolved_sender,
        tx.nonce,
        tx.max_priority_fee_per_gas,
        tx.max_fee_per_gas,
        tx.gas_limit,
    )
    sig = keys.Signature(vrs=(y_parity, r, s))
    pub = sig.recover_public_key_from_msg_hash(digest)
    return to_checksum_address(pub.to_address())


def decode_signed(raw_signed: bytes | str) -> Tuple[SponsoredTx, str]:
    raw_b = _normalize_hex_bytes(raw_signed)
    if not raw_b or raw_b[0] != TX_TYPE_SPONSORED:
        raise ValueError(f"Expected 0x53 envelope prefix, got {raw_b[:1].hex()}")
    items = rlp.decode(raw_b[1:])
    if not isinstance(items, list) or len(items) != 14:
        raise ValueError(f"Expected exactly 14 RLP fields, got {len(items) if isinstance(items, list) else type(items)}")
    chain_id = _rlp_bytes_to_int(items[0])
    nonce = _rlp_bytes_to_int(items[1])
    max_prio = _rlp_bytes_to_int(items[2])
    max_fee = _rlp_bytes_to_int(items[3])
    gas_limit = _rlp_bytes_to_int(items[4])
    to_b = items[5]
    if len(to_b) not in (0, 20):
        raise ValueError(f"Invalid `to` length {len(to_b)}")
    to_addr = to_checksum_address("0x" + to_b.hex()) if len(to_b) == 20 else None
    value = _rlp_bytes_to_int(items[6])
    data = bytes(items[7])
    access_list = []
    for entry in items[8]:
        a = to_checksum_address("0x" + bytes(entry[0]).hex())
        ks = [bytes(k) for k in entry[1]]
        access_list.append((a, ks))
    payer_b = bytes(items[9])
    if len(payer_b) != 20 or payer_b == b"\x00" * 20:
        raise ValueError("Invalid payer address")
    payer_addr = to_checksum_address("0x" + payer_b.hex())
    payer_data = bytes(items[10])
    y_parity = _rlp_bytes_to_int(items[11])
    r = _rlp_bytes_to_int(items[12])
    s = _rlp_bytes_to_int(items[13])
    tx = SponsoredTx(
        chain_id=chain_id,
        nonce=nonce,
        max_priority_fee_per_gas=max_prio,
        max_fee_per_gas=max_fee,
        gas_limit=gas_limit,
        to=to_addr,
        value=value,
        data=data,
        payer=payer_addr,
        payer_data=payer_data,
        access_list=access_list,
        y_parity=y_parity,
        r=r,
        s=s,
    )
    sender = recover_sender(tx)
    return tx, sender
