import assert from "node:assert/strict";
import test from "node:test";
import { type Address, type Hex } from "viem";
import { privateKeyToAddress } from "viem/accounts";
import {
  ATLANTIC_CHAIN_ID,
  CORE_SPONSOR_ADDRESS,
  WARMUP_SPONSOR_ADDRESS,
  decodeSigned0x53,
  encodeSigned0x53,
  monitorSponsor,
  payerDigest,
  reconcileTx,
  recoverEoaPayer0x53,
  runPreflight,
  senderDigest,
  signPayer0x53,
  signSender0x53,
  txHash0x53,
  type RegistryState,
  type RpcLike,
  type SponsoredTx,
} from "../src/index.js";

const GOLDEN_PAYER_DIGEST =
  "0xa869aff4d1e5e7842591555af8f4d4ae957f4f16ce67846dae43ce4917401143";
const GOLDEN_SENDER_DIGEST =
  "0xbcdd6a47eb61aebd0bf0c10495715e0b79117e7574f9c29232a13c1dd469e761";
const GOLDEN_SIGNED_TX =
  ("0x53f8aa82053980010a82c3508080826000c0941563915e194d8cfba1943570603f7606a3115508" +
    "b8418db884349cab407ff72e20e2210dce9c197fb20972669e5229c63b6797a9786813be0756a50d" +
    "40116344bea784813e3edc06c12297b69c28bb517609c3da324f0001a095792930f25103b264d021" +
    "4d94b1474761e60ac682fcf4fb872025f7fc0464d0a04ada0eb20f64b5be56c19f9c34fcf0260791" +
    "29a9393da5d5171ab398a1d441eb") as Hex;
const GOLDEN_TX_HASH =
  "0xc66e09ea428485b2dbf61a7c74b39acaf302aa8670b3dd7d4f212c06709607fe";

class FakeRpc implements RpcLike {
  constructor(
    private readonly opts: {
      lockedWei?: bigint;
      maxGasPriceWei?: bigint;
      baseFeeWei?: bigint;
      isExist?: boolean;
      nonce?: bigint;
      balWei?: bigint;
      willPayOk?: boolean;
      innerReverts?: boolean;
    } = {},
  ) {}

  async getBlock() {
    return {
      number: "0x208a300" as Hex,
      baseFeePerGas: `0x${(this.opts.baseFeeWei ?? 1_000_000_000n).toString(16)}` as Hex,
    };
  }

  async getBalance(_addr: Address, tag: string | number = "latest"): Promise<bigint> {
    if (tag === 99) return 5_000_000_000_000_000n;
    if (tag === 100) return 5_000_000_000_000_000n;
    if (tag === 101) return 5_000_000_000_000_000n;
    if (tag === 102) return 5_000_000_000_000_000n;
    if (tag === 103) return 5_000_000_000_000_000n;
    if (tag === 104) return 5_000_000_000_000_000n - 45_000_000_000_000n;
    if (tag === 105) return 5_000_000_000_000_000n;
    if (tag === 106) return 5_000_000_000_000_000n - 45_000_000_000_000n;
    return this.opts.balWei ?? 10n ** 16n;
  }

  async getNonce(): Promise<bigint> {
    return this.opts.nonce ?? 1n;
  }

  async getCode(address: Address): Promise<Hex> {
    if (
      address.toLowerCase() === WARMUP_SPONSOR_ADDRESS.toLowerCase() ||
      address.toLowerCase() === CORE_SPONSOR_ADDRESS.toLowerCase()
    ) {
      return "0x6080";
    }
    return "0x";
  }

  async getAccountProof() {
    const n = this.opts.nonce ?? 1n;
    const b = this.opts.balWei ?? 10n ** 16n;
    return { isExist: this.opts.isExist ?? (n > 0n || b > 0n) };
  }

  async ethCall(txObj: Record<string, unknown>): Promise<Hex> {
    if (this.opts.innerReverts && !String(txObj.data ?? "").startsWith("0x1e0cf379")) {
      throw new Error("execution reverted: ZeroValueNotAllowed()");
    }
    return "0x0000000000000000000000000000000000000000000000000000000000000000";
  }

  async readChainConfig(): Promise<Record<string, string>> {
    return { "sponsor.enabled": "true", "consensus.max_block_txs_size": "1000" };
  }

  async readLockedBalanceAt(_payer: Address, tag: string | number = "latest"): Promise<bigint> {
    if (tag === 99 || tag === 101 || tag === 103 || tag === 104 || tag === 105 || tag === 106) {
      return 1000n * 10n ** 18n;
    }
    if (tag === 100 || tag === 102) {
      return 1000n * 10n ** 18n - 45_000_000_000_000n;
    }
    return this.opts.lockedWei ?? 1000n * 10n ** 18n;
  }

  async readRegistryState(payer: Address, registry: Address = WARMUP_SPONSOR_ADDRESS): Promise<RegistryState> {
    return {
      registry,
      payer,
      paused: false,
      lockedBalanceWei: this.opts.lockedWei ?? 1000n * 10n ** 18n,
      maxGasPriceWei: this.opts.maxGasPriceWei ?? 20_000_000_000n,
      withdrawPendingAmountWei: 0n,
      withdrawUnlockTime: 0n,
    };
  }

  async callWillPay() {
    if (this.opts.willPayOk ?? true) {
      return { willing: true, reason: "willPay returned canonical true" };
    }
    return { willing: false, reason: "willPay returned false" };
  }

  async getTx(txHash: Hex) {
    if (txHash === "0x10") {
      return { type: "0x53", from: "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", payer: WARMUP_SPONSOR_ADDRESS };
    }
    if (txHash === "0x20") {
      return { type: "0x53", from: "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", payer: WARMUP_SPONSOR_ADDRESS };
    }
    if (txHash === "0x30") {
      return { type: "0x53", from: "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685", payer: CORE_SPONSOR_ADDRESS };
    }
    return { type: "0x2", from: "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685" };
  }

  async getReceipt(txHash: Hex) {
    const map: Record<string, [number, number]> = {
      "0x10": [100, 1],
      "0x20": [102, 0],
      "0x30": [104, 0],
      "0x40": [106, 1],
    };
    const [blk, st] = map[txHash];
    return {
      blockNumber: `0x${blk.toString(16)}`,
      status: `0x${st.toString(16)}`,
      gasUsed: `0x${(45_000).toString(16)}`,
      effectiveGasPrice: `0x${(1_000_000_000).toString(16)}`,
    };
  }
}

test("matches Pharos EIP-2718 0x53 golden vector byte-for-byte", async () => {
  const { tx, sender } = await decodeSigned0x53(GOLDEN_SIGNED_TX);
  assert.equal(sender.toLowerCase(), "0x19e7e376e7c213b7e7e7e46cc70a5dd086daff2a");
  assert.equal(tx.payer.toLowerCase(), "0x1563915e194d8cfba1943570603f7606a3115508");
  const pd = payerDigest({
    chainId: tx.chainId,
    sender,
    nonce: tx.nonce,
    maxPriorityFeePerGas: tx.maxPriorityFeePerGas,
    maxFeePerGas: tx.maxFeePerGas,
    gasLimit: tx.gasLimit,
  });
  const sd = senderDigest(tx);
  const reEncoded = encodeSigned0x53(tx);
  assert.equal(pd, GOLDEN_PAYER_DIGEST);
  assert.equal(sd, GOLDEN_SENDER_DIGEST);
  assert.equal(reEncoded, GOLDEN_SIGNED_TX);
  assert.equal(txHash0x53(reEncoded), GOLDEN_TX_HASH);
});

test("EOA sponsor dual-signature roundtrip & recovery", async () => {
  const senderKey = "0x1111111111111111111111111111111111111111111111111111111111111111" as Hex;
  const payerKey = "0x2222222222222222222222222222222222222222222222222222222222222222" as Hex;
  const senderAddr = privateKeyToAddress(senderKey);
  const payerAddr = privateKeyToAddress(payerKey);

  const pdata = await signPayer0x53(payerKey, {
    chainId: ATLANTIC_CHAIN_ID,
    sender: senderAddr,
    nonce: 2n,
    maxPriorityFeePerGas: 1_000_000_000n,
    maxFeePerGas: 1_000_000_000n,
    gasLimit: 120_000n,
  });
  const tx: SponsoredTx = {
    chainId: ATLANTIC_CHAIN_ID,
    nonce: 2n,
    maxPriorityFeePerGas: 1_000_000_000n,
    maxFeePerGas: 1_000_000_000n,
    gasLimit: 120_000n,
    to: "0x000000000000000000000000000000000000dEaD",
    value: 0n,
    data: "0xdeadbeef",
    payer: payerAddr,
    payerData: pdata,
  };
  await signSender0x53(tx, senderKey);
  const raw = encodeSigned0x53(tx);
  const decoded = await decodeSigned0x53(raw);
  assert.equal(decoded.sender, senderAddr);
  assert.equal(await recoverEoaPayer0x53(decoded.tx, decoded.sender), payerAddr);
});

test("preflight checks activation isExist, admission precedence, monitor, and 4 outcomes", async () => {
  const sender = "0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685" as Address;
  const tx: SponsoredTx = {
    chainId: ATLANTIC_CHAIN_ID,
    nonce: 0n,
    maxPriorityFeePerGas: 1_000_000_000n,
    maxFeePerGas: 1_000_000_000n,
    gasLimit: 150_000n,
    to: "0x000000000000000000000000000000000000dEaD",
    value: 0n,
    data: "0x01020304",
    payer: WARMUP_SPONSOR_ADDRESS,
    payerData: "0x",
  };

  const rep80004 = await runPreflight(new FakeRpc({ isExist: false, nonce: 0n, balWei: 0n }), tx, sender);
  assert.equal(rep80004.verdict, "BLOCK");
  assert.match(rep80004.summary, /80004/);

  const repNonce0Allow = await runPreflight(
    new FakeRpc({ isExist: true, nonce: 0n, balWei: 10n ** 15n }),
    tx,
    sender,
  );
  assert.equal(repNonce0Allow.verdict, "ALLOW");

  const rep164 = await runPreflight(
    new FakeRpc({ lockedWei: 385n * 10n ** 16n, maxGasPriceWei: 200_000_000n, isExist: true, nonce: 0n }),
    tx,
    sender,
  );
  assert.equal(rep164.verdict, "BLOCK");
  assert.match(rep164.summary, /BELOW_WATER_LEVEL \(164\)/);

  const rep165 = await runPreflight(
    new FakeRpc({ lockedWei: 4n * 10n ** 18n, maxGasPriceWei: 192_500_000n, isExist: true, nonce: 0n }),
    tx,
    sender,
  );
  assert.equal(rep165.verdict, "BLOCK");
  assert.match(rep165.summary, /TX_SPONSOR_GASPRICE_TOO_HIGH \(165\)/);

  const repEoa165 = await runPreflight(
    new FakeRpc({ lockedWei: 0n, maxGasPriceWei: 0n, isExist: true, nonce: 0n }),
    tx,
    sender,
  );
  assert.equal(repEoa165.verdict, "BLOCK");
  assert.match(repEoa165.summary, /TX_SPONSOR_GASPRICE_TOO_HIGH \(165\)/);

  const repRev = await runPreflight(new FakeRpc({ innerReverts: true, nonce: 0n }), tx, sender);
  assert.equal(repRev.verdict, "WARN_REVERT_QUOTA_RISK");

  const snapLow = await monitorSponsor(
    new FakeRpc({ lockedWei: 5n * 10n ** 15n, maxGasPriceWei: 1_000_000_000n }),
    WARMUP_SPONSOR_ADDRESS,
  );
  assert.equal(snapLow.status, "CRITICAL_BELOW_WATER_LEVEL");

  const rpc = new FakeRpc();
  assert.equal((await reconcileTx(rpc, "0x10")).outcome, "SPONSORED_SUCCESS");
  assert.equal((await reconcileTx(rpc, "0x20")).outcome, "SPONSORED_APP_REVERT");
  const r3 = await reconcileTx(rpc, "0x30");
  assert.equal(r3.outcome, "SPONSOR_REJECTED_ON_CHAIN");
  assert.equal(r3.feeBearer, "SENDER_EOA");
  assert.equal((await reconcileTx(rpc, "0x40")).outcome, "SELF_PAID_SUCCESS");
});

test("reconcileTx decodes ChallengeSponsor QuotaReserved log and archive quota delta", async () => {
  const { encodeAbiParameters } = await import("viem");
  const { CHALLENGE_SPONSOR_ADDRESS, QUOTA_RESERVED_TOPIC } = await import("../src/index.js");
  const logData = encodeAbiParameters(
    [{ type: "uint256" }, { type: "uint256" }],
    [150_000_000_000_000n, 19_850_000_000_000_000n],
  );
  const base = new FakeRpc();
  const csRpc: RpcLike = {
    getBlock: () => base.getBlock(),
    getBalance: async () => 19_979_000_000_000_000n,
    getNonce: () => base.getNonce(),
    getCode: (a) => base.getCode(a),
    getAccountProof: () => base.getAccountProof(),
    ethCall: (t) => base.ethCall(t),
    readChainConfig: () => base.readChainConfig(),
    readLockedBalanceAt: async () => 409n * 10n ** 18n,
    readRegistryState: (p, r) => base.readRegistryState(p, r),
    callWillPay: () => base.callWillPay(),
    readChallengeQuota: async (_acct, tag) =>
      tag === 199
        ? { granted: true, remainingWei: 20_000_000_000_000_000n }
        : { granted: true, remainingWei: 19_850_000_000_000_000n },
    getTx: async () => ({
      type: "0x53",
      from: "0x745Fb15AA3E33a6B240955B053c971667F3A3f24",
      payer: CHALLENGE_SPONSOR_ADDRESS,
    }),
    getReceipt: async () => ({
      blockNumber: "0xc8",
      status: "0x0",
      gasUsed: "0xbb80",
      effectiveGasPrice: "0x3b9aca00",
      logs: [{ address: CHALLENGE_SPONSOR_ADDRESS, topics: [QUOTA_RESERVED_TOPIC], data: logData }],
    }),
  };
  const attr = await reconcileTx(csRpc, "0xdeadbeef" as Hex);
  assert.equal(attr.outcome, "SPONSORED_APP_REVERT");
  assert.equal(attr.feeBearer, "SPONSOR_VAULT");
  assert.equal(attr.senderDeltaWei, 0n);
  assert.equal(attr.quotaReservedWei, 150_000_000_000_000n);
  assert.equal(attr.quotaDeltaWei, -150_000_000_000_000n);
});
