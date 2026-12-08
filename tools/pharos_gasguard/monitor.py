"""Live SponsorRegistry pool monitor and depletion/water-level analyzer."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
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
    assumed_max_gas_price_gwei: Optional[float] = None,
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
    onchain_cap = int(reg.get("max_gas_price_wei") or 0)
    if assumed_max_gas_price_gwei is not None:
        cap_wei = int(assumed_max_gas_price_gwei * 1e9)
    elif onchain_cap > 0:
        cap_wei = onchain_cap
    else:
        cap_wei = 20_000_000_000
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
    sponsors: List[Tuple[str, Optional[float]]],
    typical_tx_gas: int = 120_000,
) -> List[SponsorPoolSnapshot]:
    return [snapshot_sponsor(rpc, addr, max_gwei, typical_tx_gas) for addr, max_gwei in sponsors]


def format_prometheus(snapshots: List[SponsorPoolSnapshot]) -> str:
    """Render SponsorRegistry snapshots in standard Prometheus exposition text format."""
    lines = [
        "# HELP pharos_sponsor_locked_wei Locked balance in SponsorRegistry vault (wei)",
        "# TYPE pharos_sponsor_locked_wei gauge",
        "# HELP pharos_sponsor_water_level_wei Minimum water-level W = M * G * P (wei)",
        "# TYPE pharos_sponsor_water_level_wei gauge",
        "# HELP pharos_sponsor_headroom_wei Vault headroom (locked - water_level) in wei",
        "# TYPE pharos_sponsor_headroom_wei gauge",
        "# HELP pharos_sponsor_max_gas_price_wei Sponsor max gas price cap (wei)",
        "# TYPE pharos_sponsor_max_gas_price_wei gauge",
        "# HELP pharos_sponsor_pending_withdrawal_wei Pending withdrawal amount in wei",
        "# TYPE pharos_sponsor_pending_withdrawal_wei gauge",
        "# HELP pharos_sponsor_healthy 1 if HEALTHY, 0 otherwise",
        "# TYPE pharos_sponsor_healthy gauge",
    ]
    for s in snapshots:
        lbl = f'sponsor="{s.sponsor}",status="{s.status}"'
        lines.append(f"pharos_sponsor_locked_wei{{{lbl}}} {s.locked_balance_wei}")
        lines.append(f"pharos_sponsor_water_level_wei{{{lbl}}} {s.water_level_wei}")
        lines.append(f"pharos_sponsor_headroom_wei{{{lbl}}} {s.headroom_wei}")
        lines.append(f"pharos_sponsor_max_gas_price_wei{{{lbl}}} {s.assumed_max_gas_price_wei}")
        lines.append(f"pharos_sponsor_pending_withdrawal_wei{{{lbl}}} {s.pending_withdrawal_wei}")
        lines.append(f"pharos_sponsor_healthy{{{lbl}}} {1 if s.status == 'HEALTHY' else 0}")
    return "\n".join(lines) + "\n"


def serve_prometheus_and_alerts(
    rpc_url: str,
    sponsors: List[Tuple[str, Optional[float]]],
    port: int = 9108,
    interval_sec: float = 30.0,
    webhook_url: Optional[str] = None,
) -> None:
    """Expose `/metrics` + `/healthz` HTTP server and dispatch webhook alerts on status shifts."""
    state: Dict[str, Any] = {"snapshots": [], "last_status": {}, "updated_at": 0.0}
    lock = threading.Lock()

    def _refresh() -> List[SponsorPoolSnapshot]:
        rpc = PharosRpc(rpc_url)
        try:
            snaps = monitor_pools(rpc, sponsors)
        finally:
            rpc.close()
        with lock:
            state["snapshots"] = snaps
            state["updated_at"] = time.time()
            for s in snaps:
                prev = state["last_status"].get(s.sponsor)
                if prev != s.status and s.status != "HEALTHY" and webhook_url:
                    try:
                        httpx.post(webhook_url, json={"event": "sponsor_alert", "snapshot": s.to_dict()}, timeout=5.0)
                    except Exception:
                        pass
                state["last_status"][s.sponsor] = s.status
        return snaps

    _refresh()

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            with lock:
                snaps = list(state["snapshots"])
            if self.path == "/metrics":
                body = format_prometheus(snaps).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            payload = json.dumps({"snapshots": [s.to_dict() for s in snaps]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:
            return

    def _poller() -> None:
        while True:
            time.sleep(max(5.0, interval_sec))
            try:
                _refresh()
            except Exception:
                pass

    t = threading.Thread(target=_poller, daemon=True)
    t.start()
    srv = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    srv.serve_forever()
