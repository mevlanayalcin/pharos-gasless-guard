# Submission Proof — Pharos Atlantic Testnet (`Chain ID 688689`, Baseline `v18.0`)

Independently verify all 9 confirmed Atlantic TXs below from chain archive state in one command:

```bash
pharos-gasguard verify-proofs evidence/atlantic_proofs.json
```

---

## 1. Deployed & Official Contracts

- **SponsorRegistry:** `0x6971878D08a820dCd2ac83a879752788aDE4F6C5`
- **WarmupSponsor (`FaucetSponsor`):** `0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356`
- **CoreSponsor (`TargetedSponsor`):** `0x78e4F60a08118F57b63f063bAC296cC38a4adA66`
- **ReferenceCounter (Self-Deployed):** [`0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78`](https://atlantic.pharosscan.xyz/address/0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78) — Deploy TX [`0x29803e7997b8f8c156dee097bdfa603c84d4c346133f13b82d4a6e630b95fdff`](https://atlantic.pharosscan.xyz/tx/0x29803e7997b8f8c156dee097bdfa603c84d4c346133f13b82d4a6e630b95fdff)
- **GasGuardSponsor (Self-Deployed):** [`0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e`](https://atlantic.pharosscan.xyz/address/0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e) — Deploy TX [`0xfa282ca8122c0955dfeff70f42b2a7265c22af6aaa8cc9aa4f06f9e4529ee59d`](https://atlantic.pharosscan.xyz/tx/0xfa282ca8122c0955dfeff70f42b2a7265c22af6aaa8cc9aa4f06f9e4529ee59d)

> Registered under `Receive address pack from Pharos`; awaiting official Pharos A/B/C pack release. All on-chain proofs below run on Atlantic Testnet against `WarmupSponsor`, `CoreSponsor`, `ReferenceCounter`, and `GasGuardSponsor`.

---

## 2. Account & Vault Snapshots

| Role | Address | Initial Balance (wei) | Initial Nonce | Warmup Allowance (wei) |
| --- | --- | ---: | :---: | ---: |
| `SELF_A` (Authorized) | `0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685` | 4,945,806,000,000,000 | 3 | 9,900,000,000,000,000 |
| `SELF_B` (Control) | `0xb15e44a47d589c39279c9fE76d82F67cc4f08a24` | 4,979,000,000,000,000 | 1 | 10,000,000,000,000,000 |
| `SELF_C` (Zero Quota) | `0xB1388DE84F2E603d532d312B9396E05f7533169A` | 2,000,000,000,000,000 | 0 | 10,000,000,000,000,000 |
| `FRESH_ACT` (Proof #8) | `0xd7B9F1D69ef1B3F6b048A7F91eF3d1d8f986C39c` | 0 → 1,000,000,000,000,000 | 0 → 1 | 10,000,000,000,000,000 |

---

## 3. Confirmed On-Chain Fee-Attribution & Activation Ledger

Verified by `pharos-gasguard verify-proofs evidence/atlantic_proofs.json` (`blockNumber - 1` vs `blockNumber` archive queries):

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

---

## 4. Empirical Protocol & Boundary Findings (Reproducible Live)

1. **Proof #8 — Activation is `eth_getProof.isExist`, Allowing Nonce-0 Execution of Pre-Signed Raw Bytes:**
   - Unfunded throwaway EOA `0xd7B9F1D69ef1B3F6b048A7F91eF3d1d8f986C39c` (`eth_getProof.isExist == false`): signed `0x53` bytes at `nonce = 0` refused with `errcode: 80004, errmsg: INVALID_ACCOUNT_ADDRESS`.
   - Funded `0.001 PHRS` (`0xe4cdb8da...`) → `isExist == true` while `nonce == 0`.
   - Broadcast the **exact same signed `0x53` bytes** → succeeded on-chain ([`0x4ef9d4e8...`](https://atlantic.pharosscan.xyz/tx/0x4ef9d4e896d4689c9699ce5520cf042c931522e939e969805bd06d97adb7711c)), `status = 1`, `sender Δ = 0`, `vault Δ = -88,952,000,000,000 wei`.
2. **Proof #9 — Live Admission Precedence on `GasGuardSponsor` (`0.005 PHRS` Locked):**
   - Configured `setRegistryMaxGasPrice(250_000)` via [`0x23abd255...`](https://atlantic.pharosscan.xyz/tx/0x23abd25576b1dd6734804656cceda5d719195cdbd708285987ef0a5fd7ae5af6) (`W = 1000 * 20,000,000 * 250,000 = 0.005 PHRS == lockedBalance`):
     - `tx.maxFeePerGas = 250,000 wei` (< 1 Gwei base fee) → `-32602 INVALID_PARAMS: effective gas price less than base fee`.
     - `tx.maxFeePerGas = 1 Gwei` (> `250,000 wei`) → `-32600 errcode: 165, errmsg: TX_SPONSOR_GASPRICE_TOO_HIGH`.
   - Raised `setRegistryMaxGasPrice(260_000)` via [`0x0787f41e...`](https://atlantic.pharosscan.xyz/tx/0x0787f41eca1f2f91bc514eb4478649ffffc0059a4e84f9bd284260f1dfc4b861) (`W = 0.0052 PHRS > 0.005 PHRS` locked), re-sent `tx.maxFeePerGas = 1 Gwei` (> `260,000 wei`) → `-32600 errcode: 164, errmsg: TX_SPONSOR_BELOW_WATER_LEVEL` (confirming `baseFee → 164 → 165` ordering).
   - Restored `GasGuardSponsor` back to `1 Gwei` via [`0xd3b819d9...`](https://atlantic.pharosscan.xyz/tx/0xd3b819d9a0fa328a2a72f3dde56d5f4b694bcf227188eb168b6f6b963b80ce17).
3. **Proof #10 & #11 — Fee Simulation & EOA Sponsor Admission:**
   - `WarmupSponsor.willPay` with `gasLimit = 15,000,000` (`0.015 PHRS > 0.01 PHRS` allowance) returned `false`, blocked cleanly by `pharos-gasguard preflight` (`gasPrice = maxFeePerGas` + sender state override).
   - Dual-signed EOA-sponsored `0x53` using unregistered `DEPLOYER` (`locked = 0`, `maxGasPriceOf = 0`) hit `errcode: 165, TX_SPONSOR_GASPRICE_TOO_HIGH` (because `W = M * G * 0 = 0`, passing `164` before rejecting on `1 Gwei > 0`).
4. **Live `GasGuardSponsor.simulateWillPay` Boundary Isolation + Account B Control:**
   - All 6 policy vectors (`InvalidVoucherSigner`, `NoQuota`, `TargetOrSelectorNotAllowed`, `ValueExceedsPolicy`, `GasLimitExceedsPolicy`, `Ok`) verified against live Atlantic RPC; `SELF_B` executed clean control TX [`0x0bf39fc6...`](https://atlantic.pharosscan.xyz/tx/0x0bf39fc6dbf940524d3140ff92251b9d88e70e2d7e5408a5cee83cd1152264bc) untouched by `SELF_A` or `SELF_C`.
