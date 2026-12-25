import asyncio
import logging

import httpx

from config import Settings, get_settings
from services.abuseipdb import build_attack_events, fetch_blacklisted_ips
from services.cloudflare_stream import fetch_snapshot, snapshot_to_arcs
from services.store import (
    get_all_arcs,
    get_attack_stats,
    ingest_attack_events,
    prune_expired,
    set_last_radar_update,
    upsert_radar_arcs,
)
from services.websocket_manager import manager

logger = logging.getLogger(__name__)
settings = get_settings()
_tasks: list[asyncio.Task] = []


async def _broadcast_stats():
    await manager.broadcast(
        {
            "type": "stats_refresh",
            "data": get_attack_stats().model_dump(mode="json"),
        }
    )


async def poll_radar(client: httpx.AsyncClient, cfg: Settings):
    """Diff Cloudflare Radar snapshots and stream changed country corridors."""
    logger.info("Cloudflare Radar poller started (window=%s)", cfg.CLOUDFLARE_TOP_WINDOW)
    last_updated_seen = None
    warned_unconfigured = False

    if cfg.USE_MOCK_DATA:
        logger.info("Mock mode enabled - Radar polling skipped")
        while True:
            await asyncio.sleep(cfg.CLOUDFLARE_TOP_POLL_INTERVAL)

    while True:
        try:
            expired = prune_expired()
            if expired:
                await manager.broadcast({"type": "arc_expire", "data": {"ids": expired}})

            snapshot = await fetch_snapshot(client, cfg)
            if not snapshot.configured:
                if not warned_unconfigured:
                    logger.info("CLOUDFLARE_API_TOKEN not set - Radar stream inactive")
                    warned_unconfigured = True
            else:
                warned_unconfigured = False
                has_radar_arcs = any(a.source == "cloudflare_radar" for a in get_all_arcs())
                fresh = (
                    snapshot.last_updated is not None
                    and snapshot.last_updated != last_updated_seen
                )
                if fresh or expired or not has_radar_arcs:
                    last_updated_seen = snapshot.last_updated
                    arcs = snapshot_to_arcs(snapshot, cfg.ARC_TTL_SECONDS)
                    changed = upsert_radar_arcs(arcs)
                    set_last_radar_update(snapshot.last_updated)
                    for arc in changed:
                        await manager.broadcast(
                            {
                                "type": "arc_update",
                                "data": arc.model_dump(mode="json"),
                            }
                        )
                    await _broadcast_stats()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Radar poll error: %s", exc)

        await asyncio.sleep(cfg.CLOUDFLARE_TOP_POLL_INTERVAL)


async def poll_attacks(client: httpx.AsyncClient, cfg: Settings):
    """Secondary source: AbuseIPDB blacklist IP reputation arcs."""
    logger.info("AbuseIPDB poller started")
    while True:
        try:
            raw_ips = await fetch_blacklisted_ips(client)
            events = await build_attack_events(raw_ips, client)
            new_arcs = ingest_attack_events(events)
            logger.info(
                "AbuseIPDB pipeline: fetched=%s geolocated=%s new_arcs=%s",
                len(raw_ips),
                len(events),
                len(new_arcs),
            )
            for arc in new_arcs:
                await manager.broadcast(
                    {"type": "new_arc", "data": arc.model_dump(mode="json")}
                )
            await _broadcast_stats()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("AbuseIPDB poll error: %s", exc)

        await asyncio.sleep(cfg.ATTACK_POLL_INTERVAL)


async def start_scheduler(client: httpx.AsyncClient):
    global _tasks
    cfg = get_settings()
    _tasks = [asyncio.create_task(poll_radar(client, cfg))]
    if cfg.ENABLE_ABUSEIPDB:
        _tasks.append(asyncio.create_task(poll_attacks(client, cfg)))
    logger.info("Scheduler started with %s pollers", len(_tasks))


async def stop_scheduler():
    global _tasks
    for task in _tasks:
        task.cancel()
    if _tasks:
        await asyncio.gather(*_tasks, return_exceptions=True)
    _tasks = []
    logger.info("Scheduler stopped")
