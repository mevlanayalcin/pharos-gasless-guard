# Submission Proof — Pharos Atlantic Testnet (`Chain ID 688689`, Baseline `v18.0`)

## 1. Deployed & Official Contracts

- **SponsorRegistry:** `0x6971878D08a820dCd2ac83a879752788aDE4F6C5`
- **WarmupSponsor (`FaucetSponsor`):** `0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356`
- **CoreSponsor (`TargetedSponsor`):** `0x78e4F60a08118F57b63f063bAC296cC38a4adA66`
- **ReferenceCounter (Self-Deployed):** [`0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78`](https://atlantic.pharosscan.xyz/address/0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78) — Deploy TX [`0x29803e7997b8f8c156dee097bdfa603c84d4c346133f13b82d4a6e630b95fdff`](https://atlantic.pharosscan.xyz/tx/0x29803e7997b8f8c156dee097bdfa603c84d4c346133f13b82d4a6e630b95fdff)
- **GasGuardSponsor (Self-Deployed):** [`0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e`](https://atlantic.pharosscan.xyz/address/0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e) — Deploy TX [`0xfa282ca8122c0955dfeff70f42b2a7265c22af6aaa8cc9aa4f06f9e4529ee59d`](https://atlantic.pharosscan.xyz/tx/0xfa282ca8122c0955dfeff70f42b2a7265c22af6aaa8cc9aa4f06f9e4529ee59d)

> Note on Assigned Address Pack: Registered under `Receive address pack from Pharos`; awaiting Pharos's official A/B/C address pack release. All boundary proofs below were executed live on Atlantic Testnet using activated test accounts (`SELF_A`, `SELF_B`, `SELF_C`) against `WarmupSponsor`, `CoreSponsor`, `ReferenceCounter`, and `GasGuardSponsor`, and the same CLI is ready to run against assigned A/B/C accounts as soon as issued.

---

## 2. Initial Account & Quota Snapshot (Block `#34120921`)

| Role | Address | Initial Balance (wei) | Initial Nonce | Warmup Allowance (wei) |
| --- | --- | ---: | :---: | ---: |
| `SELF_A` (Authorized) | `0x524d286B9891B2d0f1Db1ad95A4Ad47AA53ea685` | 4,945,806,000,000,000 | 3 | 9,900,000,000,000,000 |
| `SELF_B` (Control) | `0xb15e44a47d589c39279c9fE76d82F67cc4f08a24` | 4,979,000,000,000,000 | 1 | 10,000,000,000,000,000 |
| `SELF_C` (Zero Quota) | `0xB1388DE84F2E603d532d312B9396E05f7533169A` | 2,000,000,000,000,000 | 0 | 10,000,000,000,000,000 |

### Live `pharos-gasguard monitor` Snapshot

| Sponsor | Block | Locked Balance (PHRS) | Water Level `W` (PHRS) | Headroom (PHRS) | Est. TXs Remaining | Status |
| --- | :---: | ---: | ---: | ---: | ---: | --- |
| `WarmupSponsor` (`20 Gwei`) | 34120926 | 999.999041 | 400.00 | 599.999041 | 4,999,992 | **HEALTHY** |
| `CoreSponsor` (`20 Gwei`) | 34120928 | 999.999964 | 400.00 | 599.999964 | 4,999,999 | **HEALTHY** |
| `GasGuardSponsor` (`1 Gwei`) | 34120930 | 0.005000 | 20.00 | -19.995000 | 0 | **CRITICAL_BELOW_WATER_LEVEL** |

---

## 3. Confirmed On-Chain Fee-Attribution & Boundary Ledger

Generated directly by `pharos-gasguard reconcile --markdown` using historical archive state (`blockNumber - 1` vs `blockNumber`) on Atlantic Testnet:

| TX Hash | Type | Block | Status | Outcome | Sender Δ (wei) | Vault Δ (wei) | Fee Charged (PHRS) | Fee Bearer |
| --- | :---: | :---: | :---: | --- | ---: | ---: | ---: | --- |
| [`0x813bda4b...b0f7ed`](https://atlantic.pharosscan.xyz/tx/0x813bda4bf0737553c436875ec516deb7222915f140ec704046bc3e3fcdb0f7ed) | `0x53` | 34120756 | 1 | `SPONSORED_SUCCESS` | 0 | -58,800,000,000,000 | 0.00005880 | **SPONSOR_VAULT** |
| [`0x9a61e9fa...ca0b84`](https://atlantic.pharosscan.xyz/tx/0x9a61e9fa3b00f6e89546706ab631bf32a910d1bfe7169aecc30eb982faca0b84) | `0x53` | 34120766 | 0 | `SPONSOR_REJECTED_ON_CHAIN` | -33,194,000,000,000 | 0 | 0.00003319 | **SENDER_EOA** |
| [`0xa6fb7375...377891`](https://atlantic.pharosscan.xyz/tx/0xa6fb7375645e50c1d3bc0437b26fdd29d8afec5200ef75941f54c436fb377891) | `0x53` | 34120952 | 1 | `SPONSORED_SUCCESS` | 0 | -89,317,000,000,000 | 0.00008932 | **SPONSOR_VAULT** |
| [`0x07304dd7...e8bd1c`](https://atlantic.pharosscan.xyz/tx/0x07304dd7abe8dfb0b9d4bf2335d860418a2c06e9a2eb1999360f5df1fce8bd1c) | `0x53` | 34120963 | 0 | `SPONSORED_APP_REVERT` | 0 | -42,553,000,000,000 | 0.00004255 | **SPONSOR_VAULT** |
| [`0x1141643b...c73d82`](https://atlantic.pharosscan.xyz/tx/0x1141643b8081a0bb98eaa799f86829112d3be6aed647ff7b719210b508c73d82) | `0x02` | 34120970 | 1 | `SELF_PAID_SUCCESS` | -22,687,000,000,000 | n/a | 0.00002269 | **SENDER_EOA** |
| [`0x00d66f07...bdfe10`](https://atlantic.pharosscan.xyz/tx/0x00d66f07350d4d5602e7e0e543ba817ffb454c4d399ff7804712fae5c5bdfe10) | `0x53` | 34120980 | 0 | `SPONSOR_REJECTED_ON_CHAIN` | -33,340,000,000,000 | 0 | 0.00003334 | **SENDER_EOA** |
| [`0x0bf39fc6...2264bc`](https://atlantic.pharosscan.xyz/tx/0x0bf39fc6dbf940524d3140ff92251b9d88e70e2d7e5408a5cee83cd1152264bc) | `0x53` | 34120990 | 1 | `SPONSORED_SUCCESS` | 0 | -88,952,000,000,000 | 0.00008895 | **SPONSOR_VAULT** |

### Key Protocol & Fee-Attribution Findings (Verified On-Chain)

1. **Valid Sponsored `0x53` (`SPONSORED_SUCCESS`):**
   - `SELF_A` executed `ReferenceCounter.execute(42)` (`0xa6fb7375...`) and `SELF_B` executed the mandatory control TX `ReferenceCounter.execute(7)` (`0x0bf39fc6...`) via `WarmupSponsor`.
   - Both senders experienced **`0 wei` EOA balance change**, while `SponsorRegistry.lockedBalanceOf(WarmupSponsor)` decreased by the exact `gasUsed * effectiveGasPrice` (`89,317,000,000,000 wei` and `88,952,000,000,000 wei`), and `ReferenceCounter` counters incremented cleanly (`countOf(SELF_A) == 1`, `countOf(SELF_B) == 1`).
2. **Application-Level Revert (`SPONSORED_APP_REVERT`):**
   - Before broadcast, `pharos-gasguard preflight` warned `WARN_REVERT_QUOTA_RISK` (`ZeroValueNotAllowed()`).
   - When forced on-chain (`0x07304dd7...`, `ReferenceCounter.execute(0)`), the transaction reverted (`status = 0`), **`SELF_A` paid `0 wei`**, **`WarmupSponsor` vault still paid `-42,553,000,000,000 wei`**, and `WarmupSponsor.allowanceOf(SELF_A)` still decreased by `-200,000,000,000,000 wei` (`gasLimit * maxFeePerGas`).
3. **Rejected `0x53` Included On-Chain (`SPONSOR_REJECTED_ON_CHAIN`):**
   - `SELF_A` (`0x9a61e9fa...`) and `SELF_C` (`0x00d66f07...`) submitted `0x53` calls with `payer = CoreSponsor` for an unlisted target; preflight blocked both (`willPay returned false`).
   - When broadcast, Atlantic `v18.0` included both with `status = 0` and populated `receipt.payer = CoreSponsor`, **yet billed the sender EOAs** (`-33,194,000,000,000 wei` and `-33,340,000,000,000 wei`), leaving `CoreSponsor` vault delta at **`0 wei`**. Archive balance/vault delta reconciliation avoids misattributing these fees.
4. **Self-Paid Direct `0x02` Comparison (`SELF_PAID_SUCCESS`):**
   - `SELF_A` called `GasGuardSponsor.directSelfPaidPing()` via EIP-1559 (`0x1141643b...`, `status = 1`), paying `-22,687,000,000,000 wei` directly from its own EOA balance.
5. **Water-Level Protection (`TX_SPONSOR_BELOW_WATER_LEVEL`):**
   - Preflight predicted `BLOCK: BELOW_WATER_LEVEL` for `GasGuardSponsor` (`0.005 PHRS < 20.0 PHRS` at `M = 1000, G = 20,000,000, P = 1 Gwei`), matching the live RPC rejection `errcode: 164, errmsg: errcode: 164, errmsg: TX_SPONSOR_BELOW_WATER_LEVEL` with zero fee charged.
6. **Live On-Chain `GasGuardSponsor.simulateWillPay` Boundary Isolation:**
   - `SELF_B` (quota `= 5`) replaying `SELF_A`'s EIP-712 voucher in `payerData`: `willing = False` (`InvalidVoucherSigner`)
   - `SELF_C` (quota `= 0`) replaying `SELF_A`'s voucher: `willing = False` (`NoQuota`)
   - `SELF_A` calling disallowed `forbiddenAction(1)`: `willing = False` (`TargetOrSelectorNotAllowed`)
   - `SELF_A` sending `value = 1 wei`: `willing = False` (`ValueExceedsPolicy`)
   - `SELF_A` setting `gasLimit = 300,001`: `willing = False` (`GasLimitExceedsPolicy`)
   - `SELF_A` valid `execute(42)` with `SELF_A`'s EIP-712 voucher: `willing = True` (`Ok`)
7. **Account B Legitimate Control:**
   - Account B (`SELF_B`) executed clean valid `0x53` control TX [`0x0bf39fc6...2264bc`](https://atlantic.pharosscan.xyz/tx/0x0bf39fc6dbf940524d3140ff92251b9d88e70e2d7e5408a5cee83cd1152264bc) (`status = 1`, `sender_delta = 0 wei`), confirming `SELF_B` remained completely unaffected by `SELF_A` and `SELF_C` boundary tests.
