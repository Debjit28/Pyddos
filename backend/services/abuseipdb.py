import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from config import get_settings
from models.schemas import AttackEvent, GeoLocation

logger = logging.getLogger(__name__)
settings = get_settings()

ABUSEIPDB_BASE = "https://api.abuseipdb.com/api/v2"
GEO_BATCH_URL = "http://ip-api.com/batch"
GEO_BATCH_MAX = 15  # ip-api.com free batch limit


async def fetch_blacklisted_ips(
    client: httpx.AsyncClient | None = None,
) -> list[dict]:
    if settings.USE_MOCK_DATA:
        logger.info("Mock mode enabled - skipping AbuseIPDB")
        return _mock_ip_data()

    if not settings.ABUSEIPDB_API_KEY:
        logger.warning("No AbuseIPDB API key configured - skipping")
        return []

    headers = {
        "Key": settings.ABUSEIPDB_API_KEY,
        "Accept": "application/json",
    }
    params = {
        "confidenceMinimum": settings.ABUSEIPDB_CONFIDENCE_THRESHOLD,
        "limit": settings.ABUSEIPDB_LIMIT,
    }

    own_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        resp = await http.get(
            f"{ABUSEIPDB_BASE}/blacklist",
            headers=headers,
            params=params,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
        logger.info("AbuseIPDB fetch successful: records=%s", len(data))
        return data
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "AbuseIPDB returned %s: %s",
            exc.response.status_code,
            exc.response.text[:200],
        )
        return []
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("AbuseIPDB fetch failed: %s", exc)
        return []
    finally:
        if own_client:
            await http.aclose()


async def geolocate_batch(
    ips: list[str],
    client: httpx.AsyncClient | None = None,
) -> dict[str, Optional[GeoLocation]]:
    results: dict[str, Optional[GeoLocation]] = {}
    if not ips:
        return results

    own_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        for start in range(0, len(ips), GEO_BATCH_MAX):
            chunk = ips[start : start + GEO_BATCH_MAX]
            payload = [
                {
                    "query": ip,
                    "fields": "status,query,lat,lon,city,country,countryCode,isp",
                }
                for ip in chunk
            ]
            try:
                resp = await http.post(GEO_BATCH_URL, json=payload)
                resp.raise_for_status()
                items = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("Geo batch lookup failed: %s", exc)
                items = []

            by_ip = {}
            for item in items:
                if isinstance(item, dict) and item.get("query"):
                    by_ip[item["query"]] = item

            for ip in chunk:
                item = by_ip.get(ip)
                if not item or item.get("status") != "success":
                    results[ip] = None
                    continue
                try:
                    results[ip] = GeoLocation(
                        lat=float(item["lat"]),
                        lon=float(item["lon"]),
                        city=item.get("city") or "Unknown",
                        country=item.get("country") or "Unknown",
                        country_code=item.get("countryCode") or "??",
                        isp=item.get("isp"),
                    )
                except (KeyError, TypeError, ValueError):
                    results[ip] = None
        return results
    finally:
        if own_client:
            await http.aclose()


async def build_attack_events(
    raw_ips: list[dict],
    client: httpx.AsyncClient | None = None,
) -> list[AttackEvent]:
    filtered = [
        entry
        for entry in raw_ips
        if isinstance(entry, dict)
        and entry.get("ipAddress")
        and entry.get("abuseConfidenceScore", 0) >= settings.ABUSEIPDB_CONFIDENCE_THRESHOLD
    ]

    geo_map = await geolocate_batch(
        [entry["ipAddress"] for entry in filtered],
        client=client,
    )

    events: list[AttackEvent] = []
    for entry in filtered:
        ip = entry["ipAddress"]
        geo = geo_map.get(ip)
        if not geo:
            continue
        raw_reported = entry.get("lastReportedAt")
        try:
            last_reported = (
                datetime.fromisoformat(raw_reported.replace("Z", "+00:00"))
                if raw_reported
                else datetime.now(timezone.utc)
            )
        except (AttributeError, ValueError):
            last_reported = datetime.now(timezone.utc)

        events.append(
            AttackEvent(
                ip=ip,
                confidence_score=int(entry.get("abuseConfidenceScore", 0)),
                total_reports=int(entry.get("totalReports", 0) or 0),
                last_reported=last_reported,
                geo=geo,
                categories=entry.get("categories") or [],
                is_ddos=True,
            )
        )
    return events


def _mock_ip_data() -> list[dict]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        {
            "ipAddress": "1.2.3.4",
            "abuseConfidenceScore": 95,
            "totalReports": 234,
            "lastReportedAt": now,
            "categories": [4, 7],
        },
        {
            "ipAddress": "5.6.7.8",
            "abuseConfidenceScore": 88,
            "totalReports": 89,
            "lastReportedAt": now,
            "categories": [5, 10],
        },
        {
            "ipAddress": "185.220.101.1",
            "abuseConfidenceScore": 99,
            "totalReports": 512,
            "lastReportedAt": now,
            "categories": [4, 5, 7],
        },
    ]
