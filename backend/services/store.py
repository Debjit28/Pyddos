"""In-memory, TTL-bounded arc store. No user data is persisted."""

from collections import deque
from datetime import datetime, timedelta, timezone
import uuid

from config import get_settings
from models.schemas import AttackArc, AttackEvent, AttackStats

settings = get_settings()

# AbuseIPDB fallback "target" (only used for IP-reputation arcs).
ABUSEIPDB_TARGET = {
    "lat": 17.3850,
    "lon": 78.4867,
    "city": "Hyderabad",
    "country": "India",
}

_attack_events: deque[AttackEvent] = deque(maxlen=500)
_attack_arcs: deque[AttackArc] = deque(maxlen=200)  # newest first
_seen_ips: dict[str, datetime] = {}
_last_radar_update: datetime | None = None


def get_all_arcs() -> list[AttackArc]:
    return list(_attack_arcs)


def get_recent_arcs(limit: int = 50) -> list[AttackArc]:
    # Show live Radar corridors first on initial hydration/feed, then IP-reputation arcs.
    radar = [a for a in _attack_arcs if a.source == "cloudflare_radar"]
    other = [a for a in _attack_arcs if a.source != "cloudflare_radar"]
    return (radar + other)[:limit]


def prune_expired(now: datetime | None = None) -> list[str]:
    """Remove arcs whose Radar snapshot TTL elapsed; return expired IDs."""
    now = now or datetime.now(timezone.utc)
    expired: list[str] = []
    kept: deque[AttackArc] = deque(maxlen=200)
    for arc in _attack_arcs:
        if arc.expires_at and arc.expires_at <= now:
            expired.append(arc.id)
        else:
            kept.append(arc)
    _attack_arcs.clear()
    _attack_arcs.extend(kept)
    return expired


def clear_expired_seen_ips(now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    ttl = timedelta(seconds=max(settings.ATTACK_POLL_INTERVAL * 2, 3600))
    for ip, seen_at in list(_seen_ips.items()):
        if now - seen_at > ttl:
            del _seen_ips[ip]


def upsert_radar_arcs(arcs: list[AttackArc]) -> list[AttackArc]:
    """Replace/insert country-pair arcs from a Radar snapshot; return changed arcs."""
    ids = {arc.id for arc in arcs}
    old_by_id = {arc.id: arc for arc in _attack_arcs}
    kept = deque(
        (arc for arc in _attack_arcs if arc.id not in ids),
        maxlen=200,
    )
    changed: list[AttackArc] = []
    for arc in arcs:
        old = old_by_id.get(arc.id)
        if old is None or abs(old.confidence - arc.confidence) >= 1:
            changed.append(arc)
    kept.extendleft(reversed(arcs))
    _attack_arcs.clear()
    _attack_arcs.extend(kept)
    return changed


def remove_arcs(ids: set[str]) -> None:
    if not ids:
        return
    kept = deque((arc for arc in _attack_arcs if arc.id not in ids), maxlen=200)
    _attack_arcs.clear()
    _attack_arcs.extend(kept)


def set_last_radar_update(ts: datetime | None) -> None:
    global _last_radar_update
    _last_radar_update = ts


def get_last_radar_update() -> datetime | None:
    return _last_radar_update


def get_attack_stats() -> AttackStats:
    arcs = list(_attack_arcs)
    now = datetime.now(timezone.utc)
    unique_sources = {a.ip or a.src_country for a in arcs}
    high_conf = [a for a in arcs if a.confidence >= 85]
    country_counts: dict[str, int] = {}
    for a in arcs:
        country_counts[a.src_country] = country_counts.get(a.src_country, 0) + 1

    top_countries = sorted(
        [{"country": k, "count": v} for k, v in country_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )[:5]

    return AttackStats(
        total_ips=len(unique_sources),
        high_confidence=len(high_conf),
        countries_affected=len(country_counts),
        top_countries=top_countries,
        last_updated=now,
        mode="live",
        source="cloudflare_radar+abuseipdb",
        last_radar_update=_last_radar_update,
    )


def ingest_attack_events(events: list[AttackEvent]) -> list[AttackArc]:
    now = datetime.now(timezone.utc)
    clear_expired_seen_ips(now)
    new_arcs: list[AttackArc] = []
    for event in events:
        if event.ip in _seen_ips:
            continue
        _seen_ips[event.ip] = now
        _attack_events.append(event)
        arc = AttackArc(
            id=f"abuseipdb:{event.ip}",
            src_lat=event.geo.lat,
            src_lon=event.geo.lon,
            src_city=event.geo.city,
            src_country=event.geo.country,
            dst_lat=ABUSEIPDB_TARGET["lat"],
            dst_lon=ABUSEIPDB_TARGET["lon"],
            dst_city=ABUSEIPDB_TARGET["city"],
            dst_country=ABUSEIPDB_TARGET["country"],
            confidence=event.confidence_score,
            ip=event.ip,
            timestamp=event.last_reported,
            source="abuseipdb",
            metric="confidence",
        )
        _attack_arcs.appendleft(arc)
        new_arcs.append(arc)
    return new_arcs


def clear_store() -> None:
    global _last_radar_update
    _attack_events.clear()
    _attack_arcs.clear()
    _seen_ips.clear()
    _last_radar_update = None
