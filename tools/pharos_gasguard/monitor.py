"""Live SponsorRegistry pool monitor and depletion/water-level analyzer."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List

from eth_utils import to_checksum_address

from .constants import DEFAULT_WATER_LEVEL_G, SPONSOR_REGISTRY_ADDRESS
from .preflight import compute_water_level
from .rpc import PharosRpc


@dataclass
class SponsorPoolSnapshot:
    block_number: int
    base_fee_wei: int
    sponsor: str
    registry: str
    locked_balance_wei: int
    locked_balance_phrs: float
    pending_withdrawal_wei: int
    assumed_max_gas_price_wei: int
    water_level_wei: int
    water_level_phrs: float
    headroom_wei: int
    headroom_phrs: float
    est_txs_before_water_level: int
    status: str  # HEALTHY | WARNING_LOW_HEADROOM | CRITICAL_BELOW_WATER_LEVEL | PAUSED | PENDING_WITHDRAWAL

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def snapshot_sponsor(
    rpc: PharosRpc,
    sponsor_address: str,
    assumed_max_gas_price_gwei: float = 20.0,
    typical_tx_gas: int = 120_000,
    water_level_g: int = DEFAULT_WATER_LEVEL_G,
    registry_address: str = SPONSOR_REGISTRY_ADDRESS,
) -> SponsorPoolSnapshot:
    blk = rpc.get_block("latest")
    blk_num = int(blk["number"], 16)
    base_fee = int(blk.get("baseFeePerGas", "0x3b9aca00"), 16)
    cfg = rpc.read_chain_config()
    max_block_txs = int(cfg.get("consensus.max_block_txs_size", "1000"))

    reg = rpc.read_registry_state(sponsor_address, registry_address)
    locked = reg["locked_balance_wei"]
    pending_w = reg["withdraw_pending_amount_wei"]
    cap_wei = int(assumed_max_gas_price_gwei * 1e9)
    water = compute_water_level(max_block_txs, water_level_g, cap_wei)
    headroom = locked - water

    cost_per_tx = max(1, typical_tx_gas * base_fee)
    est_txs = max(0, headroom // cost_per_tx) if headroom > 0 else 0

    if reg["paused"]:
        status = "PAUSED"
    elif pending_w > 0:
        status = "PENDING_WITHDRAWAL"
    elif locked < water:
        status = "CRITICAL_BELOW_WATER_LEVEL"
    elif headroom < water * 0.1:
        status = "WARNING_LOW_HEADROOM"
    else:
        status = "HEALTHY"

    return SponsorPoolSnapshot(
        block_number=blk_num,
        base_fee_wei=base_fee,
        sponsor=to_checksum_address(sponsor_address),
        registry=to_checksum_address(registry_address),
        locked_balance_wei=locked,
        locked_balance_phrs=locked / 1e18,
        pending_withdrawal_wei=pending_w,
        assumed_max_gas_price_wei=cap_wei,
        water_level_wei=water,
        water_level_phrs=water / 1e18,
        headroom_wei=headroom,
        headroom_phrs=headroom / 1e18,
        est_txs_before_water_level=int(est_txs),
        status=status,
    )


def monitor_pools(
    rpc: PharosRpc,
    sponsors: List[tuple[str, float]],
    typical_tx_gas: int = 120_000,
) -> List[SponsorPoolSnapshot]:
    return [snapshot_sponsor(rpc, addr, max_gwei, typical_tx_gas) for addr, max_gwei in sponsors]
