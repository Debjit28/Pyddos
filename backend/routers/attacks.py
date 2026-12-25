import asyncio
import logging

from fastapi import APIRouter, HTTPException, Query, Request

from models.schemas import AttackArc, AttackStats, RefreshResult
from services.abuseipdb import build_attack_events, fetch_blacklisted_ips
from services.store import get_attack_stats, get_recent_arcs, ingest_attack_events
from services.websocket_manager import manager

logger = logging.getLogger(__name__)
router = APIRouter()

_refresh_lock = asyncio.Lock()
_last_refresh: float = 0.0
REFRESH_COOLDOWN_S = 30.0


@router.get("/arcs", response_model=list[AttackArc])
async def get_arcs(limit: int = Query(default=50, ge=1, le=200)):
    return get_recent_arcs(limit)


@router.get("/stats", response_model=AttackStats)
async def get_stats():
    return get_attack_stats()


@router.post("/refresh", response_model=RefreshResult)
async def refresh_attacks(request: Request):
    global _last_refresh
    loop = asyncio.get_running_loop()
    now = loop.time()
    if _refresh_lock.locked() or now - _last_refresh < REFRESH_COOLDOWN_S:
        raise HTTPException(status_code=429, detail="Refresh cooldown active")

    async with _refresh_lock:
        _last_refresh = loop.time()
        client = request.app.state.http_client
        raw_ips = await fetch_blacklisted_ips(client)
        events = await build_attack_events(raw_ips, client)
        new_arcs = ingest_attack_events(events)
        for arc in new_arcs:
            await manager.broadcast(
                {"type": "new_arc", "data": arc.model_dump(mode="json")}
            )
        await manager.broadcast(
            {
                "type": "stats_refresh",
                "data": get_attack_stats().model_dump(mode="json"),
            }
        )
        return {
            "fetched": len(raw_ips),
            "geolocated": len(events),
            "new_arcs": len(new_arcs),
        }
