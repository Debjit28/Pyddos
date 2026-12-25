from datetime import datetime
import logging

import httpx

from config import get_settings
from models.schemas import TrafficTrend, TrendSummary

logger = logging.getLogger(__name__)
settings = get_settings()

CF_RADAR_BASE = "https://api.cloudflare.com/client/v4/radar"


def _empty_trends(period: str) -> TrendSummary:
    return TrendSummary(
        period=period,
        trends=[],
        peak_attack_time=None,
        total_threats=0,
        avg_attack_activity=0.0,
        source="unavailable",
        stale=True,
    )


async def fetch_traffic_trends(
    period: str = "1h",
    client: httpx.AsyncClient | None = None,
) -> TrendSummary:
    """Fetch Layer 7 attack timeseries.

    Radar's freshest complete dataset often lags 30-60 minutes behind `now`, so
    we query a 1d/7d window and slice the tail instead of asking for `1h` (which
    commonly returns an empty series).
    """
    if not settings.CLOUDFLARE_API_TOKEN:
        return _empty_trends(period)

    headers = {"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}"}
    params = {
        "dateRange": "7d" if period == "7d" else "1d",
        "aggInterval": "ONE_DAY" if period == "7d" else "ONE_HOUR",
        "format": "json",
    }

    own_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        resp = await http.get(
            f"{CF_RADAR_BASE}/attacks/layer7/timeseries",
            headers=headers,
            params=params,
        )
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            logger.warning(
                "Cloudflare timeseries returned %s: %s",
                exc.response.status_code,
                exc.response.text[:200],
            )
        else:
            logger.warning("Cloudflare timeseries failed: %s", exc)
        return _empty_trends(period)
    finally:
        if own_client:
            await http.aclose()

    return _parse_cf_response(data, period)


def _parse_cf_response(data: dict, period: str) -> TrendSummary:
    try:
        if not data.get("success"):
            logger.warning("Cloudflare timeseries success=false: %s", data.get("errors"))
            return _empty_trends(period)

        result = data.get("result", {})
        series = result.get("serie_0", {})
        timestamps = series.get("timestamps", [])
        values = series.get("values", [])

        trends = [
            TrafficTrend(
                timestamp=datetime.fromisoformat(ts.replace("Z", "+00:00")),
                attack_activity=float(values[i]) if i < len(values) else 0.0,
            )
            for i, ts in enumerate(timestamps)
        ]

        # Slice the tail to match the requested period without fabricating points.
        slice_len = {"1h": 6, "24h": 24, "7d": 7}.get(period, 6)
        trends = trends[-slice_len:]

        if not trends:
            return _empty_trends(period)

        avg_activity = sum(t.attack_activity for t in trends) / len(trends)
        peak = max(trends, key=lambda t: t.attack_activity)
        meta = result.get("meta", {})
        logger.info(
            "Cloudflare trends parsed: period=%s points=%s lastUpdated=%s",
            period,
            len(trends),
            meta.get("lastUpdated"),
        )
        return TrendSummary(
            period=period,
            trends=trends,
            peak_attack_time=peak.timestamp,
            avg_attack_activity=round(avg_activity, 4),
            source="cloudflare_radar",
            stale=False,
        )
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        logger.warning("Failed to parse Cloudflare response: %s", exc)
        return _empty_trends(period)


async def fetch_attack_layer3_summary(
    client: httpx.AsyncClient | None = None,
) -> dict[str, float]:
    """Return normalized protocol percentages, or an empty dict if unavailable."""
    if not settings.CLOUDFLARE_API_TOKEN:
        return {}

    headers = {"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}"}
    own_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        resp = await http.get(
            f"{CF_RADAR_BASE}/attacks/layer3/summary/PROTOCOL",
            headers=headers,
            params={"dateRange": "1d"},
        )
        resp.raise_for_status()
        body = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            logger.warning(
                "Cloudflare L3 summary returned %s: %s",
                exc.response.status_code,
                exc.response.text[:200],
            )
        else:
            logger.warning("Cloudflare L3 summary failed: %s", exc)
        return {}
    finally:
        if own_client:
            await http.aclose()

    summary = (body.get("result") or {}).get("summary_0") or {}
    normalized: dict[str, float] = {}
    for proto, raw in summary.items():
        try:
            normalized[str(proto).upper()] = round(float(str(raw).rstrip("%")), 2)
        except ValueError:
            continue
    return normalized
