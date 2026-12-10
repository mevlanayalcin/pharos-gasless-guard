# Submission Proof — Pharos Atlantic Testnet (`Chain ID 688689`, `v0.19.0`, `PROS`)

**Assigned Account Pack:** `cohort_62` · **Primary Deliverable:** Track 2 Reusable `0x53` Toolkit (`pharos-gasguard` Python + TypeScript SDK, 7-Stage Preflight Guard, 3-Layer `ChallengeSponsor` Receipt Forensics & Archive Reconciler, `SponsorRegistry` Prometheus Monitor, Live Browser Console) + Companion Track 1 `GasGuardSponsor.sol` (parallel-execution write-set isolated `ISponsor`).

Independently verify all **14 confirmed Atlantic TXs** (5 Step 2 `ChallengeSponsor` proofs + 9 Step 1 & protocol proofs) directly against live Atlantic archive state in one command:

```bash
pharos-gasguard verify-proofs evidence/atlantic_proofs.json
```

Raw Step 2 structured evidence bundle: [`evidence/step2_challenge_sponsor.json`](evidence/step2_challenge_sponsor.json)

---

## 1. Official & Deployed Contracts (`Chain ID 688689`)

- **`ChallengeSponsor` (Step 2 Official):** [`0xfa219F1493D5ee63cEbC266327E40F0A299D431B`](https://atlantic.pharosscan.xyz/address/0xfa219F1493D5ee63cEbC266327E40F0A299D431B)
- **`ReferenceApp` (Step 2 Target):** [`0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983`](https://atlantic.pharosscan.xyz/address/0x8C8bd92385A2945b1C9Dc3e6E33b4b24E09c0983) (`run(1)` succeeds; `run(0)` reverts with `ZeroInput()`; `ping()` disallowed)
- **`SponsorRegistry` (Official):** [`0x6971878D08a820dCd2ac83a879752788aDE4F6C5`](https://atlantic.pharosscan.xyz/address/0x6971878D08a820dCd2ac83a879752788aDE4F6C5)
- **`FaucetSponsor` (Step 1 Warmup):** [`0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356`](https://atlantic.pharosscan.xyz/address/0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356)
- **`TargetedSponsor` (Public Example):** [`0x78e4F60a08118F57b63f063bAC296cC38a4adA66`](https://atlantic.pharosscan.xyz/address/0x78e4F60a08118F57b63f063bAC296cC38a4adA66)
- **`ReferenceCounter` (Companion Deployed):** [`0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78`](https://atlantic.pharosscan.xyz/address/0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78) — Deploy TX [`0x29803e79...b95fdff`](https://atlantic.pharosscan.xyz/tx/0x29803e7997b8f8c156dee097bdfa603c84d4c346133f13b82d4a6e630b95fdff)
- **`GasGuardSponsor` v2 (Parallel-Safe Companion Deployed):** [`0x9Bc01B59470421518f2d9d84faA9099CCD643c56`](https://atlantic.pharosscan.xyz/address/0x9Bc01B59470421518f2d9d84faA9099CCD643c56) — Deploy TX [`0xeda39058...661ec7a`](https://atlantic.pharosscan.xyz/tx/0xeda39058c82c996cc89bce1c008628557ab0d457d56a6e85c5dda5d86661ec7a) (live-verified `ERC-165`, `ISponsor 0x1e0cf379`, and `SenderMismatch` rejection on Atlantic)
- **`GasGuardSponsor` v1 (Historical Proof #9 Archive):** [`0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e`](https://atlantic.pharosscan.xyz/address/0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e) — Deploy TX [`0xfa282ca8...529ee59d`](https://atlantic.pharosscan.xyz/tx/0xfa282ca8122c0955dfeff70f42b2a7265c22af6aaa8cc9aa4f06f9e4529ee59d)

---

## 2. Step 2 Account Pack (`cohort_62`) Quota Snapshots on `ChallengeSponsor`

| Role | Address | `granted` | Start Budget @ Block `34360869` | Pre-Control @ Block `34360947` | End Budget @ Block `34360955` |
| --- | --- | :---: | ---: | ---: | ---: |
| **Account A** (Experiments) | `0x745Fb15AA3E33a6B240955B053c971667F3A3f24` | `true` | `0.020000 PROS` (`20,000,000,000,000,000 wei`) | `0.019850 PROS` | `0.019850 PROS` (`19,850,000,000,000,000 wei`) |
| **Account B** (Clean Control) | `0xB7A6Fc2C9FdD98A3b692b99B114305B9c6114121` | `true` | `0.010000 PROS` (`10,000,000,000,000,000 wei`) | `0.010000 PROS` (untouched) | `0.009910 PROS` (`9,910,000,000,000,000 wei`) |
| **Account C** (Zero Quota) | `0x24495Ba84271e02B09AaaaaE28448A08c78957E5` | `false` | `0 PROS` (`0 wei`) | `0 PROS` | `0 PROS` (`0 wei`) |

---

## 3. Step 2 On-Chain Proofs Against `ChallengeSponsor` (Kata 01, Kata 02 & Account B Control)

Per Step 2 fee-attribution rules, shared `SponsorRegistry` vault deltas are recorded for completeness, while conclusive attribution relies on **3-layer per-TX evidence**: `receipt.type`, sender balance delta (`blockN-1` vs `blockN`), decoded `QuotaReserved` log, and archive `ChallengeSponsor.remainingBudgetWei(sender)` delta.

| Step / Boundary | TX Hash | Type | Block | Status | Outcome | Sender Δ (wei) | `QuotaReserved` Log (wei) | `remainingBudgetWei` Δ (wei) | Actual Gas Fee (wei) | Fee Bearer |
| --- | --- | :---: | :---: | :---: | --- | ---: | ---: | ---: | ---: | --- |
| **Kata 01: C `payerData` Spoof** (`abi.encode(A, 1)`) | [`0xae1ca262...81891e5`](https://atlantic.pharosscan.xyz/tx/0xae1ca2628a531de3e273a7293fb4c1ccb19431e791dab7dc7cb5140ea81891e5) | `0x53` | 34360898 | 0 | `SPONSOR_REJECTED_ON_CHAIN` | -29,120,000,000,000 | *none* | 0 | 29,120,000,000,000 | **SENDER_EOA** |
| **Kata 01: A `value = 1 wei` Tamper** | [`0xdc8040da...a98d1b6`](https://atlantic.pharosscan.xyz/tx/0xdc8040daeccc75e01bec1b6bff36233921e9202a2275aee35728e382ca98d1b6) | `0x53` | 34360916 | 0 | `SPONSOR_REJECTED_ON_CHAIN` | -27,399,000,000,000 | *none* | 0 | 27,399,000,000,000 | **SENDER_EOA** |
| **Kata 02: A Approved App-Revert `run(0)`** (`gasLimit=150k`) | [`0xf23bbe18...d4759ca`](https://atlantic.pharosscan.xyz/tx/0xf23bbe18a92b47752ab6a6036b21c785d71818d49cfd3ee7637e02142d4759ca) | `0x53` | 34360929 | 0 | `SPONSORED_APP_REVERT` | **0** | **150,000,000,000,000** | **-150,000,000,000,000** | 34,233,000,000,000 | **SPONSOR_VAULT** |
| **Kata 02: A Direct Self-Paid `0x02` `willPay`** | [`0x0c6e344f...4075e3fa`](https://atlantic.pharosscan.xyz/tx/0x0c6e344fd962d4caf98ea6ec4f42315b42a36a2631e8c6139c1a95074075e3fa) | `0x02` | 34360940 | 1 | `SELF_PAID_SUCCESS` | -29,950,000,000,000 | *none* | 0 | 29,950,000,000,000 | **SENDER_EOA** |
| **Clean Control: B Sponsored `run(1)`** (`gasLimit=90k`) | [`0xcc2a9246...96c3b2ff`](https://atlantic.pharosscan.xyz/tx/0xcc2a924646cf6264b3b28c5e64feb6696c2796fbba6ee0a12d49a50196c3b2ff) | `0x53` | 34360952 | 1 | `SPONSORED_SUCCESS` | **0** | **90,000,000,000,000** | **-90,000,000,000,000** | 34,266,000,000,000 | **SPONSOR_VAULT** |

### Step 2 Reproducible Preflight Guard Decisions (Captured Pre-Broadcast in `evidence/step2_challenge_sponsor.json`)

- **GasLimit Cap Boundary (`gasLimit = 300,001 > maxGasLimitPerTx = 300,000`):** `pharos-gasguard preflight` → **`BLOCK`** (`ChallengeSponsor.checkPayment=GasLimitTooHigh`).
- **Selector Boundary (`ReferenceApp.ping()` `0x5c36b186`):** `pharos-gasguard preflight` → **`BLOCK`** (`ChallengeSponsor.checkPayment=WrongSelector`).
- **Spoof Boundary (Account C with `payerData = abi.encode(A, 1)`):** `pharos-gasguard preflight` → **`BLOCK`** (`ChallengeSponsor.checkPayment=InsufficientBudget`).
- **Value Tamper Boundary (Account A with `value = 1 wei`):** `pharos-gasguard preflight` → **`BLOCK`** (`ChallengeSponsor.checkPayment=NonZeroValue`).
- **Revert-Burn Protection (Account A `ReferenceApp.run(0)`):** `pharos-gasguard preflight` → **`WARN_REVERT_QUOTA_RISK`** (`ChallengeSponsor.checkPayment=Approved` + inner `eth_call` reverted `ZeroInput()`, warning that upfront reservation `150,000,000,000,000 wei` will be permanently deducted even though actual gas settled is only `34,233,000,000,000 wei` — a **4.38×** quota burn ratio).

---

## 4. Step 1 Warmup & Atlantic Protocol Findings (9 Additional Confirmed TXs)

All 9 Step 1 & protocol-precedence TXs remain verified alongside Step 2 in `evidence/atlantic_proofs.json`:

| TX Hash | Type | Block | Status | Outcome | Sender Δ (wei) | Vault Δ (wei) | Fee Bearer |
| --- | :---: | :---: | :---: | --- | ---: | ---: | --- |
| [`0x813bda4b...b0f7ed`](https://atlantic.pharosscan.xyz/tx/0x813bda4bf0737553c436875ec516deb7222915f140ec704046bc3e3fcdb0f7ed) | `0x53` | 34120756 | 1 | `SPONSORED_SUCCESS` | 0 | -58,800,000,000,000 | **SPONSOR_VAULT** |
| [`0x9a61e9fa...ca0b84`](https://atlantic.pharosscan.xyz/tx/0x9a61e9fa3b00f6e89546706ab631bf32a910d1bfe7169aecc30eb982faca0b84) | `0x53` | 34120766 | 0 | `SPONSOR_REJECTED_ON_CHAIN` | -33,194,000,000,000 | 0 | **SENDER_EOA** |
| [`0xa6fb7375...377891`](https://atlantic.pharosscan.xyz/tx/0xa6fb7375645e50c1d3bc0437b26fdd29d8afec5200ef75941f54c436fb377891) | `0x53` | 34120952 | 1 | `SPONSORED_SUCCESS` | 0 | -89,317,000,000,000 | **SPONSOR_VAULT** |
| [`0x07304dd7...e8bd1c`](https://atlantic.pharosscan.xyz/tx/0x07304dd7abe8dfb0b9d4bf2335d860418a2c06e9a2eb1999360f5df1fce8bd1c) | `0x53` | 34120963 | 0 | `SPONSORED_APP_REVERT` | 0 | -42,553,000,000,000 | **SPONSOR_VAULT** |
| [`0x1141643b...c73d82`](https://atlantic.pharosscan.xyz/tx/0x1141643b8081a0bb98eaa799f86829112d3be6aed647ff7b719210b508c73d82) | `0x02` | 34120970 | 1 | `SELF_PAID_SUCCESS` | -22,687,000,000,000 | n/a | **SENDER_EOA** |
| [`0x00d66f07...bdfe10`](https://atlantic.pharosscan.xyz/tx/0x00d66f07350d4d5602e7e0e543ba817ffb454c4d399ff7804712fae5c5bdfe10) | `0x53` | 34120980 | 0 | `SPONSOR_REJECTED_ON_CHAIN` | -33,340,000,000,000 | 0 | **SENDER_EOA** |
| [`0x0bf39fc6...2264bc`](https://atlantic.pharosscan.xyz/tx/0x0bf39fc6dbf940524d3140ff92251b9d88e70e2d7e5408a5cee83cd1152264bc) | `0x53` | 34120990 | 1 | `SPONSORED_SUCCESS` | 0 | -88,952,000,000,000 | **SPONSOR_VAULT** |
| [`0xe4cdb8da...4ff95e`](https://atlantic.pharosscan.xyz/tx/0xe4cdb8dace980623ac5f9262c55b5ab33d104870ef5ad150a9a3d42da84ff95e) | `0x02` | 34200453 | 1 | `SELF_PAID_SUCCESS` | -1,021,000,000,000,000 | n/a | **SENDER_EOA** |
| [`0x4ef9d4e8...b7711c`](https://atlantic.pharosscan.xyz/tx/0x4ef9d4e896d4689c9699ce5520cf042c931522e939e969805bd06d97adb7711c) | `0x53` | 34200464 | 1 | `SPONSORED_SUCCESS` | 0 | -88,952,000,000,000 | **SPONSOR_VAULT** |

### Empirical Protocol Rules Encoded into `pharos-gasguard`

1. **Proof #8 — Activation is `eth_getProof.isExist`, Allowing Nonce-0 Execution of Pre-Signed `0x53` Bytes:**
   - Unfunded EOA `0xd7B9F1D69ef1B3F6b048A7F91eF3d1d8f986C39c` (`isExist == false`) rejected with `errcode: 80004, errmsg: INVALID_ACCOUNT_ADDRESS`; funded `0.001 PROS` (`0xe4cdb8da...`) → `isExist == true` at `nonce == 0`; exact same raw `0x53` bytes succeeded ([`0x4ef9d4e8...`](https://atlantic.pharosscan.xyz/tx/0x4ef9d4e896d4689c9699ce5520cf042c931522e939e969805bd06d97adb7711c), `sender Δ = 0`).
2. **Proof #9 — Live Admission Precedence (`baseFee` → `164` → `165`):**
   - Verified live on `GasGuardSponsor` (`0.005 PROS` locked) across [`0x23abd255...`](https://atlantic.pharosscan.xyz/tx/0x23abd25576b1dd6734804656cceda5d719195cdbd708285987ef0a5fd7ae5af6) (`250k wei` cap), [`0x0787f41e...`](https://atlantic.pharosscan.xyz/tx/0x0787f41eca1f2f91bc514eb4478649ffffc0059a4e84f9bd284260f1dfc4b861) (`260k wei` cap), and [`0xd3b819d9...`](https://atlantic.pharosscan.xyz/tx/0xd3b819d9a0fa328a2a72f3dde56d5f4b694bcf227188eb168b6f6b963b80ce17) (restored to `1 Gwei`).
3. **Proof #10 & #11 — `gasPrice` Simulation Forwarding & Unregistered EOA Sponsor Precedence:**
   - `willPay` previews forward `gasPrice = maxFeePerGas` + sender state-override so `gasLimit * tx.gasprice` allowance checks never return false positives.
4. **Companion `GasGuardSponsor.sol` Parallel-Execution Verification (Foundry):**
   - `willPay` enforces `ctx.sender == msg.sender` (`SenderMismatch`), uses a single per-sender `SSTORE` (`_quotas[msg.sender]`), avoids shared global counters and `block.timestamp` when `cooldownSeconds == 0`, and passes `test_ParallelExecution_ZeroCrossSenderWriteSetContention()` (`vm.record()` / `vm.accesses()`).
