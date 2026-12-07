"""EIP-712 GasGuardSponsor voucher signer and ABI encoder for payerData."""

from __future__ import annotations

from eth_abi import encode
from eth_keys import keys
from eth_utils import keccak, to_checksum_address

from .constants import SECP256K1_HALF_N, SECP256K1_N

EIP712_DOMAIN_TYPEHASH = keccak(
    text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
VOUCHER_TYPEHASH = keccak(
    text="GasVoucher(address sender,uint64 nonce,address target,bytes4 selector,uint256 value,uint64 maxGasLimit,uint64 deadline,uint64 voucherId)"
)


def compute_voucher_digest(
    chain_id: int,
    verifying_contract: str,
    sender: str,
    nonce: int,
    target: str,
    selector: bytes | str,
    value: int,
    max_gas_limit: int,
    deadline: int,
    voucher_id: int,
) -> bytes:
    sel_b = bytes.fromhex(selector[2:] if isinstance(selector, str) and selector.startswith("0x") else selector) if isinstance(selector, str) else selector
    if len(sel_b) != 4:
        raise ValueError("selector must be 4 bytes")
    domain_separator = keccak(
        encode(
            ["bytes32", "bytes32", "bytes32", "uint256", "address"],
            [
                EIP712_DOMAIN_TYPEHASH,
                keccak(text="GasGuardSponsor"),
                keccak(text="1"),
                chain_id,
                to_checksum_address(verifying_contract),
            ],
        )
    )
    struct_hash = keccak(
        encode(
            ["bytes32", "address", "uint64", "address", "bytes4", "uint256", "uint64", "uint64", "uint64"],
            [
                VOUCHER_TYPEHASH,
                to_checksum_address(sender),
                nonce,
                to_checksum_address(target),
                sel_b,
                value,
                max_gas_limit,
                deadline,
                voucher_id,
            ],
        )
    )
    return keccak(b"\x19\x01" + domain_separator + struct_hash)


def sign_voucher_payer_data(
    signer_private_key: str,
    chain_id: int,
    verifying_contract: str,
    sender: str,
    nonce: int,
    target: str,
    selector: bytes | str,
    value: int,
    max_gas_limit: int,
    deadline: int,
    voucher_id: int,
) -> bytes:
    digest = compute_voucher_digest(
        chain_id, verifying_contract, sender, nonce, target, selector, value, max_gas_limit, deadline, voucher_id
    )
    pk_hex = signer_private_key[2:] if signer_private_key.startswith("0x") else signer_private_key
    priv = keys.PrivateKey(bytes.fromhex(pk_hex))
    sig = priv.sign_msg_hash(digest)
    y_parity, r, s = sig.v, sig.r, sig.s
    if s > SECP256K1_HALF_N:
        s = SECP256K1_N - s
        y_parity ^= 1
    v = 27 + y_parity
    sig_bytes = r.to_bytes(32, "big") + s.to_bytes(32, "big") + bytes([v])
    return encode(["uint64", "uint64", "uint64", "bytes"], [deadline, max_gas_limit, voucher_id, sig_bytes])
