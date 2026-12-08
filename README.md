# pharos-gasless-guard

**Dual Python + TypeScript `0x53` Sponsored Transaction Toolkit, 7-Stage Protocol-Exact Preflight Guard, `SponsorRegistry` Prometheus Monitor, Archive Fee-Attribution Reconciler, Companion `GasGuardSponsor` Solidity Policy Contract, and Live Atlantic Browser Console**

Built for the **Build Gasless on Pharos: Developer Challenge** (Atlantic Testnet, Chain ID `688689`, baseline `v18.0`).

Live Browser Console (zero build, direct Atlantic RPC): **https://mevlanayalcin.github.io/pharos-gasless-guard/**

---

## Live Atlantic `v18.0` Protocol Findings Implemented Here

1. **Account Activation Uses `eth_getProof.isExist`, Not `nonce > 0` (`errcode 80004`):**
   - A `0x53` transaction from an account absent from state fails admission with `errcode: 80004, errmsg: INVALID_ACCOUNT_ADDRESS`.
   - Receiving `0.001 PHRS` sets `eth_getProof.isExist = true` while `nonce == 0`, allowing the **exact same signed `0x53` raw bytes** to execute at `nonce = 0` (`sender Δ = 0 wei`, `vault Δ = -88,952,000,000,000 wei`).
2. **Exact Atlantic Admission Precedence (`baseFee` → `164` → `165`):**
   - Block base fee (`1 Gwei`) is checked first (`-32602 INVALID_PARAMS: effective gas price less than base fee`).
   - Water level `W = M × G × maxGasPriceOf(payer)` (`M = 1000` in `ChainConfig`, `G = 20,000,000` → `20 PHRS` minimum at `1 Gwei`) is checked second (`errcode: 164, errmsg: TX_SPONSOR_BELOW_WATER_LEVEL`).
   - Sponsor `maxGasPriceOf(payer)` cap is checked third (`errcode: 165, errmsg: TX_SPONSOR_GASPRICE_TOO_HIGH`). Unregistered EOA payers have `maxGasPriceOf = 0` (`W = 0`) and hit `165` rather than `164`.
3. **Fee Attribution & `willPay`-Rejected Receipts:**
   - When `willPay` rejects (`CoreSponsor`), Atlantic `v18.0` can still include the `0x53` TX on-chain (`status = 0`, `receipt.type = 0x53`, `receipt.payer != 0x0`) while debiting the **sender EOA** (`~33.2k * gwei`) and leaving the sponsor vault unchanged (`0`).
   - When `willPay` approves (`WarmupSponsor`) and the target call reverts (`ReferenceCounter.execute(0)`), the **sponsor vault** pays gas (`-42,553,000,000,000 wei`) **and** sender allowance/quota is still deducted (`-200,000,000,000,000 wei`).

---

## Repository Structure

```text
pharos-gasless-guard/
├── README.md
├── SUBMISSION_PROOF.md                 # Confirmed Atlantic addresses, protocol findings & 9 TX receipts
├── evidence/
│   └── atlantic_proofs.json            # Curated on-chain proof bundle verified by `verify-proofs`
├── contracts/
│   ├── foundry.toml
│   ├── src/
│   │   ├── interfaces/ISponsor.sol     # 8-field PaymentContext, Call, ISponsor (0x1e0cf379), IERC165
│   │   ├── interfaces/ISponsorRegistry.sol
│   │   ├── GasGuardSponsor.sol         # Allowlists, gas/fee caps, EIP-712 vouchers, atomic micro-pool
│   │   └── ReferenceCounter.sol        # Positive input succeeds; 0 triggers ZeroValueNotAllowed()
│   └── test/
│       ├── GasGuardSponsor.t.sol       # ERC-165 probes + Boundaries A, B, C
│       ├── GasGuardFuzz.t.sol          # <30k gas STATICCALL ERC-165 test, 256-run fuzz, EIP-712 parity
│       └── GasGuardInvariant.t.sol     # Stateful invariant suite (64 runs, 2,048 calls, 0 reverts)
├── tools/
│   ├── pyproject.toml
│   ├── pharos_gasguard/
│   │   ├── constants.py                # Canonical Atlantic addresses & RejectReason enum table
│   │   ├── tx0x53.py                   # 14-field EIP-2718 0x53 RLP codec, signer & recovery
│   │   ├── rpc.py                      # JSON-RPC + eth_getProof + maxGasPriceOf + gasPrice/override willPay
│   │   ├── preflight.py                # 7-stage protocol-exact preflight guard & RPC error classifier
│   │   ├── monitor.py                  # Auto-cap SponsorRegistry monitor, Prometheus exporter & webhooks
│   │   ├── reconciler.py               # Archive blockN-1 vs blockN reconciler + verify_proof_bundle
│   │   ├── voucher.py                  # EIP-712 voucher signer matching GasGuardSponsor.sol
│   │   └── cli.py                      # `pharos-gasguard` CLI
│   └── tests/
│       └── test_tx0x53.py              # Unit tests: golden vector, 7-stage precedence, Prometheus, verifier
├── ts-sdk/
│   ├── package.json
│   ├── tsconfig.json
│   ├── src/                            # Native TypeScript (`viem`) 0x53 codec, preflight, monitor, reconciler
│   └── tests/tx0x53.test.ts            # Node test suite verifying golden vector & protocol precedence
└── web/
    ├── index.html                      # Live static Atlantic console (GitHub Pages + `pharos-gasguard ui`)
    ├── app.js
    └── styles.css
```

---

## Independent Verification & Quickstart

### 1. Contracts, Fuzzing & Stateful Invariants (Foundry)

```bash
cd contracts
forge install foundry-rs/forge-std --no-git
forge test -vvv
```

### 2. Python SDK, Unit Suite & 1-Command Live Atlantic Proof Audit

```bash
python3 -m venv .venv
.venv/bin/pip install -e ./tools pytest
.venv/bin/pytest -v tools/tests
.venv/bin/pharos-gasguard golden-test
.venv/bin/pharos-gasguard verify-proofs evidence/atlantic_proofs.json
```

### 3. TypeScript `0x53` SDK

```bash
cd ts-sdk
npm ci
npm run typecheck
npm run build
npm test
```

### 4. Monitor Pools, Check Activation & Serve Web Console / Prometheus Metrics

```bash
# Auto-reads SponsorRegistry.maxGasPriceOf per sponsor
.venv/bin/pharos-gasguard monitor --prometheus

# Inspect eth_getProof.isExist + WarmupSponsor allowance
.venv/bin/pharos-gasguard status 0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685

# Run live Prometheus `/metrics` server with optional webhook alerts
.venv/bin/pharos-gasguard monitor --serve-port 9108 --interval 30

# Launch local static Web Console
.venv/bin/pharos-gasguard ui --port 4353
```

---

## Deployed Atlantic Testnet Contracts (`Chain ID 688689`)

| Contract | Address | Explorer |
| --- | --- | --- |
| `SponsorRegistry` (Official) | `0x6971878D08a820dCd2ac83a879752788aDE4F6C5` | [View](https://atlantic.pharosscan.xyz/address/0x6971878D08a820dCd2ac83a879752788aDE4F6C5) |
| `WarmupSponsor` (`FaucetSponsor`) | `0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356` | [View](https://atlantic.pharosscan.xyz/address/0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356) |
| `CoreSponsor` (`TargetedSponsor`) | `0x78e4F60a08118F57b63f063bAC296cC38a4adA66` | [View](https://atlantic.pharosscan.xyz/address/0x78e4F60a08118F57b63f063bAC296cC38a4adA66) |
| `ReferenceCounter` (Deployed) | `0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78` | [View](https://atlantic.pharosscan.xyz/address/0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78) |
| `GasGuardSponsor` (Deployed) | `0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e` | [View](https://atlantic.pharosscan.xyz/address/0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e) |

See [SUBMISSION_PROOF.md](SUBMISSION_PROOF.md) for all confirmed Atlantic TX hashes, protocol precedence experiments, and archive balance/vault deltas.

## License

MIT
