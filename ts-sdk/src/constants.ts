export const ATLANTIC_CHAIN_ID = 688689n;
export const ATLANTIC_RPC_URL = "https://atlantic.dplabs-internal.com";
export const ATLANTIC_EXPLORER = "https://atlantic.pharosscan.xyz";

export const TX_TYPE_SPONSORED = 0x53;
export const PAYER_AUTHORIZATION_MAGIC = 0x00;

export const CHAIN_CONFIG_ADDRESS = "0x3100000000000000000000000000000000000000" as const;
export const SPONSOR_REGISTRY_ADDRESS = "0x6971878D08a820dCd2ac83a879752788aDE4F6C5" as const;
export const WARMUP_SPONSOR_ADDRESS = "0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356" as const;
export const CORE_SPONSOR_ADDRESS = "0x78e4F60a08118F57b63f063bAC296cC38a4adA66" as const;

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
};
