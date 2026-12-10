import {
  type Address,
  type Hex,
  decodeAbiParameters,
  encodeFunctionData,
  getAddress,
  parseAbi,
} from "viem";
import {
  ATLANTIC_RPC_URL,
  CHAIN_CONFIG_ADDRESS,
  CHALLENGE_SPONSOR_ADDRESS,
  SPONSOR_REGISTRY_ADDRESS,
} from "./constants.js";

const CHAIN_CONFIG_ABI = parseAbi(["function getConfigs() view returns ((string,string)[])"]);
const REGISTRY_ABI = parseAbi([
  "function lockedBalanceOf(address payer) view returns (uint256)",
  "function maxGasPriceOf(address payer) view returns (uint256)",
  "function withdrawalOf(address payer) view returns (uint256 amount, uint64 unlockTime)",
  "function paused() view returns (bool)",
]);
const CHALLENGE_ABI = parseAbi([
  "function remainingBudgetWei(address account) view returns (uint256)",
  "function granted(address account) view returns (bool)",
]);
const SPONSOR_ABI = parseAbi([
  "function willPay((uint256 chainId,address sender,uint64 nonce,uint64 gasLimit,uint256 maxFeePerGas,uint256 maxPriorityFeePerGas,(address to,uint256 value,bytes data)[] calls,bytes payerData) ctx) returns (bool)",
]);

export class RpcError extends Error {
  constructor(
    public readonly code: number,
    message: string,
    public readonly data?: unknown,
  ) {
    super(`RPC error ${code}: ${message}`);
  }
}

export interface RegistryState {
  registry: Address;
  payer: Address;
  paused: boolean;
  lockedBalanceWei: bigint;
  maxGasPriceWei: bigint;
  withdrawPendingAmountWei: bigint;
  withdrawUnlockTime: bigint;
}

export interface RpcLike {
  getBlock(tag?: string | number): Promise<{ number: Hex; baseFeePerGas?: Hex }>;
  getBalance(address: Address, tag?: string | number): Promise<bigint>;
  getNonce(address: Address, tag?: string | number): Promise<bigint>;
  getCode(address: Address, tag?: string | number): Promise<Hex>;
  getAccountProof(address: Address, tag?: string | number): Promise<{ isExist?: boolean }>;
  ethCall(txObj: Record<string, unknown>, tag?: string | number, stateOverride?: Record<string, unknown>): Promise<Hex>;
  readChainConfig(): Promise<Record<string, string>>;
  readRegistryState(payer: Address, registry?: Address): Promise<RegistryState>;
  readLockedBalanceAt(payer: Address, tag?: string | number, registry?: Address): Promise<bigint>;
  callWillPay(params: {
    payer: Address;
    chainId: bigint;
    sender: Address;
    nonce: bigint;
    gasLimit: bigint;
    maxFeePerGas: bigint;
    maxPriorityFeePerGas: bigint;
    to: Address | null;
    value: bigint;
    data: Hex;
    payerData: Hex;
  }): Promise<{ willing: boolean; reason: string }>;
  getTx(txHash: Hex): Promise<Record<string, any> | null>;
  getReceipt(txHash: Hex): Promise<Record<string, any> | null>;
  readChallengeQuota?(
    account: Address,
    tag?: string | number,
    challengeSponsor?: Address,
  ): Promise<{ granted: boolean; remainingWei: bigint }>;
}

function fmtTag(tag: string | number = "latest"): string {
  return typeof tag === "number" ? `0x${tag.toString(16)}` : tag;
}

export class PharosRpc implements RpcLike {
  private id = 1;
  constructor(public readonly rpcUrl: string = ATLANTIC_RPC_URL) {}

  async call(method: string, params: unknown[]): Promise<any> {
    let backoffMs = 500;
    for (let attempt = 0; attempt < 5; attempt++) {
      const resp = await fetch(this.rpcUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: this.id++, method, params }),
      });
      if (resp.status === 429 || resp.status >= 500) {
        if (attempt === 4) throw new Error(`HTTP ${resp.status} calling ${method}`);
        await new Promise((r) => setTimeout(r, backoffMs));
        backoffMs *= 2;
        continue;
      }
      const payload: any = await resp.json();
      if (payload.error) {
        throw new RpcError(payload.error.code ?? -1, payload.error.message ?? "unknown", payload.error.data);
      }
      return payload.result;
    }
    throw new Error(`Exhausted retries calling ${method}`);
  }

  async getBlock(tag: string | number = "latest"): Promise<{ number: Hex; baseFeePerGas?: Hex }> {
    return this.call("eth_getBlockByNumber", [fmtTag(tag), false]);
  }

  async getBalance(address: Address, tag: string | number = "latest"): Promise<bigint> {
    const res = await this.call("eth_getBalance", [getAddress(address), fmtTag(tag)]);
    return BigInt(res || "0x0");
  }

  async getNonce(address: Address, tag: string | number = "latest"): Promise<bigint> {
    const res = await this.call("eth_getTransactionCount", [getAddress(address), fmtTag(tag)]);
    return BigInt(res || "0x0");
  }

  async getCode(address: Address, tag: string | number = "latest"): Promise<Hex> {
    return (await this.call("eth_getCode", [getAddress(address), fmtTag(tag)])) || "0x";
  }

  async getAccountProof(address: Address, tag: string | number = "latest"): Promise<{ isExist?: boolean }> {
    return (await this.call("eth_getProof", [getAddress(address), [], fmtTag(tag)])) || {};
  }

  async ethCall(
    txObj: Record<string, unknown>,
    tag: string | number = "latest",
    stateOverride?: Record<string, unknown>,
  ): Promise<Hex> {
    if (stateOverride) {
      try {
        return (await this.call("eth_call", [txObj, fmtTag(tag), stateOverride])) || "0x";
      } catch (err) {
        const msg = err instanceof Error ? err.message.toLowerCase() : "";
        if (!msg.includes("invalid") && !msg.includes("param")) throw err;
      }
    }
    return (await this.call("eth_call", [txObj, fmtTag(tag)])) || "0x";
  }

  async readChainConfig(cfgAddr: Address = CHAIN_CONFIG_ADDRESS): Promise<Record<string, string>> {
    const data = encodeFunctionData({ abi: CHAIN_CONFIG_ABI, functionName: "getConfigs" });
    const raw = await this.ethCall({ to: getAddress(cfgAddr), data });
    const [pairs] = decodeAbiParameters([{ type: "tuple[]", components: [{ type: "string" }, { type: "string" }] }], raw);
    const out: Record<string, string> = {};
    for (const row of pairs as readonly [string, string][]) out[row[0]] = row[1];
    return out;
  }

  async readLockedBalanceAt(
    payer: Address,
    tag: string | number = "latest",
    registry: Address = SPONSOR_REGISTRY_ADDRESS,
  ): Promise<bigint> {
    const data = encodeFunctionData({ abi: REGISTRY_ABI, functionName: "lockedBalanceOf", args: [getAddress(payer)] });
    const raw = await this.ethCall({ to: getAddress(registry), data }, tag);
    return BigInt(raw || "0x0");
  }

  async readRegistryState(payer: Address, registry: Address = SPONSOR_REGISTRY_ADDRESS): Promise<RegistryState> {
    const reg = getAddress(registry);
    const p = getAddress(payer);
    const [lockedBalanceWei, maxRaw, wRaw, pRaw] = await Promise.all([
      this.readLockedBalanceAt(p, "latest", reg),
      this.ethCall({ to: reg, data: encodeFunctionData({ abi: REGISTRY_ABI, functionName: "maxGasPriceOf", args: [p] }) }),
      this.ethCall({ to: reg, data: encodeFunctionData({ abi: REGISTRY_ABI, functionName: "withdrawalOf", args: [p] }) }),
      this.ethCall({ to: reg, data: encodeFunctionData({ abi: REGISTRY_ABI, functionName: "paused" }) }),
    ]);
    const [withdrawPendingAmountWei, withdrawUnlockTime] = decodeAbiParameters(
      [{ type: "uint256" }, { type: "uint64" }],
      wRaw,
    );
    const [paused] = decodeAbiParameters([{ type: "bool" }], pRaw);
    return {
      registry: reg,
      payer: p,
      paused,
      lockedBalanceWei,
      maxGasPriceWei: rawToBigint(maxRaw),
      withdrawPendingAmountWei,
      withdrawUnlockTime: BigInt(withdrawUnlockTime),
    };
  }

  async callWillPay(params: {
    payer: Address;
    chainId: bigint;
    sender: Address;
    nonce: bigint;
    gasLimit: bigint;
    maxFeePerGas: bigint;
    maxPriorityFeePerGas: bigint;
    to: Address | null;
    value: bigint;
    data: Hex;
    payerData: Hex;
  }): Promise<{ willing: boolean; reason: string }> {
    const senderCs = getAddress(params.sender);
    const targetCs = params.to ? getAddress(params.to) : "0x0000000000000000000000000000000000000000";
    const calldata = encodeFunctionData({
      abi: SPONSOR_ABI,
      functionName: "willPay",
      args: [
        {
          chainId: params.chainId,
          sender: senderCs,
          nonce: params.nonce,
          gasLimit: params.gasLimit,
          maxFeePerGas: params.maxFeePerGas,
          maxPriorityFeePerGas: params.maxPriorityFeePerGas,
          calls: [{ to: targetCs, value: params.value, data: params.data }],
          payerData: params.payerData,
        },
      ],
    });
    const overrideBal = 10n ** 18n > params.value + params.gasLimit * params.maxFeePerGas * 2n
      ? 10n ** 18n
      : params.value + params.gasLimit * params.maxFeePerGas * 2n;
    const callObj: Record<string, unknown> = {
      from: senderCs,
      to: getAddress(params.payer),
      data: calldata,
    };
    if (params.maxFeePerGas > 0n) callObj.gasPrice = `0x${params.maxFeePerGas.toString(16)}`;
    try {
      const raw = await this.ethCall(callObj, "latest", { [senderCs]: { balance: `0x${overrideBal.toString(16)}` } });
      if (raw.length === 66 && raw.endsWith("1") && BigInt(raw) === 1n) {
        return { willing: true, reason: "willPay returned canonical true" };
      }
      if (raw.length === 66 && BigInt(raw) === 0n) {
        return { willing: false, reason: "willPay returned false" };
      }
      return { willing: false, reason: `Non-canonical willPay return: ${raw}` };
    } catch (err) {
      return { willing: false, reason: `willPay reverted: ${err instanceof Error ? err.message : String(err)}` };
    }
  }

  async getTx(txHash: Hex): Promise<Record<string, any> | null> {
    return this.call("eth_getTransactionByHash", [txHash]);
  }

  async getReceipt(txHash: Hex): Promise<Record<string, any> | null> {
    return this.call("eth_getTransactionReceipt", [txHash]);
  }

  async readChallengeQuota(
    account: Address,
    tag: string | number = "latest",
    challengeSponsor: Address = CHALLENGE_SPONSOR_ADDRESS,
  ): Promise<{ granted: boolean; remainingWei: bigint }> {
    const cs = getAddress(challengeSponsor);
    const acct = getAddress(account);
    const [remRaw, grRaw] = await Promise.all([
      this.ethCall({ to: cs, data: encodeFunctionData({ abi: CHALLENGE_ABI, functionName: "remainingBudgetWei", args: [acct] }) }, tag),
      this.ethCall({ to: cs, data: encodeFunctionData({ abi: CHALLENGE_ABI, functionName: "granted", args: [acct] }) }, tag),
    ]);
    const [granted] = decodeAbiParameters([{ type: "bool" }], grRaw);
    return { granted, remainingWei: rawToBigint(remRaw) };
  }
}

function rawToBigint(raw: Hex): bigint {
  return !raw || raw === "0x" ? 0n : BigInt(raw);
}
