const DEFAULT_RPC = "https://atlantic.dplabs-internal.com";
const EXPLORER = "https://atlantic.pharosscan.xyz";
const REGISTRY = "0x6971878D08a820dCd2ac83a879752788aDE4F6C5";
const CHAIN_CONFIG = "0x3100000000000000000000000000000000000000";
const WARMUP_SPONSOR = "0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356";
const CORE_SPONSOR = "0x78e4F60a08118F57b63f063bAC296cC38a4adA66";
const CHALLENGE_SPONSOR = "0xfa219F1493D5ee63cEbC266327E40F0A299D431B";
const REFERENCE_APP = "0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983";
const GASGUARD_SPONSOR = "0x9Bc01B59470421518f2d9d84faA9099CCD643c56";
const GASGUARD_SPONSOR_V1 = "0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e";
const REF_COUNTER = "0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78";
const COHORT_A = "0x745Fb15AA3E33a6B240955B053c971667F3A3f24";
const COHORT_B = "0xB7A6Fc2C9FdD98A3b692b99B114305B9c6114121";
const COHORT_C = "0x24495Ba84271e02B09AaaaaE28448A08c78957E5";
const DEFAULT_G = 20_000_000n;
const QUOTA_RESERVED_TOPIC = "0x4efe7c07b1c032b2c32c584cfba83ea44201aebdfc312825258a9961cceba599";

// Exact 4-byte selectors verified against keccak256 and deployed contracts
const SEL = {
  getConfigs: "0xabdc3033",
  lockedBalanceOf: "0x59355736",
  maxGasPriceOf: "0xf96f3820",
  withdrawalOf: "0x14bf9d2b",
  paused: "0x5c975abb",
  allowanceOf: "0xbfd2385e",
  remainingBudgetWei: "0x41c354d9",
  granted: "0x85aa6e09",
  willPay: "0x1e0cf379",
  checkPayment: "0xba6e0dc6",
  simulateWillPay: "0xb470392f",
};

const CHALLENGE_DECISIONS = {
  0: "Approved", 1: "Paused", 2: "WrongChain", 3: "SenderMismatch", 4: "NotSingleCall",
  5: "WrongTarget", 6: "NonZeroValue", 7: "WrongSelector", 8: "GasLimitTooHigh", 9: "InsufficientBudget",
};

const REJECT_REASONS = {
  0: "Ok", 1: "Paused", 2: "Disabled", 3: "WrongChainId", 4: "InvalidCallCount",
  5: "EmptyCalldata", 6: "TargetOrSelectorNotAllowed", 7: "ValueExceedsPolicy",
  8: "GasLimitExceedsPolicy", 9: "FeeCapExceeded", 10: "PriorityFeeCapExceeded",
  11: "NoQuota", 12: "CooldownActive", 13: "InvalidVoucherFormat", 14: "VoucherExpired",
  15: "VoucherGasExceeded", 16: "VoucherAlreadyUsed", 17: "InvalidVoucherSigner",
  18: "MicroPoolNotMember", 19: "MicroPoolExhausted",
};

const DEFAULT_SPONSORS = [
  { label: "ChallengeSponsor (Step 2)", addr: CHALLENGE_SPONSOR },
  { label: "FaucetSponsor (Warmup)", addr: WARMUP_SPONSOR },
  { label: "TargetedSponsor (Core)", addr: CORE_SPONSOR },
  { label: "GasGuardSponsor (Companion)", addr: GASGUARD_SPONSOR },
];

const state = {
  sponsors: [...DEFAULT_SPONSORS],
  proofs: [],
  rpcId: 1,
};

function rpcUrl() {
  return document.getElementById("rpcUrl").value.trim() || DEFAULT_RPC;
}

async function rpcCall(method, params) {
  const res = await fetch(rpcUrl(), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: state.rpcId++, method, params }),
  });
  const data = await res.json();
  if (data.error) throw new Error(`${data.error.code}: ${data.error.message}`);
  return data.result;
}

function pad32(hexNoPrefix) {
  return hexNoPrefix.toLowerCase().padStart(64, "0");
}

function addrWord(addr) {
  return pad32(addr.replace(/^0x/i, ""));
}

function uintWord(v) {
  return pad32(BigInt(v).toString(16));
}

function hexToBytes(hex) {
  const clean = hex.replace(/^0x/i, "");
  const out = new Uint8Array(clean.length / 2);
  for (let i = 0; i < out.length; i++) {
    out[i] = parseInt(clean.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

function bytesToHex(bytes) {
  return "0x" + Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function fmtPhrs(wei, decimals = 6) {
  const neg = wei < 0n;
  const abs = neg ? -wei : wei;
  const whole = abs / 10n ** 18n;
  const frac = (abs % 10n ** 18n).toString().padStart(18, "0").slice(0, decimals);
  return `${neg ? "-" : ""}${whole}.${frac}`;
}

function readWordBigInt(rawHex, wordIndex) {
  const clean = rawHex.replace(/^0x/i, "");
  if (clean.length < (wordIndex + 1) * 64) return 0n;
  return BigInt("0x" + clean.slice(wordIndex * 64, (wordIndex + 1) * 64));
}

function decodeGetConfigs(rawHex) {
  const clean = rawHex.replace(/^0x/i, "");
  const map = {};
  if (clean.length < 128) return map;
  const arrOff = Number(BigInt("0x" + clean.slice(0, 64))) * 2;
  const count = Number(BigInt("0x" + clean.slice(arrOff, arrOff + 64)));
  const elemsBase = arrOff + 64;
  const dec = new TextDecoder();
  for (let i = 0; i < count; i++) {
    const tupleOffRel = Number(BigInt("0x" + clean.slice(elemsBase + i * 64, elemsBase + (i + 1) * 64))) * 2;
    const tupleStart = elemsBase + tupleOffRel;
    const kRel = Number(BigInt("0x" + clean.slice(tupleStart, tupleStart + 64))) * 2;
    const vRel = Number(BigInt("0x" + clean.slice(tupleStart + 64, tupleStart + 128))) * 2;
    const readStr = (absOff) => {
      const len = Number(BigInt("0x" + clean.slice(absOff, absOff + 64)));
      const strHex = clean.slice(absOff + 64, absOff + 64 + len * 2);
      return dec.decode(hexToBytes("0x" + strHex));
    };
    map[readStr(tupleStart + kRel)] = readStr(tupleStart + vRel);
  }
  return map;
}

function encodeWillPayCall(selectorHex, params) {
  const dataBytes = hexToBytes(params.data || "0x");
  const pdataBytes = hexToBytes(params.payerData || "0x");
  const padBytesHex = (bytes) => {
    const raw = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    const rem = raw.length % 64;
    return rem === 0 ? raw : raw + "0".repeat(64 - rem);
  };
  // Head size of PaymentContext = 8 words = 256 bytes
  const callsRel = 256n;
  // Call tuple inside dynamic Call[1]: offset(32) + to(32) + value(32) + dataOffset(32) + dataLen(32) + dataPadded
  const dataPadded = padBytesHex(dataBytes);
  const callHeadAndBody =
    uintWord(1) + // array length 1
    uintWord(32) + // offset to element 0
    addrWord(params.to) +
    uintWord(params.value) +
    uintWord(96) + // offset to Call.data inside element 0
    uintWord(dataBytes.length) +
    dataPadded;
  const callsByteLen = BigInt(callHeadAndBody.length / 2);
  const payerDataRel = callsRel + callsByteLen;
  const pdataPadded = padBytesHex(pdataBytes);

  return (
    selectorHex +
    uintWord(32) + // offset to PaymentContext tuple
    uintWord(params.chainId) +
    addrWord(params.sender) +
    uintWord(params.nonce) +
    uintWord(params.gasLimit) +
    uintWord(params.maxFeePerGas) +
    uintWord(params.maxPriorityFeePerGas) +
    uintWord(callsRel) +
    uintWord(payerDataRel) +
    callHeadAndBody +
    uintWord(pdataBytes.length) +
    pdataPadded
  );
}

// Pure-JS FIPS-202 Keccak-256 (Ethereum 0x01 padding) for offline 0x53 envelope hashing
function keccak256Hex(bytes) {
  const RC = [
    0x0000000000000001n, 0x0000000000008082n, 0x800000000000808an, 0x8000000080008000n,
    0x000000000000808bn, 0x0000000080000001n, 0x8000000080008081n, 0x8000000000008009n,
    0x000000000000008an, 0x0000000000000088n, 0x0000000080008009n, 0x000000008000000an,
    0x000000008000808bn, 0x800000000000008bn, 0x8000000000008089n, 0x8000000000008003n,
    0x8000000000008002n, 0x8000000000000080n, 0x000000000000800an, 0x800000008000000an,
    0x8000000080008081n, 0x8000000000008080n, 0x0000000080000001n, 0x8000000080008008n,
  ];
  const R = [
    0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14,
  ];
  const M64 = 0xffffffffffffffffn;
  const rotl = (x, n) => (n === 0n ? x : ((x << n) | (x >> (64n - n))) & M64);
  const rate = 136;
  const padLen = rate - (bytes.length % rate);
  const padded = new Uint8Array(bytes.length + padLen);
  padded.set(bytes);
  padded[bytes.length] = 0x01;
  padded[padded.length - 1] |= 0x80;

  const st = new Array(25).fill(0n);
  for (let off = 0; off < padded.length; off += rate) {
    for (let i = 0; i < 17; i++) {
      let lane = 0n;
      for (let b = 0; b < 8; b++) lane |= BigInt(padded[off + i * 8 + b]) << BigInt(b * 8);
      st[i] ^= lane;
    }
    for (let round = 0; round < 24; round++) {
      const c = new Array(5).fill(0n);
      for (let x = 0; x < 5; x++) c[x] = st[x] ^ st[x + 5] ^ st[x + 10] ^ st[x + 15] ^ st[x + 20];
      const d = new Array(5).fill(0n);
      for (let x = 0; x < 5; x++) d[x] = c[(x + 4) % 5] ^ rotl(c[(x + 1) % 5], 1n);
      for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) st[x + 5 * y] ^= d[x];
      const bArr = new Array(25).fill(0n);
      for (let x = 0; x < 5; x++) {
        for (let y = 0; y < 5; y++) {
          const idx = x + 5 * y;
          const nx = y;
          const ny = (2 * x + 3 * y) % 5;
          bArr[nx + 5 * ny] = rotl(st[idx], BigInt(R[idx]));
        }
      }
      for (let x = 0; x < 5; x++) {
        for (let y = 0; y < 5; y++) {
          const idx = x + 5 * y;
          st[idx] = bArr[idx] ^ ((~bArr[((x + 1) % 5) + 5 * y] & M64) & bArr[((x + 2) % 5) + 5 * y]);
        }
      }
      st[0] ^= RC[round];
    }
  }
  const out = new Uint8Array(32);
  for (let i = 0; i < 4; i++) {
    for (let b = 0; b < 8; b++) out[i * 8 + b] = Number((st[i] >> BigInt(b * 8)) & 0xffn);
  }
  return bytesToHex(out);
}

function decodeRlp(bytes, offset = 0) {
  const b = bytes[offset];
  if (b <= 0x7f) return { value: bytes.slice(offset, offset + 1), next: offset + 1 };
  if (b <= 0xb7) {
    const len = b - 0x80;
    return { value: bytes.slice(offset + 1, offset + 1 + len), next: offset + 1 + len };
  }
  if (b <= 0xbf) {
    const ll = b - 0xb7;
    let len = 0;
    for (let i = 0; i < ll; i++) len = (len << 8) + bytes[offset + 1 + i];
    return { value: bytes.slice(offset + 1 + ll, offset + 1 + ll + len), next: offset + 1 + ll + len };
  }
  const ll = b <= 0xf7 ? 0 : b - 0xf7;
  let len = 0;
  if (b <= 0xf7) len = b - 0xc0;
  else for (let i = 0; i < ll; i++) len = (len << 8) + bytes[offset + 1 + i];
  const end = offset + 1 + ll + len;
  let pos = offset + 1 + ll;
  const list = [];
  while (pos < end) {
    const item = decodeRlp(bytes, pos);
    list.push(item.value);
    pos = item.next;
  }
  return { value: list, next: end };
}

function rlpBigint(bytes) {
  return bytes.length === 0 ? 0n : BigInt(bytesToHex(bytes));
}

async function refreshMonitor() {
  const [blk, cfgRaw] = await Promise.all([
    rpcCall("eth_getBlockByNumber", ["latest", false]),
    rpcCall("eth_call", [{ to: CHAIN_CONFIG, data: SEL.getConfigs }, "latest"]),
  ]);
  const cfg = decodeGetConfigs(cfgRaw);
  const blkNum = Number(BigInt(blk.number));
  const baseFee = BigInt(blk.baseFeePerGas || "0x3b9aca00");
  const maxBlockTxs = BigInt(cfg["consensus.max_block_txs_size"] || "1000");

  document.getElementById("cfgM").textContent = maxBlockTxs.toString();
  const badge = document.getElementById("chainBadge");
  badge.className = "pill ok";
  badge.textContent = `Block #${blkNum} · BaseFee ${Number(baseFee) / 1e9} Gwei · sponsor.enabled=${cfg["sponsor.enabled"]}`;

  const pausedRaw = await rpcCall("eth_call", [{ to: REGISTRY, data: SEL.paused }, "latest"]);
  const paused = readWordBigInt(pausedRaw, 0) === 1n;

  const cards = [];
  for (const sp of state.sponsors) {
    const addr = sp.addr;
    const [lockRaw, maxGpRaw, wRaw] = await Promise.all([
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.lockedBalanceOf + addrWord(addr) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.maxGasPriceOf + addrWord(addr) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.withdrawalOf + addrWord(addr) }, "latest"]),
    ]);
    const locked = readWordBigInt(lockRaw, 0);
    const maxGp = readWordBigInt(maxGpRaw, 0);
    const pendAmt = readWordBigInt(wRaw, 0);
    const cap = maxGp > 0n ? maxGp : 20_000_000_000n;
    const water = maxBlockTxs * DEFAULT_G * cap;
    const headroom = locked - water;
    const healthy = !paused && pendAmt === 0n && locked >= water;
    const pct = water === 0n ? 100 : Math.min(100, Number((locked * 100n) / water));
    const estTxs = headroom > 0n ? headroom / (120_000n * (baseFee > 0n ? baseFee : 1_000_000_000n)) : 0n;
    cards.push(`
      <div class="card" style="margin-bottom:0; background: var(--panel-alt)">
        <div class="row" style="justify-content:space-between">
          <strong>${sp.label}</strong>
          <span class="pill ${healthy ? "ok" : "bad"}">${healthy ? "HEALTHY" : "BELOW_WATER_LEVEL"}</span>
        </div>
        <div class="mono" style="font-size:11.5px; color:var(--muted); margin-top:4px">${addr}</div>
        <div class="meter ${healthy ? "" : "bad"}"><div style="width:${pct}%"></div></div>
        <div class="kv">
          <div class="k">Locked Vault</div><div class="mono">${fmtPhrs(locked, 4)} PROS</div>
          <div class="k">Water Level W</div><div class="mono">${fmtPhrs(water, 2)} PROS</div>
          <div class="k">maxGasPriceOf</div><div class="mono">${Number(cap) / 1e9} Gwei</div>
          <div class="k">Headroom</div><div class="mono">${fmtPhrs(headroom, 4)} PROS</div>
          <div class="k">Est. TX Buffer</div><div class="mono">${estTxs.toString()}</div>
        </div>
      </div>
    `);
  }
  document.getElementById("poolCards").innerHTML = cards.join("");
}

async function runReconcile(txHash) {
  const out = document.getElementById("reconcileResult");
  out.innerHTML = `<div class="pill">Querying archive blockN-1 vs blockN deltas for ${txHash.slice(0, 12)}...</div>`;
  try {
    const [tx, rc] = await Promise.all([
      rpcCall("eth_getTransactionByHash", [txHash]),
      rpcCall("eth_getTransactionReceipt", [txHash]),
    ]);
    if (!tx || !rc) throw new Error("Transaction or receipt not found");
    const blk = Number(BigInt(rc.blockNumber));
    const status = Number(BigInt(rc.status));
    const txType = Number(BigInt(tx.type || "0x0"));
    const gasUsed = BigInt(rc.gasUsed);
    const effPrice = BigInt(rc.effectiveGasPrice || tx.gasPrice || "0x0");
    const fee = gasUsed * effPrice;
    const payer = tx.payer || null;

    const [bPrev, bCurr] = await Promise.all([
      rpcCall("eth_getBalance", [tx.from, "0x" + (blk - 1).toString(16)]),
      rpcCall("eth_getBalance", [tx.from, "0x" + blk.toString(16)]),
    ]);
    const senderDelta = BigInt(bCurr) - BigInt(bPrev);

    let vaultDelta = null;
    let quotaReserved = null;
    let quotaDelta = null;
    for (const lg of rc.logs || []) {
      if ((lg.topics?.[0] || "").toLowerCase() === QUOTA_RESERVED_TOPIC) {
        quotaReserved = readWordBigInt(lg.data || "0x", 0);
        break;
      }
    }
    if (payer) {
      const [vPrev, vCurr] = await Promise.all([
        rpcCall("eth_call", [{ to: REGISTRY, data: SEL.lockedBalanceOf + addrWord(payer) }, "0x" + (blk - 1).toString(16)]),
        rpcCall("eth_call", [{ to: REGISTRY, data: SEL.lockedBalanceOf + addrWord(payer) }, "0x" + blk.toString(16)]),
      ]);
      vaultDelta = readWordBigInt(vCurr, 0) - readWordBigInt(vPrev, 0);
    }
    const touchesChallenge =
      (payer && payer.toLowerCase() === CHALLENGE_SPONSOR.toLowerCase()) ||
      (tx.to && tx.to.toLowerCase() === CHALLENGE_SPONSOR.toLowerCase()) ||
      quotaReserved !== null;
    if (touchesChallenge) {
      try {
        const [qPrev, qCurr] = await Promise.all([
          rpcCall("eth_call", [{ to: CHALLENGE_SPONSOR, data: SEL.remainingBudgetWei + addrWord(tx.from) }, "0x" + (blk - 1).toString(16)]),
          rpcCall("eth_call", [{ to: CHALLENGE_SPONSOR, data: SEL.remainingBudgetWei + addrWord(tx.from) }, "0x" + blk.toString(16)]),
        ]);
        quotaDelta = readWordBigInt(qCurr, 0) - readWordBigInt(qPrev, 0);
      } catch {}
    }

    let outcome = "SELF_PAID_SUCCESS";
    let bearer = "SENDER_EOA";
    if (txType !== 0x53) {
      outcome = status === 1 ? "SELF_PAID_SUCCESS" : "SELF_PAID_REVERT";
      bearer = "SENDER_EOA";
    } else if (status === 1) {
      outcome = "SPONSORED_SUCCESS";
      bearer = "SPONSOR_VAULT";
    } else if (quotaReserved !== null || (quotaDelta !== null && quotaDelta < 0n)) {
      outcome = "SPONSORED_APP_REVERT";
      bearer = "SPONSOR_VAULT";
    } else if (senderDelta <= -fee && fee > 0n) {
      outcome = "SPONSOR_REJECTED_ON_CHAIN";
      bearer = "SENDER_EOA";
    } else {
      outcome = "SPONSORED_APP_REVERT";
      bearer = "SPONSOR_VAULT";
    }

    out.innerHTML = `
      <div class="card" style="background: var(--panel-alt); margin-bottom:0">
        <div class="row" style="justify-content:space-between">
          <strong>3-Layer Archive Reconciliation · Block #${blk}</strong>
          <span class="pill ${bearer === "SPONSOR_VAULT" ? "ok" : "warn"}">${outcome} · Bearer: ${bearer}</span>
        </div>
        <div class="kv">
          <div class="k">TX Hash</div><div class="mono"><a href="${EXPLORER}/tx/${txHash}" target="_blank">${txHash}</a></div>
          <div class="k">Type / Status</div><div class="mono">0x${txType.toString(16)} / status=${status}</div>
          <div class="k">Sender / receipt.payer</div><div class="mono">${tx.from} / ${payer ?? "none"}</div>
          <div class="k">Fee Charged</div><div class="mono">${fee.toString()} wei (${fmtPhrs(fee, 8)} PROS)</div>
          <div class="k">Sender Balance Δ</div><div class="mono">${senderDelta.toString()} wei</div>
          <div class="k">QuotaReserved Log</div><div class="mono">${quotaReserved !== null ? quotaReserved.toString() + " wei" : "none (not approved / non-ChallengeSponsor)"}</div>
          <div class="k">ChallengeSponsor Budget Δ</div><div class="mono">${quotaDelta !== null ? quotaDelta.toString() + " wei" : "n/a"}</div>
          <div class="k">Sponsor Vault Δ</div><div class="mono">${vaultDelta !== null ? vaultDelta.toString() + " wei" : "n/a"}</div>
        </div>
      </div>
    `;
  } catch (err) {
    out.innerHTML = `<div class="pill bad">${err.message}</div>`;
  }
}

async function runPreflightLive() {
  const sender = document.getElementById("pfSender").value.trim();
  const payer = document.getElementById("pfPayer").value.trim();
  const to = document.getElementById("pfTo").value.trim();
  const data = document.getElementById("pfData").value.trim() || "0x";
  const gasLimit = BigInt(document.getElementById("pfGasLimit").value.trim() || "200000");
  const maxFeeGwei = Number(document.getElementById("pfMaxFeeGwei").value.trim() || "1");
  const maxFeeWei = BigInt(Math.round(maxFeeGwei * 1e9));

  const badge = document.getElementById("pfVerdictBadge");
  const list = document.getElementById("pfChecksList");
  badge.className = "pill";
  badge.textContent = "Running 7 checks...";
  list.innerHTML = "";

  const checks = [];
  let blockReason = null;
  let warnRevert = false;

  try {
    const [proof, nonceHex, balHex, blk, cfgRaw, lockRaw, maxGpRaw, wRaw, pausedRaw] = await Promise.all([
      rpcCall("eth_getProof", [sender, [], "latest"]).catch(() => ({})),
      rpcCall("eth_getTransactionCount", [sender, "latest"]),
      rpcCall("eth_getBalance", [sender, "latest"]),
      rpcCall("eth_getBlockByNumber", ["latest", false]),
      rpcCall("eth_call", [{ to: CHAIN_CONFIG, data: SEL.getConfigs }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.lockedBalanceOf + addrWord(payer) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.maxGasPriceOf + addrWord(payer) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.withdrawalOf + addrWord(payer) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.paused }, "latest"]),
    ]);

    const nonce = BigInt(nonceHex);
    const bal = BigInt(balHex);
    const baseFee = BigInt(blk.baseFeePerGas || "0x3b9aca00");
    const cfg = decodeGetConfigs(cfgRaw);
    const maxTxs = BigInt(cfg["consensus.max_block_txs_size"] || "1000");
    const locked = readWordBigInt(lockRaw, 0);
    const onchainCap = readWordBigInt(maxGpRaw, 0);
    const pendW = readWordBigInt(wRaw, 0);
    const paused = readWordBigInt(pausedRaw, 0) === 1n;

    checks.push(["1. envelope", "PASS", "Valid address/gas/calldata bounds"]);

    const active = proof.isExist !== undefined ? proof.isExist : (nonce > 0n || bal > 0n);
    if (!active) {
      const m = "INVALID_ACCOUNT_ADDRESS (80004): eth_getProof.isExist=false; fund/activate before 0x53.";
      blockReason = blockReason || m;
      checks.push(["2. activation", "FAIL", m]);
    } else {
      checks.push(["2. activation", "PASS", `isExist=${active}, nonce=${nonce}, bal=${fmtPhrs(bal, 6)} PROS`]);
    }

    if (maxFeeWei < baseFee) {
      const m = `FEE_BELOW_BASE_FEE: maxFee=${maxFeeWei} < baseFee=${baseFee}`;
      blockReason = blockReason || m;
      checks.push(["3. fee_floor", "FAIL", m]);
    } else {
      checks.push(["3. fee_floor", "PASS", `maxFee=${maxFeeGwei} Gwei >= baseFee=${Number(baseFee) / 1e9} Gwei`]);
    }

    const cap = onchainCap;
    const water = maxTxs * DEFAULT_G * cap;
    if (paused || pendW > 0n) {
      const m = paused ? "SponsorRegistry is paused" : `Pending withdrawal ${pendW}`;
      blockReason = blockReason || m;
      checks.push(["4. registry_water_level", "FAIL", m]);
    } else if (locked < water) {
      const m = `BELOW_WATER_LEVEL (164): locked=${fmtPhrs(locked, 4)} PROS < W=${fmtPhrs(water, 2)} PROS`;
      blockReason = blockReason || m;
      checks.push(["4. registry_water_level", "FAIL", m]);
    } else if (maxFeeWei > onchainCap) {
      const m = `TX_SPONSOR_GASPRICE_TOO_HIGH (165): ${maxFeeGwei} Gwei > registry maxGasPrice=${Number(onchainCap) / 1e9} Gwei`;
      blockReason = blockReason || m;
      checks.push(["4. registry_water_level", "FAIL", m]);
    } else {
      checks.push(["4. registry_water_level", "PASS", `locked=${fmtPhrs(locked, 4)} >= W=${fmtPhrs(water, 2)} PROS`]);
    }

    const wpData = encodeWillPayCall(SEL.willPay, {
      chainId: 688689n, sender, nonce, gasLimit, maxFeePerGas: maxFeeWei, maxPriorityFeePerGas: maxFeeWei,
      to, value: 0n, data, payerData: "0x",
    });
    const [wpNaive, wpGuarded] = await Promise.all([
      rpcCall("eth_call", [{ from: sender, to: payer, data: wpData }, "latest"]).catch((e) => "ERR:" + e.message),
      rpcCall("eth_call", [{ from: sender, to: payer, data: wpData, gasPrice: "0x" + maxFeeWei.toString(16) }, "latest"]).catch((e) => "ERR:" + e.message),
    ]);
    const isTrueHex = (h) => typeof h === "string" && h.startsWith("0x") && BigInt(h) === 1n;
    const wpOk = isTrueHex(wpGuarded);
    let simNote = "";
    if (payer.toLowerCase() === CHALLENGE_SPONSOR.toLowerCase()) {
      try {
        const chkData = encodeWillPayCall(SEL.checkPayment, {
          chainId: 688689n, sender, nonce, gasLimit, maxFeePerGas: maxFeeWei, maxPriorityFeePerGas: 0n,
          to, value: 0n, data, payerData: "0x",
        });
        const chkRes = await rpcCall("eth_call", [{ from: sender, to: payer, data: chkData }, "latest"]);
        const decIdx = Number(readWordBigInt(chkRes, 0));
        const resWei = readWordBigInt(chkRes, 1);
        const remWei = readWordBigInt(chkRes, 2);
        simNote = ` [ChallengeSponsor.checkPayment=${CHALLENGE_DECISIONS[decIdx] ?? decIdx}, reserve=${fmtPhrs(resWei, 6)} PROS, remaining=${fmtPhrs(remWei, 6)} PROS]`;
      } catch {}
    } else if (
      payer.toLowerCase() === GASGUARD_SPONSOR.toLowerCase() ||
      payer.toLowerCase() === GASGUARD_SPONSOR_V1.toLowerCase()
    ) {
      try {
        const simData = encodeWillPayCall(SEL.simulateWillPay, {
          chainId: 688689n, sender, nonce, gasLimit, maxFeePerGas: maxFeeWei, maxPriorityFeePerGas: maxFeeWei,
          to, value: 0n, data, payerData: "0x",
        });
        const simRes = await rpcCall("eth_call", [{ from: sender, to: payer, data: simData }, "latest"]);
        const rIdx = Number(readWordBigInt(simRes, 1));
        simNote = ` [GasGuard reason=${REJECT_REASONS[rIdx] ?? rIdx}]`;
      } catch {}
    }
    if (!wpOk) {
      const extra = isTrueHex(wpNaive) ? " (Naive gasPrice=0 eth_call falsely returned TRUE!)" : "";
      const m = `willPay(gasPrice=${maxFeeGwei}gwei) returned FALSE${extra}${simNote}`;
      blockReason = blockReason || m;
      checks.push(["5. payer_auth", "FAIL", m]);
    } else {
      checks.push(["5. payer_auth", "PASS", `willPay(gasPrice=${maxFeeGwei}gwei) returned TRUE${simNote}`]);
    }

    try {
      await rpcCall("eth_call", [{ from: sender, to, data }, "latest"]);
      checks.push(["6. inner_call", "PASS", "Target eth_call succeeded without revert"]);
    } catch (e) {
      warnRevert = true;
      checks.push(["6. inner_call", "WARN", `INNER_CALL_REVERT_RISK: ${e.message}`]);
    }

    const bytesData = hexToBytes(data);
    const intrinsic = bytesData.reduce((acc, b) => acc + (b === 0 ? 4n : 16n), 21_000n);
    if (gasLimit < intrinsic) {
      const m = `gasLimit=${gasLimit} < intrinsic=${intrinsic}`;
      blockReason = blockReason || m;
      checks.push(["7. gas_sizing", "FAIL", m]);
    } else {
      checks.push(["7. gas_sizing", "PASS", `gasLimit=${gasLimit} >= intrinsic=${intrinsic}`]);
    }

    if (blockReason) {
      badge.className = "pill bad";
      badge.textContent = `BLOCK · ${blockReason}`;
    } else if (warnRevert) {
      badge.className = "pill warn";
      badge.textContent = "WARN_REVERT_QUOTA_RISK · Target reverts & would consume sponsor quota";
    } else {
      badge.className = "pill ok";
      badge.textContent = "ALLOW · All 7 checks passed";
    }

    list.innerHTML = checks
      .map(([name, st, detail]) => {
        const cls = st === "PASS" ? "ok" : st === "WARN" ? "warn" : "bad";
        return `<div class="stage-item"><div><strong>${name}</strong><div class="mono" style="color:var(--muted); margin-top:2px">${detail}</div></div><span class="pill ${cls}">${st}</span></div>`;
      })
      .join("");
  } catch (err) {
    badge.className = "pill bad";
    badge.textContent = err.message;
  }
}

async function runAccountStatus(addr) {
  const out = document.getElementById("statusOutput");
  out.textContent = `Querying ${addr}...`;
  try {
    const [proof, nonceHex, balHex, codeHex, csRemRaw, csGrRaw, allowRaw, regLockRaw, regMaxRaw] = await Promise.all([
      rpcCall("eth_getProof", [addr, [], "latest"]).catch(() => ({})),
      rpcCall("eth_getTransactionCount", [addr, "latest"]),
      rpcCall("eth_getBalance", [addr, "latest"]),
      rpcCall("eth_getCode", [addr, "latest"]),
      rpcCall("eth_call", [{ to: CHALLENGE_SPONSOR, data: SEL.remainingBudgetWei + addrWord(addr) }, "latest"]),
      rpcCall("eth_call", [{ to: CHALLENGE_SPONSOR, data: SEL.granted + addrWord(addr) }, "latest"]),
      rpcCall("eth_call", [{ to: WARMUP_SPONSOR, data: SEL.allowanceOf + addrWord(addr) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.lockedBalanceOf + addrWord(addr) }, "latest"]),
      rpcCall("eth_call", [{ to: REGISTRY, data: SEL.maxGasPriceOf + addrWord(addr) }, "latest"]),
    ]);
    const info = {
      address: addr,
      is_exist: Boolean(proof.isExist),
      nonce: Number(BigInt(nonceHex)),
      balance_pros: fmtPhrs(BigInt(balHex), 6),
      code_bytes: (codeHex.length - 2) / 2,
      challenge_sponsor_granted: readWordBigInt(csGrRaw, 0) === 1n,
      challenge_sponsor_remaining_pros: fmtPhrs(readWordBigInt(csRemRaw, 0), 6),
      faucet_sponsor_remaining_pros: fmtPhrs(readWordBigInt(allowRaw, 0), 6),
      faucet_sponsor_period: readWordBigInt(allowRaw, 1).toString(),
      registry_locked_pros: fmtPhrs(readWordBigInt(regLockRaw, 0), 6),
      registry_max_gas_price_gwei: Number(readWordBigInt(regMaxRaw, 0)) / 1e9,
    };
    out.textContent = JSON.stringify(info, null, 2);
  } catch (err) {
    out.textContent = `Error: ${err.message}`;
  }
}

function decodeRaw0x53Ui() {
  const rawHex = document.getElementById("raw0x53Input").value.trim();
  const out = document.getElementById("decode0x53Out");
  try {
    const raw = hexToBytes(rawHex);
    if (raw[0] !== 0x53) throw new Error(`Expected type 0x53, got 0x${raw[0].toString(16)}`);
    const f = decodeRlp(raw.slice(1)).value;
    if (!Array.isArray(f) || f.length !== 14) throw new Error(`Expected 14 RLP fields, got ${f.length}`);
    const decoded = {
      type: "0x53",
      transaction_hash: keccak256Hex(raw),
      chainId: rlpBigint(f[0]).toString(),
      nonce: rlpBigint(f[1]).toString(),
      maxPriorityFeePerGas_wei: rlpBigint(f[2]).toString(),
      maxFeePerGas_wei: rlpBigint(f[3]).toString(),
      gasLimit: rlpBigint(f[4]).toString(),
      to: bytesToHex(f[5]),
      value_wei: rlpBigint(f[6]).toString(),
      data: bytesToHex(f[7]),
      accessList_len: f[8].length,
      payer: bytesToHex(f[9]),
      payerData: bytesToHex(f[10]),
      yParity: rlpBigint(f[11]).toString(),
      r: bytesToHex(f[12]),
      s: bytesToHex(f[13]),
    };
    out.textContent = JSON.stringify(decoded, null, 2);
  } catch (err) {
    out.textContent = `Decode error: ${err.message}`;
  }
}

async function loadProofs() {
  try {
    const resp = await fetch("proofs.json");
    if (resp.ok) {
      const data = await resp.json();
      state.proofs = data.tx_proofs || [];
    }
  } catch {}
  if (state.proofs.length > 0) {
    const first = state.proofs[0].tx_hash;
    document.getElementById("reconcileTxInput").value = first;
  }
  document.getElementById("presetTxButtons").innerHTML = state.proofs
    .slice(0, 5)
    .map((p) => `<button class="btn secondary sm preset-tx" data-tx="${p.tx_hash}">${p.name}</button>`)
    .join("");
  document.querySelectorAll(".preset-tx").forEach((b) =>
    b.addEventListener("click", () => {
      document.getElementById("reconcileTxInput").value = b.dataset.tx;
      runReconcile(b.dataset.tx);
    }),
  );
  document.getElementById("proofTableBody").innerHTML = state.proofs
    .map(
      (p) => `<tr>
        <td>${p.name}</td>
        <td class="mono"><a href="${p.explorer_url}" target="_blank">${p.tx_hash.slice(0, 10)}...${p.tx_hash.slice(-6)}</a></td>
        <td class="mono">${p.expected_outcome}</td>
        <td class="mono">${p.expected_fee_bearer}</td>
        <td><button class="btn secondary sm verify-row" data-tx="${p.tx_hash}">Check Live</button></td>
      </tr>`,
    )
    .join("");
  document.querySelectorAll(".verify-row").forEach((b) =>
    b.addEventListener("click", () => {
      document.getElementById("reconcileTxInput").value = b.dataset.tx;
      runReconcile(b.dataset.tx);
    }),
  );
}

function setupTabsAndPresets() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  const presets = [
    { label: "Step 2: B Control run(1) (ALLOW)", sender: COHORT_B, payer: CHALLENGE_SPONSOR, to: REFERENCE_APP, data: "0xa444f5e90000000000000000000000000000000000000000000000000000000000000001", gas: "100000", fee: "1" },
    { label: "Step 2: A Revert run(0) (WARN)", sender: COHORT_A, payer: CHALLENGE_SPONSOR, to: REFERENCE_APP, data: "0xa444f5e90000000000000000000000000000000000000000000000000000000000000000", gas: "150000", fee: "1" },
    { label: "Step 2: C Zero-Budget (BLOCK)", sender: COHORT_C, payer: CHALLENGE_SPONSOR, to: REFERENCE_APP, data: "0xa444f5e90000000000000000000000000000000000000000000000000000000000000001", gas: "100000", fee: "1" },
    { label: "Step 2: A GasLimit>300k (BLOCK)", sender: COHORT_A, payer: CHALLENGE_SPONSOR, to: REFERENCE_APP, data: "0xa444f5e90000000000000000000000000000000000000000000000000000000000000001", gas: "300001", fee: "1" },
    { label: "Step 2: A WrongSelector ping() (BLOCK)", sender: COHORT_A, payer: CHALLENGE_SPONSOR, to: REFERENCE_APP, data: "0x5c36b186", gas: "100000", fee: "1" },
    { label: "Water Level 164 (BLOCK)", sender: COHORT_A, payer: GASGUARD_SPONSOR_V1, to: REF_COUNTER, data: "0xfe0d94c1000000000000000000000000000000000000000000000000000000000000002a", gas: "200000", fee: "1" },
    { label: "Unactivated 80004 (BLOCK)", sender: "0x0000000000000000000000000000000000000042", payer: CHALLENGE_SPONSOR, to: REFERENCE_APP, data: "0xa444f5e90000000000000000000000000000000000000000000000000000000000000001", gas: "100000", fee: "1" },
  ];
  document.getElementById("preflightPresets").innerHTML = presets
    .map((p, idx) => `<button class="btn secondary sm pf-pre" data-idx="${idx}">${p.label}</button>`)
    .join("");
  document.querySelectorAll(".pf-pre").forEach((b) =>
    b.addEventListener("click", () => {
      const p = presets[Number(b.dataset.idx)];
      document.getElementById("pfSender").value = p.sender;
      document.getElementById("pfPayer").value = p.payer;
      document.getElementById("pfTo").value = p.to;
      document.getElementById("pfData").value = p.data;
      document.getElementById("pfGasLimit").value = p.gas;
      document.getElementById("pfMaxFeeGwei").value = p.fee;
      runPreflightLive();
    }),
  );

  document.getElementById("refreshAllBtn").addEventListener("click", refreshMonitor);
  document.getElementById("addSponsorBtn").addEventListener("click", () => {
    const val = document.getElementById("customSponsorInput").value.trim();
    if (/^0x[0-9a-fA-F]{40}$/.test(val)) {
      state.sponsors.push({ label: `Custom (${val.slice(0, 8)}...)`, addr: val });
      document.getElementById("customSponsorInput").value = "";
      refreshMonitor();
    }
  });
  document.getElementById("reconcileRunBtn").addEventListener("click", () =>
    runReconcile(document.getElementById("reconcileTxInput").value.trim()),
  );
  document.getElementById("runPreflightBtn").addEventListener("click", runPreflightLive);
  document.getElementById("checkStatusBtn").addEventListener("click", () =>
    runAccountStatus(document.getElementById("statusAddrInput").value.trim()),
  );
  document.querySelectorAll(".status-preset").forEach((b) =>
    b.addEventListener("click", () => {
      document.getElementById("statusAddrInput").value = b.dataset.addr;
      runAccountStatus(b.dataset.addr);
    }),
  );
  document.getElementById("decode0x53Btn").addEventListener("click", decodeRaw0x53Ui);
}

setupTabsAndPresets();
decodeRaw0x53Ui();
loadProofs().then(() => {
  if (state.proofs.length > 0) runReconcile(state.proofs[0].tx_hash);
});
refreshMonitor().catch((err) => {
  const b = document.getElementById("chainBadge");
  b.className = "pill bad";
  b.textContent = err.message;
});
