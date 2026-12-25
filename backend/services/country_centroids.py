"""Static ISO-3166 alpha-2 -> country centroid lookup for Radar country-pair arcs."""

import json
from pathlib import Path

from models.schemas import GeoLocation

_DATA_PATH = Path(__file__).with_name("country_centroids.json")
with _DATA_PATH.open(encoding="utf-8") as _f:
    CENTROIDS: dict[str, dict] = json.load(_f)


def centroid(country_code: str) -> tuple[float, float, str]:
    """Return (lat, lon, name) for an ISO-2 code, or a safe placeholder."""
    code = (country_code or "").upper()
    entry = CENTROIDS.get(code)
    if entry:
        return entry["lat"], entry["lon"], entry["name"]
    return 0.0, 0.0, code or "Unknown"


def geo_from_code(country_code: str) -> GeoLocation:
    lat, lon, name = centroid(country_code)
    return GeoLocation(
        lat=lat,
        lon=lon,
        city=name,
        country=name,
        country_code=(country_code or "??").upper(),
    )
