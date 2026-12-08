import { type Address } from "viem";
import { DEFAULT_WATER_LEVEL_G, SPONSOR_REGISTRY_ADDRESS } from "./constants.js";
import { computeWaterLevel } from "./preflight.js";
import type { RpcLike } from "./rpc.js";

export interface PoolSnapshot {
  blockNumber: bigint;
  baseFeeWei: bigint;
  sponsor: Address;
  lockedBalanceWei: bigint;
  maxGasPriceWei: bigint;
  waterLevelWei: bigint;
  headroomWei: bigint;
  status: "HEALTHY" | "WARNING_LOW_HEADROOM" | "CRITICAL_BELOW_WATER_LEVEL" | "PAUSED" | "PENDING_WITHDRAWAL";
}

export async function monitorSponsor(
  rpc: RpcLike,
  sponsorAddress: Address,
  assumedMaxGasPriceWei?: bigint,
  registryAddress: Address = SPONSOR_REGISTRY_ADDRESS,
): Promise<PoolSnapshot> {
  const [blk, cfg, reg] = await Promise.all([
    rpc.getBlock("latest"),
    rpc.readChainConfig(),
    rpc.readRegistryState(sponsorAddress, registryAddress),
  ]);
  const maxBlockTxs = BigInt(cfg["consensus.max_block_txs_size"] ?? "1000");
  const cap = assumedMaxGasPriceWei ?? (reg.maxGasPriceWei > 0n ? reg.maxGasPriceWei : 20_000_000_000n);
  const water = computeWaterLevel(maxBlockTxs, DEFAULT_WATER_LEVEL_G, cap);
  const headroom = reg.lockedBalanceWei - water;
  const status = reg.paused
    ? "PAUSED"
    : reg.withdrawPendingAmountWei > 0n
      ? "PENDING_WITHDRAWAL"
      : reg.lockedBalanceWei < water
        ? "CRITICAL_BELOW_WATER_LEVEL"
        : headroom < water / 10n
          ? "WARNING_LOW_HEADROOM"
          : "HEALTHY";

  return {
    blockNumber: BigInt(blk.number),
    baseFeeWei: BigInt(blk.baseFeePerGas || "0x3b9aca00"),
    sponsor: reg.payer,
    lockedBalanceWei: reg.lockedBalanceWei,
    maxGasPriceWei: cap,
    waterLevelWei: water,
    headroomWei: headroom,
    status,
  };
}
