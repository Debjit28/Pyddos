"""Short-lived in-memory cache so N browsers cause 1 upstream request per window."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from config import get_settings
from models.schemas import TrendSummary
from services.cloudflare import fetch_attack_layer3_summary, fetch_traffic_trends

settings = get_settings()
_cache: dict[str, tuple[datetime, object]] = {}
_lock = asyncio.Lock()


async def cached_http_trends(period: str, client: httpx.AsyncClient) -> TrendSummary:
    key = f"trends:{period}"
    async with _lock:
        entry = _cache.get(key)
        if entry and entry[0] > datetime.now(timezone.utc) and not entry[1].stale:
            return entry[1]
    result = await fetch_traffic_trends(period, client)
    async with _lock:
        ttl = timedelta(seconds=max(settings.TRENDS_POLL_INTERVAL, 60))
        _cache[key] = (datetime.now(timezone.utc) + ttl, result)
    return result


async def cached_layer3_summary(client: httpx.AsyncClient) -> dict[str, float]:
    key = "layer3"
    async with _lock:
        entry = _cache.get(key)
        if entry and entry[0] > datetime.now(timezone.utc):
            return entry[1]
    result = await fetch_attack_layer3_summary(client)
    async with _lock:
        ttl = timedelta(seconds=max(settings.TRENDS_POLL_INTERVAL, 60))
        _cache[key] = (datetime.now(timezone.utc) + ttl, result)
    return result
