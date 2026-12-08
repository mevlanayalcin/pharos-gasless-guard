import { type Address, getAddress, hexToBytes } from "viem";
import { DEFAULT_WATER_LEVEL_G, SPONSOR_REGISTRY_ADDRESS } from "./constants.js";
import type { RpcLike } from "./rpc.js";
import {
  type SponsoredTx,
  recoverEoaPayer0x53,
  recoverSender0x53,
  validateUnsigned0x53,
} from "./tx0x53.js";

export interface CheckResult {
  stage: string;
  status: "PASS" | "WARN" | "FAIL";
  detail: string;
}

export interface PreflightReport {
  verdict: "ALLOW" | "WARN_REVERT_QUOTA_RISK" | "BLOCK";
  sender: string;
  payer: Address;
  nonce: bigint;
  checks: CheckResult[];
  summary: string;
}

export function computeWaterLevel(maxBlockTxs: bigint, maxGasPerTx: bigint, maxGasPriceWei: bigint): bigint {
  return maxBlockTxs * maxGasPerTx * maxGasPriceWei;
}

export function intrinsicGasEstimate(data: Uint8Array, payerData: Uint8Array, accessListLen = 0): bigint {
  const cost = (b: Uint8Array) =>
    b.reduce((acc, byte) => acc + (byte === 0 ? 4n : 16n), 0n);
  return 21_000n + cost(data) + cost(payerData) + BigInt(accessListLen) * 2_400n;
}

export async function runPreflight(
  rpc: RpcLike,
  tx: SponsoredTx,
  senderAddress?: Address,
  assumedMaxGasPriceWei?: bigint,
  registryAddress: Address = SPONSOR_REGISTRY_ADDRESS,
): Promise<PreflightReport> {
  const checks: CheckResult[] = [];
  let blockReason: string | null = null;
  let warnRevert = false;
  let resolvedSender: Address | undefined = senderAddress ? getAddress(senderAddress) : undefined;

  try {
    if (tx.yParity !== undefined && tx.r !== undefined && tx.s !== undefined) {
      const rec = await recoverSender0x53(tx);
      if (resolvedSender && resolvedSender !== rec) {
        return {
          verdict: "BLOCK",
          sender: resolvedSender,
          payer: tx.payer,
          nonce: tx.nonce,
          checks: [{ stage: "envelope", status: "FAIL", detail: `Recovered ${rec} != ${resolvedSender}` }],
          summary: `BLOCKED: Recovered ${rec} != ${resolvedSender}`,
        };
      }
      resolvedSender = rec;
      checks.push({ stage: "envelope", status: "PASS", detail: `Valid 0x53 signature; sender=${rec}` });
    } else {
      validateUnsigned0x53(tx);
      if (!resolvedSender) throw new Error("Provide senderAddress for unsigned preflight");
      checks.push({ stage: "envelope", status: "PASS", detail: "Valid unsigned 0x53 fields" });
    }
  } catch (err) {
    return {
      verdict: "BLOCK",
      sender: resolvedSender ?? "",
      payer: tx.payer,
      nonce: tx.nonce,
      checks: [{ stage: "envelope", status: "FAIL", detail: String(err) }],
      summary: `BLOCKED: ${String(err)}`,
    };
  }

  const [onchainNonce, senderBal, senderCode, proof] = await Promise.all([
    rpc.getNonce(resolvedSender),
    rpc.getBalance(resolvedSender),
    rpc.getCode(resolvedSender),
    rpc.getAccountProof(resolvedSender).catch(() => ({} as { isExist?: boolean })),
  ]);
  const activated = proof.isExist !== undefined ? proof.isExist : onchainNonce > 0n || senderBal > 0n;
  if (!activated) {
    const msg = "INVALID_ACCOUNT_ADDRESS (80004): Sender does not exist in state; activate once before 0x53.";
    blockReason = blockReason ?? msg;
    checks.push({ stage: "activation", status: "FAIL", detail: msg });
  } else if (tx.nonce < onchainNonce) {
    const msg = `Nonce too low: tx.nonce=${tx.nonce} < onchain=${onchainNonce}`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "activation", status: "FAIL", detail: msg });
  } else if (senderBal < tx.value) {
    const msg = `Sender balance ${senderBal} wei < tx.value ${tx.value} wei`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "activation", status: "FAIL", detail: msg });
  } else if (senderCode !== "0x" && !senderCode.toLowerCase().startsWith("0xef0100")) {
    const msg = "Sender has non-delegation contract code";
    blockReason = blockReason ?? msg;
    checks.push({ stage: "activation", status: "FAIL", detail: msg });
  } else {
    checks.push({ stage: "activation", status: "PASS", detail: `Active (isExist=${activated}, nonce=${onchainNonce})` });
  }

  const latestBlk = await rpc.getBlock("latest");
  const baseFee = BigInt(latestBlk.baseFeePerGas || "0x3b9aca00");
  if (tx.maxFeePerGas < baseFee) {
    const msg = `FEE_BELOW_BASE_FEE: maxFee=${tx.maxFeePerGas} < baseFee=${baseFee}`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "fee_floor", status: "FAIL", detail: msg });
  } else {
    checks.push({ stage: "fee_floor", status: "PASS", detail: `maxFee=${tx.maxFeePerGas} >= baseFee=${baseFee}` });
  }

  const [cfg, regState, payerCode] = await Promise.all([
    rpc.readChainConfig(),
    rpc.readRegistryState(tx.payer, registryAddress),
    rpc.getCode(tx.payer),
  ]);
  const sponsorEnabled = (cfg["sponsor.enabled"] ?? "false").toLowerCase() === "true";
  const maxBlockTxs = BigInt(cfg["consensus.max_block_txs_size"] ?? "0");
  const capPrice = assumedMaxGasPriceWei ?? regState.maxGasPriceWei;
  const waterLevel = computeWaterLevel(maxBlockTxs, DEFAULT_WATER_LEVEL_G, capPrice);

  if (!sponsorEnabled) {
    const msg = "ChainConfig sponsor.enabled is false";
    blockReason = blockReason ?? msg;
    checks.push({ stage: "registry_water_level", status: "FAIL", detail: msg });
  } else if (regState.paused) {
    const msg = "SponsorRegistry is paused";
    blockReason = blockReason ?? msg;
    checks.push({ stage: "registry_water_level", status: "FAIL", detail: msg });
  } else if (regState.withdrawPendingAmountWei > 0n) {
    const msg = `Payer has pending withdrawal (${regState.withdrawPendingAmountWei} wei)`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "registry_water_level", status: "FAIL", detail: msg });
  } else if (regState.lockedBalanceWei < waterLevel) {
    const msg = `BELOW_WATER_LEVEL (164): locked=${regState.lockedBalanceWei} < W=${waterLevel}`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "registry_water_level", status: "FAIL", detail: msg });
  } else if (tx.maxFeePerGas > regState.maxGasPriceWei) {
    const msg = `TX_SPONSOR_GASPRICE_TOO_HIGH (165): maxFee=${tx.maxFeePerGas} > cap=${regState.maxGasPriceWei}`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "registry_water_level", status: "FAIL", detail: msg });
  } else {
    checks.push({ stage: "registry_water_level", status: "PASS", detail: `locked=${regState.lockedBalanceWei} >= W=${waterLevel}` });
  }

  if (payerCode === "0x") {
    try {
      const recPayer = await recoverEoaPayer0x53(tx, resolvedSender);
      if (recPayer !== getAddress(tx.payer)) {
        const msg = `EOA payer signature recovered ${recPayer} != ${tx.payer}`;
        blockReason = blockReason ?? msg;
        checks.push({ stage: "payer_auth", status: "FAIL", detail: msg });
      } else {
        checks.push({ stage: "payer_auth", status: "PASS", detail: `Valid EOA payer signature for ${tx.payer}` });
      }
    } catch (err) {
      const msg = `Invalid EOA payerData: ${String(err)}`;
      blockReason = blockReason ?? msg;
      checks.push({ stage: "payer_auth", status: "FAIL", detail: msg });
    }
  } else {
    const wp = await rpc.callWillPay({
      payer: tx.payer,
      chainId: tx.chainId,
      sender: resolvedSender,
      nonce: tx.nonce,
      gasLimit: tx.gasLimit,
      maxFeePerGas: tx.maxFeePerGas,
      maxPriorityFeePerGas: tx.maxPriorityFeePerGas,
      to: tx.to,
      value: tx.value,
      data: tx.data,
      payerData: tx.payerData,
    });
    if (!wp.willing) {
      blockReason = blockReason ?? wp.reason;
      checks.push({ stage: "payer_auth", status: "FAIL", detail: wp.reason });
    } else {
      checks.push({ stage: "payer_auth", status: "PASS", detail: wp.reason });
    }
  }

  if (tx.to) {
    try {
      await rpc.ethCall({
        from: resolvedSender,
        to: getAddress(tx.to),
        value: `0x${tx.value.toString(16)}`,
        data: tx.data,
      });
      checks.push({ stage: "inner_call", status: "PASS", detail: "Target eth_call succeeded" });
    } catch (err) {
      warnRevert = true;
      checks.push({ stage: "inner_call", status: "WARN", detail: `INNER_CALL_REVERT_RISK: ${String(err)}` });
    }
  }

  const intrinsic = intrinsicGasEstimate(hexToBytes(tx.data || "0x"), hexToBytes(tx.payerData || "0x"), tx.accessList?.length ?? 0);
  if (tx.gasLimit < intrinsic) {
    const msg = `gasLimit=${tx.gasLimit} < intrinsic=${intrinsic}`;
    blockReason = blockReason ?? msg;
    checks.push({ stage: "gas_sizing", status: "FAIL", detail: msg });
  } else {
    checks.push({ stage: "gas_sizing", status: "PASS", detail: `gasLimit=${tx.gasLimit} >= intrinsic=${intrinsic}` });
  }

  if (blockReason !== null) {
    return { verdict: "BLOCK", sender: resolvedSender, payer: tx.payer, nonce: tx.nonce, checks, summary: `BLOCKED: ${blockReason}` };
  }
  if (warnRevert) {
    return {
      verdict: "WARN_REVERT_QUOTA_RISK",
      sender: resolvedSender,
      payer: tx.payer,
      nonce: tx.nonce,
      checks,
      summary: "WARNING: willPay returned true, but inner target call reverts and would consume sponsor gas/quota.",
    };
  }
  return { verdict: "ALLOW", sender: resolvedSender, payer: tx.payer, nonce: tx.nonce, checks, summary: "ALLOW: All 7 preflight checks passed." };
}
