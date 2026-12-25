"""Poll Cloudflare Radar aggregated attack snapshots and turn them into live-delimited arcs.

Radar has no streaming/webhook API: every endpoint returns a top-N percentage
snapshot over a window, with `meta.lastUpdated`. We poll on a cadence, only act
when `lastUpdated` advances, and diff snapshots to emit changed country corridors.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Any

import httpx

from config import Settings
from models.schemas import AttackArc
from services.country_centroids import centroid

logger = logging.getLogger(__name__)

CF_RADAR_BASE = "https://api.cloudflare.com/client/v4/radar/attacks"

PAIR_ENDPOINTS = (
    ("L3", f"{CF_RADAR_BASE}/layer3/top/attacks"),
    ("L7", f"{CF_RADAR_BASE}/layer7/top/attacks"),
)
LOCATION_ENDPOINTS = (
    ("L3", "origin", f"{CF_RADAR_BASE}/layer3/top/locations/origin"),
    ("L3", "target", f"{CF_RADAR_BASE}/layer3/top/locations/target"),
    ("L7", "origin", f"{CF_RADAR_BASE}/layer7/top/locations/origin"),
    ("L7", "target", f"{CF_RADAR_BASE}/layer7/top/locations/target"),
)


@dataclass
class RadarSnapshot:
    configured: bool
    last_updated: datetime | None = None
    window: str = "1d"
    pairs: dict[tuple[str, str, str], dict[str, Any]] = field(default_factory=dict)
    top_origins: list[dict[str, Any]] = field(default_factory=list)
    top_targets: list[dict[str, Any]] = field(default_factory=list)


def _parse_last_updated(result: dict) -> datetime | None:
    raw = (result.get("meta") or {}).get("lastUpdated")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


def _to_float(value: Any) -> float:
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return 0.0


async def _get_radar_json(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    params: dict[str, Any],
    allow_post_fallback: bool = False,
) -> dict | None:
    """Fetch one Radar endpoint. Some older Radar versions expect POST for L7."""
    try:
        resp = await client.get(url, headers=headers, params=params)
        if allow_post_fallback and resp.status_code in (404, 405):
            resp = await client.post(url, headers=headers, json=params)
        resp.raise_for_status()
        body = resp.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        retry_after = exc.response.headers.get("Retry-After")
        logger.warning(
            "Radar %s returned %s (retry-after=%s): %s",
            url.rsplit("/", 1)[-1],
            status,
            retry_after,
            exc.response.text[:200],
        )
        return None
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Radar request failed for %s: %s", url, exc)
        return None

    if not body.get("success"):
        logger.warning("Radar %s reported success=false: %s", url, body.get("errors"))
        return None
    return body.get("result") or {}


async def fetch_snapshot(
    client: httpx.AsyncClient,
    settings: Settings,
) -> RadarSnapshot:
    if not settings.CLOUDFLARE_API_TOKEN:
        return RadarSnapshot(configured=False, window=settings.CLOUDFLARE_TOP_WINDOW)

    headers = {
        "Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}",
        "Accept": "application/json",
    }
    params = {
        "dateRange": settings.CLOUDFLARE_TOP_WINDOW,
        "limit": settings.CLOUDFLARE_TOP_LIMIT,
        "format": "JSON",
    }

    endpoints = list(PAIR_ENDPOINTS) + [
        (layer, url) for layer, _, url in LOCATION_ENDPOINTS
    ]
    tasks = [
        _get_radar_json(client, url, headers, params, allow_post_fallback=(layer == "L7"))
        for layer, url in endpoints
    ]
    results = await asyncio.gather(*tasks)

    snapshot = RadarSnapshot(configured=True, window=settings.CLOUDFLARE_TOP_WINDOW)
    for (layer, _), result in zip(PAIR_ENDPOINTS, results[: len(PAIR_ENDPOINTS)]):
        if not result:
            continue
        ts = _parse_last_updated(result)
        if ts and (snapshot.last_updated is None or ts > snapshot.last_updated):
            snapshot.last_updated = ts
        for row in result.get("top_0", []):
            origin = (row.get("originCountryAlpha2") or "").upper()
            target = (row.get("targetCountryAlpha2") or "").upper()
            if not origin or not target or origin == target:
                continue
            key = (layer, origin, target)
            snapshot.pairs[key] = {
                "layer": layer,
                "origin_cc": origin,
                "origin_name": row.get("originCountryName") or centroid(origin)[2],
                "target_cc": target,
                "target_name": row.get("targetCountryName") or centroid(target)[2],
                "value": _to_float(row.get("value")),
            }

    for (layer, direction, _), result in zip(LOCATION_ENDPOINTS, results[len(PAIR_ENDPOINTS) :]):
        if not result:
            continue
        ts = _parse_last_updated(result)
        if ts and (snapshot.last_updated is None or ts > snapshot.last_updated):
            snapshot.last_updated = ts
        rows = [
            {
                "layer": layer,
                "country_code": (row.get("originCountryAlpha2") or row.get("targetCountryAlpha2") or "").upper(),
                "country_name": row.get("originCountryName") or row.get("targetCountryName") or "",
                "rank": row.get("rank"),
                "value": _to_float(row.get("value")),
            }
            for row in result.get("top_0", [])
        ]
        if direction == "origin":
            snapshot.top_origins.extend(rows)
        else:
            snapshot.top_targets.extend(rows)

    logger.info(
        "Radar snapshot: lastUpdated=%s pairs=%s origins=%s targets=%s",
        snapshot.last_updated,
        len(snapshot.pairs),
        len(snapshot.top_origins),
        len(snapshot.top_targets),
    )
    return snapshot


def snapshot_to_arcs(snapshot: RadarSnapshot, ttl_seconds: int) -> list[AttackArc]:
    """Convert country-pair percentages into map arcs anchored at country centroids."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl_seconds)
    arcs: list[AttackArc] = []
    for (layer, origin_cc, target_cc), pair in snapshot.pairs.items():
        src_lat, src_lon, src_name = centroid(origin_cc)
        dst_lat, dst_lon, dst_name = centroid(target_cc)
        if (src_lat, src_lon) == (0.0, 0.0) and origin_cc != "??":
            continue  # skip unknown ISO codes rather than drawing from Null Island
        if (dst_lat, dst_lon) == (0.0, 0.0) and target_cc != "??":
            continue
        arcs.append(
            AttackArc(
                id=f"radar:{layer}:{origin_cc}:{target_cc}",
                src_lat=src_lat,
                src_lon=src_lon,
                src_city=pair["origin_name"] or src_name,
                src_country=pair["origin_name"] or src_name,
                dst_lat=dst_lat,
                dst_lon=dst_lon,
                dst_city=pair["target_name"] or dst_name,
                dst_country=pair["target_name"] or dst_name,
                confidence=min(100, max(0, round(pair["value"]))),
                ip="",
                timestamp=snapshot.last_updated or now,
                source="cloudflare_radar",
                layer=layer,
                metric="share_percent",
                expires_at=expires_at,
            )
        )
    return arcs
