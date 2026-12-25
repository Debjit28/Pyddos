from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class GeoLocation(BaseModel):
    lat: float
    lon: float
    city: str
    country: str
    country_code: str
    isp: Optional[str] = None


class AttackEvent(BaseModel):
    ip: str
    confidence_score: int
    total_reports: int
    last_reported: datetime
    geo: GeoLocation
    categories: list[int] = Field(default_factory=list)
    is_ddos: bool = True


class AttackArc(BaseModel):
    id: str
    src_lat: float
    src_lon: float
    src_city: str
    src_country: str
    dst_lat: float
    dst_lon: float
    dst_city: str
    dst_country: str = ""
    confidence: int
    ip: str = ""
    timestamp: datetime
    # Provenance: "cloudflare_radar" (country pair) or "abuseipdb" (reported IP)
    source: str = "abuseipdb"
    layer: Optional[str] = None
    metric: str = "confidence"  # "confidence" or "share_percent"
    expires_at: Optional[datetime] = None


class TrafficTrend(BaseModel):
    timestamp: datetime
    requests_total: int = 0
    threats_total: int = 0
    attack_activity: float
    source: str = "cloudflare_radar"


class TrendSummary(BaseModel):
    period: str
    trends: list[TrafficTrend]
    peak_attack_time: Optional[datetime] = None
    total_threats: int = 0
    avg_attack_activity: float = 0.0
    source: str = "cloudflare_radar"
    stale: bool = False


class AttackStats(BaseModel):
    total_ips: int
    high_confidence: int
    countries_affected: int
    top_countries: list[dict]
    last_updated: datetime
    mode: str = "live"
    source: str = "cloudflare_radar+abuseipdb"
    last_radar_update: Optional[datetime] = None


class RefreshResult(BaseModel):
    fetched: int
    geolocated: int
    new_arcs: int


class IpClassification(BaseModel):
    ip: str
    verdict: Literal["MALICIOUS", "SUSPICIOUS", "UNKNOWN"]
    risk_score: int
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    engine: str = "nvidia"
    model: str = ""
    evidence_source: str = "abuseipdb"
    cached: bool = False
