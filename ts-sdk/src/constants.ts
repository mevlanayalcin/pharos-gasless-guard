export const ATLANTIC_CHAIN_ID = 688689n;
export const ATLANTIC_RPC_URL = "https://atlantic.dplabs-internal.com";
export const ATLANTIC_EXPLORER = "https://atlantic.pharosscan.xyz";

export const TX_TYPE_SPONSORED = 0x53;
export const PAYER_AUTHORIZATION_MAGIC = 0x00;

export const CHAIN_CONFIG_ADDRESS = "0x3100000000000000000000000000000000000000" as const;
export const SPONSOR_REGISTRY_ADDRESS = "0x6971878D08a820dCd2ac83a879752788aDE4F6C5" as const;
export const WARMUP_SPONSOR_ADDRESS = "0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356" as const;
export const FAUCET_SPONSOR_ADDRESS = WARMUP_SPONSOR_ADDRESS;
export const CORE_SPONSOR_ADDRESS = "0x78e4F60a08118F57b63f063bAC296cC38a4adA66" as const;
export const TARGETED_SPONSOR_ADDRESS = CORE_SPONSOR_ADDRESS;
export const CHALLENGE_SPONSOR_ADDRESS = "0xfa219F1493D5ee63cEbC266327E40F0A299D431B" as const;
export const REFERENCE_APP_ADDRESS = "0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983" as const;
export const NATIVE_SYMBOL = "PROS";
export const QUOTA_RESERVED_TOPIC =
  "0x4efe7c07b1c032b2c32c584cfba83ea44201aebdfc312825258a9961cceba599" as const;

export const CHALLENGE_DECISIONS: Record<number, string> = {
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
};

export const DEFAULT_WATER_LEVEL_G = 20_000_000n;

export const SECP256K1_N =
  0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
export const SECP256K1_HALF_N = SECP256K1_N >> 1n;

export const REJECT_REASONS: Record<number, string> = {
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
};
