import { type Address, type Hex, getAddress } from "viem";
import { TX_TYPE_SPONSORED } from "./constants.js";
import type { RpcLike } from "./rpc.js";

export type FeeOutcome =
  | "SPONSORED_SUCCESS"
  | "SPONSORED_APP_REVERT"
  | "SPONSOR_REJECTED_ON_CHAIN"
  | "SELF_PAID_SUCCESS"
  | "SELF_PAID_REVERT"
  | "SPONSORED_OR_REJECTED_REVERT";

export type FeeBearer = "SPONSOR_VAULT" | "SENDER_EOA" | "UNKNOWN_REVERT";

export interface TxAttribution {
  txHash: Hex;
  txType: number;
  blockNumber: number;
  status: number;
  outcome: FeeOutcome;
  feeBearer: FeeBearer;
  sender: Address;
  payer: Address | null;
  feeChargedWei: bigint;
  senderDeltaWei: bigint | null;
  vaultDeltaWei: bigint | null;
}

export async function reconcileTx(rpc: RpcLike, txHash: Hex): Promise<TxAttribution> {
  const [tx, rc] = await Promise.all([rpc.getTx(txHash), rpc.getReceipt(txHash)]);
  if (!tx) throw new Error(`Transaction not found: ${txHash}`);
  if (!rc) throw new Error(`Receipt not found: ${txHash}`);

  const txType = Number(BigInt(tx.type || "0x0"));
  const blockNumber = Number(BigInt(rc.blockNumber));
  const status = Number(BigInt(rc.status));
  const sender = getAddress(tx.from);
  const payer = tx.payer ? getAddress(tx.payer) : null;
  const gasUsed = BigInt(rc.gasUsed);
  const effPrice = BigInt(rc.effectiveGasPrice || tx.gasPrice || "0x0");
  const feeChargedWei = gasUsed * effPrice;

  let senderDeltaWei: bigint | null = null;
  let vaultDeltaWei: bigint | null = null;
  if (blockNumber > 0) {
    try {
      const [bPrev, bCurr] = await Promise.all([
        rpc.getBalance(sender, blockNumber - 1),
        rpc.getBalance(sender, blockNumber),
      ]);
      senderDeltaWei = bCurr - bPrev;
    } catch {
      senderDeltaWei = null;
    }
    if (payer) {
      try {
        const [vPrev, vCurr] = await Promise.all([
          rpc.readLockedBalanceAt(payer, blockNumber - 1),
          rpc.readLockedBalanceAt(payer, blockNumber),
        ]);
        vaultDeltaWei = vCurr - vPrev;
      } catch {
        vaultDeltaWei = null;
      }
    }
  }

  let feeBearer: FeeBearer;
  let outcome: FeeOutcome;
  if (txType !== TX_TYPE_SPONSORED) {
    feeBearer = "SENDER_EOA";
    outcome = status === 1 ? "SELF_PAID_SUCCESS" : "SELF_PAID_REVERT";
  } else if (status === 1) {
    feeBearer = "SPONSOR_VAULT";
    outcome = "SPONSORED_SUCCESS";
  } else if (senderDeltaWei !== null && senderDeltaWei <= -feeChargedWei && feeChargedWei > 0n) {
    feeBearer = "SENDER_EOA";
    outcome = "SPONSOR_REJECTED_ON_CHAIN";
  } else if ((vaultDeltaWei !== null && vaultDeltaWei <= -feeChargedWei && feeChargedWei > 0n) || senderDeltaWei === 0n) {
    feeBearer = "SPONSOR_VAULT";
    outcome = "SPONSORED_APP_REVERT";
  } else {
    feeBearer = "UNKNOWN_REVERT";
    outcome = "SPONSORED_OR_REJECTED_REVERT";
  }

  return {
    txHash,
    txType,
    blockNumber,
    status,
    outcome,
    feeBearer,
    sender,
    payer,
    feeChargedWei,
    senderDeltaWei,
    vaultDeltaWei,
  };
}
