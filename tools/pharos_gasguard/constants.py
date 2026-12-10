"""Canonical Pharos Atlantic Testnet addresses, selectors, and protocol constants."""

ATLANTIC_CHAIN_ID = 688689
ATLANTIC_RPC_URL = "https://atlantic.dplabs-internal.com"
ATLANTIC_EXPLORER = "https://atlantic.pharosscan.xyz"

TX_TYPE_SPONSORED = 0x53
PAYER_AUTHORIZATION_MAGIC = 0x00

CHAIN_CONFIG_ADDRESS = "0x3100000000000000000000000000000000000000"
SPONSOR_REGISTRY_ADDRESS = "0x6971878D08a820dCd2ac83a879752788aDE4F6C5"
WARMUP_SPONSOR_ADDRESS = "0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356"
FAUCET_SPONSOR_ADDRESS = WARMUP_SPONSOR_ADDRESS
CORE_SPONSOR_ADDRESS = "0x78e4F60a08118F57b63f063bAC296cC38a4adA66"
TARGETED_SPONSOR_ADDRESS = CORE_SPONSOR_ADDRESS
CHALLENGE_SPONSOR_ADDRESS = "0xfa219F1493D5ee63cEbC266327E40F0A299D431B"
REFERENCE_APP_ADDRESS = "0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983"
NATIVE_SYMBOL = "PROS"

# ERC-165 / ISponsor / ChallengeSponsor selectors & event topics
IERC165_INTERFACE_ID = "0x01ffc9a7"
ERC165_INVALID_ID = "0xffffffff"
WILL_PAY_SELECTOR = "0x1e0cf379"
CHECK_PAYMENT_SELECTOR = "0xba6e0dc6"
QUOTA_RESERVED_TOPIC = "0x4efe7c07b1c032b2c32c584cfba83ea44201aebdfc312825258a9961cceba599"

CHALLENGE_DECISIONS = {
    0: "Approved",
    1: "Paused",
    2: "WrongChain",
    3: "SenderMismatch",
    4: "NotSingleCall",
    5: "WrongTarget",
    6: "NonZeroValue",
    7: "WrongSelector",
    8: "GasLimitTooHigh",
    9: "InsufficientBudget",
}

# Calibrated Atlantic Testnet water-level G (max gas limit per tx in protocol accounting).
# Verified against live WarmupSponsor & CoreSponsor (1,000 PHRS locked at maxGasPrice=20 gwei)
# and ChainConfig consensus.max_block_txs_size=1000 -> W = M * G * P (50 PHRS at 1 gwei).
DEFAULT_WATER_LEVEL_G = 20_000_000

SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
SECP256K1_HALF_N = SECP256K1_N // 2

REJECT_REASONS = {
    0: "Ok",
    1: "Paused",
    2: "Disabled",
    3: "WrongChainId",
    4: "InvalidCallCount",
    5: "EmptyCalldata",
    6: "TargetOrSelectorNotAllowed",
    7: "ValueExceedsPolicy",
    8: "GasLimitExceedsPolicy",
    9: "FeeCapExceeded",
    10: "PriorityFeeCapExceeded",
    11: "NoQuota",
    12: "CooldownActive",
    13: "InvalidVoucherFormat",
    14: "VoucherExpired",
    15: "VoucherGasExceeded",
    16: "VoucherAlreadyUsed",
    17: "InvalidVoucherSigner",
    18: "MicroPoolNotMember",
    19: "MicroPoolExhausted",
    20: "SenderMismatch",
}
