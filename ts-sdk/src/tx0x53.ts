import {
  type Address,
  type Hex,
  bytesToHex,
  fromRlp,
  getAddress,
  hexToBytes,
  keccak256,
  recoverAddress,
  toRlp,
} from "viem";
import { sign } from "viem/accounts";
import {
  PAYER_AUTHORIZATION_MAGIC,
  SECP256K1_HALF_N,
  SECP256K1_N,
  TX_TYPE_SPONSORED,
} from "./constants.js";

export interface AccessListEntry {
  address: Address;
  storageKeys: Hex[];
}

export interface SponsoredTx {
  chainId: bigint;
  nonce: bigint;
  maxPriorityFeePerGas: bigint;
  maxFeePerGas: bigint;
  gasLimit: bigint;
  to: Address | null;
  value: bigint;
  data: Hex;
  payer: Address;
  payerData: Hex;
  accessList?: AccessListEntry[];
  yParity?: number;
  r?: bigint;
  s?: bigint;
}

function bigintToMinimalHex(n: bigint): Hex {
  if (n < 0n) throw new Error(`Negative integer not allowed in RLP: ${n}`);
  if (n === 0n) return "0x";
  let h = n.toString(16);
  if (h.length % 2 === 1) h = `0${h}`;
  return `0x${h}`;
}

function rlpHexToBigint(h: Hex): bigint {
  const bytes = hexToBytes(h);
  if (bytes.length > 0 && bytes[0] === 0) {
    throw new Error("Non-canonical integer RLP encoding with leading zero byte");
  }
  return bytes.length === 0 ? 0n : BigInt(h);
}

function normalizeLowS(yParity: number, r: bigint, s: bigint): { yParity: number; r: bigint; s: bigint } {
  if (yParity !== 0 && yParity !== 1) throw new Error(`Invalid yParity ${yParity}`);
  if (r < 1n || r >= SECP256K1_N || s < 1n || s >= SECP256K1_N) {
    throw new Error("Signature r/s out of secp256k1 curve range");
  }
  if (s > SECP256K1_HALF_N) {
    return { yParity: yParity ^ 1, r, s: SECP256K1_N - s };
  }
  return { yParity, r, s };
}

function encodeAccessList(entries: AccessListEntry[] = []): any[] {
  return entries.map((e) => [getAddress(e.address), e.storageKeys]);
}

function concatTypePrefix(prefix: number[], rlpHex: Hex): Hex {
  const pre = bytesToHex(Uint8Array.from(prefix));
  return `${pre}${rlpHex.slice(2)}` as Hex;
}

export function validateUnsigned0x53(tx: SponsoredTx): void {
  const uint64Fields: [string, bigint][] = [
    ["chainId", tx.chainId],
    ["nonce", tx.nonce],
    ["maxPriorityFeePerGas", tx.maxPriorityFeePerGas],
    ["maxFeePerGas", tx.maxFeePerGas],
    ["gasLimit", tx.gasLimit],
  ];
  for (const [name, v] of uint64Fields) {
    if (v < 0n || v >= 1n << 64n) throw new Error(`${name} must fit uint64: ${v}`);
  }
  if (tx.value < 0n || tx.value >= 1n << 256n) throw new Error(`value must fit uint256: ${tx.value}`);
  if (tx.maxFeePerGas < tx.maxPriorityFeePerGas) {
    throw new Error("maxFeePerGas must be >= maxPriorityFeePerGas");
  }
  const payerHex = getAddress(tx.payer);
  if (payerHex === "0x0000000000000000000000000000000000000000") {
    throw new Error("payer must be non-zero");
  }
}

export function payerPreimage(params: {
  chainId: bigint;
  sender: Address;
  nonce: bigint;
  maxPriorityFeePerGas: bigint;
  maxFeePerGas: bigint;
  gasLimit: bigint;
}): Hex {
  const encoded = toRlp([
    bigintToMinimalHex(params.chainId),
    getAddress(params.sender),
    bigintToMinimalHex(params.nonce),
    bigintToMinimalHex(params.maxPriorityFeePerGas),
    bigintToMinimalHex(params.maxFeePerGas),
    bigintToMinimalHex(params.gasLimit),
  ]);
  return concatTypePrefix([TX_TYPE_SPONSORED, PAYER_AUTHORIZATION_MAGIC], encoded);
}

export function payerDigest(params: {
  chainId: bigint;
  sender: Address;
  nonce: bigint;
  maxPriorityFeePerGas: bigint;
  maxFeePerGas: bigint;
  gasLimit: bigint;
}): Hex {
  return keccak256(payerPreimage(params));
}

export function senderPreimage(tx: SponsoredTx): Hex {
  validateUnsigned0x53(tx);
  const encoded = toRlp([
    bigintToMinimalHex(tx.chainId),
    bigintToMinimalHex(tx.nonce),
    bigintToMinimalHex(tx.maxPriorityFeePerGas),
    bigintToMinimalHex(tx.maxFeePerGas),
    bigintToMinimalHex(tx.gasLimit),
    tx.to ? getAddress(tx.to) : "0x",
    bigintToMinimalHex(tx.value),
    tx.data || "0x",
    encodeAccessList(tx.accessList),
    getAddress(tx.payer),
    tx.payerData || "0x",
  ]);
  return concatTypePrefix([TX_TYPE_SPONSORED], encoded);
}

export function senderDigest(tx: SponsoredTx): Hex {
  return keccak256(senderPreimage(tx));
}

export async function signPayer0x53(
  payerPrivateKey: Hex,
  params: Parameters<typeof payerDigest>[0],
): Promise<Hex> {
  const hash = payerDigest(params);
  const rawSig = await sign({ hash, privateKey: payerPrivateKey });
  const { yParity, r, s } = normalizeLowS(rawSig.yParity ?? 0, BigInt(rawSig.r), BigInt(rawSig.s));
  const out = new Uint8Array(65);
  out.set(hexToBytes(`0x${r.toString(16).padStart(64, "0")}`), 0);
  out.set(hexToBytes(`0x${s.toString(16).padStart(64, "0")}`), 32);
  out[64] = yParity;
  return bytesToHex(out);
}

export async function signSender0x53(tx: SponsoredTx, senderPrivateKey: Hex): Promise<SponsoredTx> {
  const hash = senderDigest(tx);
  const rawSig = await sign({ hash, privateKey: senderPrivateKey });
  const { yParity, r, s } = normalizeLowS(rawSig.yParity ?? 0, BigInt(rawSig.r), BigInt(rawSig.s));
  tx.yParity = yParity;
  tx.r = r;
  tx.s = s;
  return tx;
}

export function encodeSigned0x53(tx: SponsoredTx): Hex {
  validateUnsigned0x53(tx);
  if (tx.yParity === undefined || tx.r === undefined || tx.s === undefined) {
    throw new Error("Transaction is not signed by sender");
  }
  if (tx.yParity !== 0 && tx.yParity !== 1) throw new Error(`Invalid yParity ${tx.yParity}`);
  if (tx.r < 1n || tx.r >= SECP256K1_N || tx.s < 1n || tx.s > SECP256K1_HALF_N) {
    throw new Error("Sender signature violates EIP-2 low-s constraint");
  }
  const encoded = toRlp([
    bigintToMinimalHex(tx.chainId),
    bigintToMinimalHex(tx.nonce),
    bigintToMinimalHex(tx.maxPriorityFeePerGas),
    bigintToMinimalHex(tx.maxFeePerGas),
    bigintToMinimalHex(tx.gasLimit),
    tx.to ? getAddress(tx.to) : "0x",
    bigintToMinimalHex(tx.value),
    tx.data || "0x",
    encodeAccessList(tx.accessList),
    getAddress(tx.payer),
    tx.payerData || "0x",
    bigintToMinimalHex(BigInt(tx.yParity)),
    bigintToMinimalHex(tx.r),
    bigintToMinimalHex(tx.s),
  ]);
  return concatTypePrefix([TX_TYPE_SPONSORED], encoded);
}

export function txHash0x53(rawSigned: Hex): Hex {
  return keccak256(rawSigned);
}

export async function recoverSender0x53(tx: SponsoredTx): Promise<Address> {
  if (tx.yParity === undefined || tx.r === undefined || tx.s === undefined) {
    throw new Error("Missing sender signature");
  }
  const hash = senderDigest(tx);
  return getAddress(
    await recoverAddress({
      hash,
      signature: {
        r: `0x${tx.r.toString(16).padStart(64, "0")}`,
        s: `0x${tx.s.toString(16).padStart(64, "0")}`,
        yParity: tx.yParity,
      },
    }),
  );
}

export async function recoverEoaPayer0x53(tx: SponsoredTx, knownSender?: Address): Promise<Address> {
  const bytes = hexToBytes(tx.payerData || "0x");
  if (bytes.length !== 65) {
    throw new Error(`EOA payerData must be 65 bytes, got ${bytes.length}`);
  }
  const r = bytesToHex(bytes.slice(0, 32));
  const sHex = bytesToHex(bytes.slice(32, 64));
  const yParity = bytes[64];
  if (yParity !== 0 && yParity !== 1) throw new Error("Invalid EOA payer yParity");
  const sBig = BigInt(sHex);
  if (sBig < 1n || sBig > SECP256K1_HALF_N) throw new Error("EOA payer signature violates low-s");
  const sender = knownSender ? getAddress(knownSender) : await recoverSender0x53(tx);
  const hash = payerDigest({
    chainId: tx.chainId,
    sender,
    nonce: tx.nonce,
    maxPriorityFeePerGas: tx.maxPriorityFeePerGas,
    maxFeePerGas: tx.maxFeePerGas,
    gasLimit: tx.gasLimit,
  });
  return getAddress(await recoverAddress({ hash, signature: { r, s: sHex, yParity } }));
}

export async function decodeSigned0x53(rawSigned: Hex): Promise<{ tx: SponsoredTx; sender: Address }> {
  const raw = hexToBytes(rawSigned);
  if (raw.length < 2 || raw[0] !== TX_TYPE_SPONSORED) {
    throw new Error(`Expected 0x53 envelope prefix, got 0x${raw[0]?.toString(16) ?? ""}`);
  }
  const items = fromRlp(raw.slice(1), "hex") as any[];
  if (!Array.isArray(items) || items.length !== 14) {
    throw new Error(`Expected 14 RLP fields, got ${Array.isArray(items) ? items.length : typeof items}`);
  }
  const toHexVal = items[5] as Hex;
  const toAddr = hexToBytes(toHexVal).length === 20 ? getAddress(toHexVal) : null;
  if (toAddr === null && hexToBytes(toHexVal).length !== 0) {
    throw new Error("Invalid `to` address length");
  }
  const accessList: AccessListEntry[] = (items[8] as any[]).map((entry) => ({
    address: getAddress(entry[0] as Hex),
    storageKeys: entry[1] as Hex[],
  }));
  const tx: SponsoredTx = {
    chainId: rlpHexToBigint(items[0] as Hex),
    nonce: rlpHexToBigint(items[1] as Hex),
    maxPriorityFeePerGas: rlpHexToBigint(items[2] as Hex),
    maxFeePerGas: rlpHexToBigint(items[3] as Hex),
    gasLimit: rlpHexToBigint(items[4] as Hex),
    to: toAddr,
    value: rlpHexToBigint(items[6] as Hex),
    data: (items[7] as Hex) || "0x",
    accessList,
    payer: getAddress(items[9] as Hex),
    payerData: (items[10] as Hex) || "0x",
    yParity: Number(rlpHexToBigint(items[11] as Hex)),
    r: rlpHexToBigint(items[12] as Hex),
    s: rlpHexToBigint(items[13] as Hex),
  };
  const sender = await recoverSender0x53(tx);
  return { tx, sender };
}
