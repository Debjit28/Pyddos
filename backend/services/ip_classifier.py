"""AI-assisted IP reputation classification.

An LLM cannot judge an IP from the address string alone, so we first collect
real reputation evidence (AbuseIPDB /api/v2/check) and ask the NVIDIA model to
classify that evidence into MALICIOUS / SUSPICIOUS / UNKNOWN with a short reason.
Results are cached in memory; no user data is stored.
"""

import asyncio
from datetime import datetime, timedelta, timezone
import ipaddress
import json
import logging
from typing import Any

import httpx

from config import Settings, get_settings
from models.schemas import IpClassification

logger = logging.getLogger(__name__)
settings = get_settings()

ABUSEIPDB_CHECK_URL = "https://api.abuseipdb.com/api/v2/check"

SYSTEM_PROMPT = (
    "You are a threat-intelligence triage classifier. "
    "Classify the given IP reputation evidence into exactly one verdict: "
    "MALICIOUS, SUSPICIOUS, or UNKNOWN. "
    "Never label an IP as safe, benign, or good — absence of reports means UNKNOWN, not safe. "
    "Base risk_score (0-100) only on the supplied evidence. "
    "Return a single JSON object with keys: verdict, risk_score, reason. "
    "reason must be one concise sentence citing the main evidence."
)

_cache: dict[str, tuple[datetime, IpClassification]] = {}
_lock = asyncio.Lock()

EVIDENCE_FIELDS = (
    "countryCode",
    "abuseConfidenceScore",
    "totalReports",
    "numDistinctUsers",
    "lastReportedAt",
    "usageType",
    "isp",
    "domain",
    "hostnames",
    "isTor",
    "isWhitelisted",
    "categories",
)


def normalize_verdict(raw: Any) -> str:
    value = str(raw or "").strip().upper()
    if value in ("MALICIOUS", "SUSPICIOUS", "UNKNOWN"):
        return value
    return "UNKNOWN"


def clamp_score(raw: Any) -> int:
    try:
        return max(0, min(100, int(round(float(raw)))))
    except (TypeError, ValueError):
        return 0


def rule_based_classification(ip: str, evidence: dict[str, Any]) -> IpClassification:
    score = clamp_score(evidence.get("abuseConfidenceScore", 0))
    reports = int(evidence.get("totalReports", 0) or 0)
    whitelisted = bool(evidence.get("isWhitelisted"))
    if whitelisted or score == 0:
        verdict = "UNKNOWN"
    elif score >= 80 or (score >= 70 and reports >= 20):
        verdict = "MALICIOUS"
    elif score >= 40:
        verdict = "SUSPICIOUS"
    else:
        verdict = "UNKNOWN"
    return IpClassification(
        ip=ip,
        verdict=verdict,
        risk_score=score,
        reason=f"Rule-based on AbuseIPDB: confidence {score}, {reports} reports.",
        evidence=evidence,
        engine="rules",
        model="",
        evidence_source="abuseipdb" if evidence else "unavailable",
    )


def extract_evidence(data: dict[str, Any]) -> dict[str, Any]:
    return {k: data[k] for k in EVIDENCE_FIELDS if k in data and data[k] is not None}


async def fetch_abuseipdb_evidence(
    ip: str,
    client: httpx.AsyncClient,
    cfg: Settings,
) -> dict[str, Any]:
    if not cfg.ABUSEIPDB_API_KEY:
        return {}
    try:
        resp = await client.get(
            ABUSEIPDB_CHECK_URL,
            headers={"Key": cfg.ABUSEIPDB_API_KEY, "Accept": "application/json"},
            params={"ipAddress": ip, "maxAgeInDays": 90, "verbose": "true"},
        )
        resp.raise_for_status()
        body = resp.json()
        return extract_evidence(body.get("data") or {})
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            logger.warning(
                "AbuseIPDB check for classification returned %s",
                exc.response.status_code,
            )
        else:
            logger.warning("AbuseIPDB check failed: %s", exc)
        return {}


async def call_nvidia(
    ip: str,
    evidence: dict[str, Any],
    client: httpx.AsyncClient,
    cfg: Settings,
) -> IpClassification:
    payload = {
        "model": cfg.NVIDIA_MODEL,
        "temperature": 0,
        "max_tokens": 2500,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps({"ip": ip, "evidence": evidence}),
            },
        ],
    }
    resp = await client.post(
        f"{cfg.NVIDIA_BASE_URL.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {cfg.NVIDIA_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=40.0,
    )
    resp.raise_for_status()
    body = resp.json()
    content = (body.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("Model response was not a JSON object")

    reason = str(parsed.get("reason") or "").strip()[:300]
    return IpClassification(
        ip=ip,
        verdict=normalize_verdict(parsed.get("verdict")),
        risk_score=clamp_score(parsed.get("risk_score")),
        reason=reason or "No explanation provided by model.",
        evidence=evidence,
        engine="nvidia",
        model=cfg.NVIDIA_MODEL,
        evidence_source="abuseipdb" if evidence else "unavailable",
    )


async def classify_ip(
    raw_ip: str,
    client: httpx.AsyncClient,
    cfg: Settings | None = None,
) -> IpClassification:
    cfg = cfg or settings
    ip = raw_ip.strip()
    try:
        ip = str(ipaddress.ip_address(ip))
    except ValueError:
        raise ValueError("Invalid IP address") from None

    async with _lock:
        cached = _cache.get(ip)
        if cached and cached[0] > datetime.now(timezone.utc):
            return cached[1].model_copy(update={"cached": True})

    evidence = await fetch_abuseipdb_evidence(ip, client, cfg)

    if not cfg.NVIDIA_API_KEY:
        result = rule_based_classification(ip, evidence)
    else:
        try:
            result = await call_nvidia(ip, evidence, client, cfg)
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            logger.warning("NVIDIA classification failed for %s: %s", ip, exc)
            result = rule_based_classification(ip, evidence)
            result = result.model_copy(
                update={
                    "engine": "rules-fallback",
                    "reason": f"{result.reason} (AI unavailable; rule-based result)",
                }
            )

    async with _lock:
        _cache[ip] = (
            datetime.now(timezone.utc) + timedelta(seconds=cfg.CLASSIFY_CACHE_TTL),
            result,
        )
    logger.info("Classified %s: verdict=%s score=%s engine=%s", ip, result.verdict, result.risk_score, result.engine)
    return result
