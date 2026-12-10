# pharos-gasless-guard

**Dual Python + TypeScript `0x53` Sponsored Transaction Toolkit, 7-Stage Protocol-Exact Preflight Guard, `SponsorRegistry` Prometheus Monitor, 3-Layer `ChallengeSponsor` Archive Fee-Attribution Reconciler, Parallel-Safe Companion `GasGuardSponsor` Solidity Policy Contract, and Live Atlantic Browser Console**

Built for the **Build Gasless on Pharos: Developer Challenge** (Atlantic Testnet `v0.19.0`, Chain ID `688689`, token `PROS`, pack `cohort_62`).

Live Browser Console (zero build, direct Atlantic RPC): **https://mevlanayalcin.github.io/pharos-gasless-guard/**

---

## Step 2 (`ChallengeSponsor`) & Atlantic `v0.19.0` Protocol Findings Implemented Here

1. **3-Layer `ChallengeSponsor` Fee & Quota Forensics (No Shared-Vault Ambiguity):**
   - On Atlantic `v0.19.0`, both `willPay`-declined and app-reverted `0x53` transactions land on-chain with `status = 0` and `type = 0x53`.
   - `pharos-gasguard reconcile` and `verify-proofs` disambiguate them via **decoded `QuotaReserved` logs + archive `ChallengeSponsor.remainingBudgetWei(sender)` (`blockN-1` vs `blockN`) + sender balance delta**, proving on `cohort_62` that `ReferenceApp.run(0)` reserves `150,000,000,000,000 wei` upfront while settling `34,233,000,000,000 wei` (`4.38×` reservation burn, `sender Δ = 0`), whereas Account C `payerData` spoofing and Account A `value = 1 wei` tampering emit no `QuotaReserved` log, leave quotas untouched, and bill the sender EOA.
2. **Account Activation Uses `eth_getProof.isExist`, Not `nonce > 0` (`errcode 80004`):**
   - A `0x53` transaction from an account absent from state fails admission with `errcode: 80004, errmsg: INVALID_ACCOUNT_ADDRESS`.
   - Receiving `0.001 PROS` sets `eth_getProof.isExist = true` while `nonce == 0`, allowing the **exact same signed `0x53` raw bytes** to execute at `nonce = 0` (`sender Δ = 0 wei`, `vault Δ = -88,952,000,000,000 wei`).
3. **Exact Atlantic Admission Precedence (`baseFee` → `164` → `165`) & `ChallengeSponsor.checkPayment`:**
   - Block base fee (`1 Gwei`) is checked first (`-32602`), water level `W = M × G × maxGasPriceOf(payer)` (`M = 1000`, `G = 20,000,000`) second (`errcode 164`), and `maxGasPriceOf(payer)` third (`errcode 165`), followed by `ChallengeSponsor.checkPayment` / `GasGuardSponsor.simulateWillPay` / `ISponsor.willPay` and inner target `eth_call` revert-burn warnings (`WARN_REVERT_QUOTA_RISK`).
4. **Parallel-Safe Companion `GasGuardSponsor.sol`:**
   - Enforces `ctx.sender == msg.sender`, performs a single per-sender `SSTORE` (`_quotas[msg.sender]`) with zero shared global counters (verified with Foundry `vm.record()` / `vm.accesses()` in `test_ParallelExecution_ZeroCrossSenderWriteSetContention`), and avoids `block.timestamp` in standard quota mode.

---

## Repository Structure

```text
pharos-gasless-guard/
├── README.md
├── SUBMISSION_PROOF.md                 # Confirmed Step 2 (ChallengeSponsor) + Step 1 Atlantic receipts (14 TXs)
├── evidence/
│   ├── atlantic_proofs.json            # Curated 14-TX proof bundle verified by `verify-proofs`
│   └── step2_challenge_sponsor.json    # Structured Step 2 cohort_62 A/B/C kata evidence & preflight decisions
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
| `ChallengeSponsor` (Step 2 Official) | `0xfa219F1493D5ee63cEbC266327E40F0A299D431B` | [View](https://atlantic.pharosscan.xyz/address/0xfa219F1493D5ee63cEbC266327E40F0A299D431B) |
| `ReferenceApp` (Step 2 Target) | `0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983` | [View](https://atlantic.pharosscan.xyz/address/0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983) |
| `SponsorRegistry` (Official) | `0x6971878D08a820dCd2ac83a879752788aDE4F6C5` | [View](https://atlantic.pharosscan.xyz/address/0x6971878D08a820dCd2ac83a879752788aDE4F6C5) |
| `FaucetSponsor` (`WarmupSponsor`) | `0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356` | [View](https://atlantic.pharosscan.xyz/address/0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356) |
| `TargetedSponsor` (`CoreSponsor`) | `0x78e4F60a08118F57b63f063bAC296cC38a4adA66` | [View](https://atlantic.pharosscan.xyz/address/0x78e4F60a08118F57b63f063bAC296cC38a4adA66) |
| `ReferenceCounter` (Companion Deployed) | `0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78` | [View](https://atlantic.pharosscan.xyz/address/0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78) |
| `GasGuardSponsor` v2 (Parallel-Safe Deployed) | `0x9Bc01B59470421518f2d9d84faA9099CCD643c56` | [View](https://atlantic.pharosscan.xyz/address/0x9Bc01B59470421518f2d9d84faA9099CCD643c56) |
| `GasGuardSponsor` v1 (Proof #9 Precedence) | `0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e` | [View](https://atlantic.pharosscan.xyz/address/0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e) |

See [SUBMISSION_PROOF.md](SUBMISSION_PROOF.md) for all confirmed Atlantic TX hashes, protocol precedence experiments, and archive balance/vault deltas.

## License

MIT
