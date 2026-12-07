# pharos-gasless-guard

**Track 2 — Preflight Guard, `0x53` SDK & `SponsorRegistry` Pool Monitor (with companion Track 1 `GasGuardSponsor` Solidity Policy Contract)**

Built for the **Build Gasless on Pharos: Developer Challenge** (Atlantic Testnet, Chain ID `688689`, baseline `v18.0`).

---

## What Problem It Solves

Building with Pharos native `0x53` sponsored transactions introduces four failure modes that standard EVM tools miss:

1. **Silent water-level lockouts (`TX_SPONSOR_BELOW_WATER_LEVEL`):** A contract sponsor passes ERC-165 probes and accepts `lockFor()`, yet every `0x53` broadcast fails with `errcode: 164` until `SponsorRegistry.lockedBalance >= M * G * maxGasPrice` (where Atlantic `ChainConfig` sets `M = 1000`, protocol `G = 20,000,000` -> `20 PHRS` minimum at `1 Gwei`).
2. **Quota burn on application-level reverts:** When `willPay()` returns `true` and the target call later reverts (`status = 0`), Pharos deducts gas from the sponsor vault **and** consumes sender quota anyway.
3. **Misleading fee attribution on rejected `0x53` receipts:** On Atlantic Testnet `v18.0`, a `0x53` transaction rejected by `willPay` can still be included on-chain (`status = 0`, `receipt.type = 0x53`, `receipt.payer != 0x0`) while charging gas to the **sender EOA** (`33,194 wei * gwei`), not the sponsor vault. Naive receipt parsers checking only `type == 0x53` or `receipt.payer` misattribute who paid.
4. **Cross-sender voucher/quota spoofing & concurrent micro-pool draining:** `GasGuardSponsor.sol` binds EIP-712 `payerData` vouchers to `ctx.sender`, isolates per-account quotas, caps gas/value/fee fields, and enforces an atomic concurrency-safe micro-pool.

---

## Repository Structure

```text
pharos-gasless-guard/
├── README.md
├── SUBMISSION_PROOF.md                 # Confirmed Atlantic Testnet TX hashes, snapshots & fee reconciliation
├── contracts/
│   ├── foundry.toml
│   ├── src/
│   │   ├── interfaces/ISponsor.sol     # Exact 8-field PaymentContext, Call, ISponsor (0x1e0cf379), IERC165
│   │   ├── interfaces/ISponsorRegistry.sol
│   │   ├── GasGuardSponsor.sol         # Reusable policy contract (allowlists, EIP-712 vouchers, micro-pool)
│   │   └── ReferenceCounter.sol        # Positive input succeeds; 0 triggers ZeroValueNotAllowed()
│   └── test/
│       ├── GasGuardSponsor.t.sol       # ERC-165 probes + Boundaries A, B, C
│       └── GasGuardInvariant.t.sol     # Stateful fuzz/invariant suite (2,048 calls)
└── tools/
    ├── pyproject.toml
    ├── pharos_gasguard/
    │   ├── constants.py                # Canonical Atlantic addresses & selectors
    │   ├── tx0x53.py                   # EIP-2718 0x53 14-field RLP encoder, signer & decoder
    │   ├── rpc.py                      # Rate-limit-aware RPC client + ChainConfig/SponsorRegistry readers
    │   ├── preflight.py                # 6-stage preflight guard & RPC error classifier
    │   ├── monitor.py                  # Live SponsorRegistry pool & water-level monitor
    │   ├── reconciler.py               # Archive-state delta reconciler (SPONSOR_VAULT vs SENDER_EOA)
    │   ├── voucher.py                  # EIP-712 voucher signer matching GasGuardSponsor.sol
    │   └── cli.py                      # `pharos-gasguard` CLI
    └── tests/
        └── test_tx0x53.py              # EIP golden vector + preflight/monitor/reconciler unit tests
```

---

## Quickstart & Exact Reproduction

### 1. Run Smart Contract Tests & Stateful Invariants (Foundry)

```bash
cd contracts
forge install foundry-rs/forge-std --no-git
forge test -vvv
```

### 2. Install Python SDK & Verify EIP Golden Vector (`0x53`)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ./tools pytest
.venv/bin/pytest -v tools/tests
.venv/bin/pharos-gasguard golden-test
```

`golden-test` verifies byte-for-byte parity with `PharosNetwork/pharos-proposal/proposals/sponsored_transaction.md` (`transaction_hash = 0xc66e09ea428485b2dbf61a7c74b39acaf302aa8670b3dd7d4f212c06709607fe`).

### 3. Monitor Live `SponsorRegistry` Pools on Atlantic Testnet

```bash
.venv/bin/pharos-gasguard monitor \
  --sponsor 0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356:20 \
  --sponsor 0x78e4F60a08118F57b63f063bAC296cC38a4adA66:20 \
  --sponsor 0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e:1
```

### 4. Run 6-Stage Preflight Guard Before Sending a `0x53` Transaction

```bash
.venv/bin/pharos-gasguard preflight \
  --sender <SENDER_ADDRESS> \
  --to 0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78 \
  --data 0xfe0d94c1000000000000000000000000000000000000000000000000000000000000002a \
  --payer 0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356
```

Verdicts:
- `ALLOW` — active account, vault above water level, `willPay` returned canonical `0x01`, inner `eth_call` succeeds, gas buffer OK.
- `WARN_REVERT_QUOTA_RISK` — sponsor `willPay` returned `true`, but inner target call reverts and would consume sponsor gas/quota if broadcast.
- `BLOCK` — failed envelope/activation, below water level, pending withdrawal, or `willPay == false`.

### 5. Reconcile Confirmed Transaction Fee Attribution

```bash
.venv/bin/pharos-gasguard reconcile --markdown \
  0x813bda4bf0737553c436875ec516deb7222915f140ec704046bc3e3fcdb0f7ed \
  0xa6fb7375645e50c1d3bc0437b26fdd29d8afec5200ef75941f54c436fb377891 \
  0x07304dd7abe8dfb0b9d4bf2335d860418a2c06e9a2eb1999360f5df1fce8bd1c \
  0x1141643b8081a0bb98eaa799f86829112d3be6aed647ff7b719210b508c73d82 \
  0x00d66f07350d4d5602e7e0e543ba817ffb454c4d399ff7804712fae5c5bdfe10 \
  0x0bf39fc6dbf940524d3140ff92251b9d88e70e2d7e5408a5cee83cd1152264bc
```

---

## Live Atlantic Testnet Contracts

| Contract | Address | Explorer |
| --- | --- | --- |
| `SponsorRegistry` (Official) | `0x6971878D08a820dCd2ac83a879752788aDE4F6C5` | [View](https://atlantic.pharosscan.xyz/address/0x6971878D08a820dCd2ac83a879752788aDE4F6C5) |
| `WarmupSponsor` (`FaucetSponsor`) | `0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356` | [View](https://atlantic.pharosscan.xyz/address/0x0873E89858D3B08da1B7Bd63a8846a12FfdB1356) |
| `CoreSponsor` (`TargetedSponsor`) | `0x78e4F60a08118F57b63f063bAC296cC38a4adA66` | [View](https://atlantic.pharosscan.xyz/address/0x78e4F60a08118F57b63f063bAC296cC38a4adA66) |
| `ReferenceCounter` (Deployed) | `0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78` | [View](https://atlantic.pharosscan.xyz/address/0xd938d44464Aa6dE4eC2A2A9bDc0eF31c6Fc25B78) |
| `GasGuardSponsor` (Deployed) | `0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e` | [View](https://atlantic.pharosscan.xyz/address/0xfdb65C6C15Fb29665A6fc8305b8e8168CFe9866e) |

See [SUBMISSION_PROOF.md](SUBMISSION_PROOF.md) for initial snapshots, confirmed boundary TX hashes, and fee-attribution reconciliation.

---

## License

MIT
