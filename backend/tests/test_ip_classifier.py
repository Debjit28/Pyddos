import unittest

import httpx

from config import Settings
from services import ip_classifier
from services.ip_classifier import (
    classify_ip,
    clamp_score,
    normalize_verdict,
    rule_based_classification,
)


class ClassifierUnitTests(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(normalize_verdict(" malicious "), "MALICIOUS")
        self.assertEqual(normalize_verdict("safe"), "UNKNOWN")
        self.assertEqual(clamp_score("120"), 100)
        self.assertEqual(clamp_score(None), 0)

    def test_rule_based_no_evidence_is_unknown(self):
        result = rule_based_classification("8.8.8.8", {})
        self.assertEqual(result.verdict, "UNKNOWN")
        self.assertEqual(result.risk_score, 0)

    def test_rule_based_whitelisted_with_false_positive_reports_is_unknown(self):
        result = rule_based_classification(
            "8.8.8.8",
            {"abuseConfidenceScore": 0, "totalReports": 281, "isWhitelisted": True},
        )
        self.assertEqual(result.verdict, "UNKNOWN")
        self.assertEqual(result.risk_score, 0)

    def test_invalid_ip(self):
        import asyncio

        async def run():
            cfg = Settings(NVIDIA_API_KEY="", ABUSEIPDB_API_KEY="")
            transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
            async with httpx.AsyncClient(transport=transport) as client:
                with self.assertRaises(ValueError):
                    await classify_ip("not-an-ip", client, cfg)

        asyncio.run(run())


class ClassifierFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_enrich_and_classify_with_cache(self):
        cfg = Settings(
            NVIDIA_API_KEY="test-key",
            ABUSEIPDB_API_KEY="test-key",
            NVIDIA_MODEL="nvidia/nemotron-3.5-lightning-30b-a3b",
            CLASSIFY_CACHE_TTL=1800,
        )
        ip_classifier._cache.clear()
        calls = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(str(request.url))
            if "abuseipdb.com" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "ipAddress": "185.220.101.1",
                            "abuseConfidenceScore": 100,
                            "totalReports": 512,
                            "countryCode": "DE",
                            "isTor": True,
                        }
                    },
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": '{"verdict":"MALICIOUS","risk_score":98,"reason":"Tor exit with 512 abuse reports."}'
                            }
                        }
                    ]
                },
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            first = await classify_ip("185.220.101.1", client, cfg)
            second = await classify_ip("185.220.101.1", client, cfg)

        self.assertEqual(first.verdict, "MALICIOUS")
        self.assertEqual(first.risk_score, 98)
        self.assertEqual(first.engine, "nvidia")
        self.assertEqual(first.evidence["totalReports"], 512)
        self.assertTrue(second.cached)
        self.assertEqual(len(calls), 2)  # 1 AbuseIPDB + 1 NVIDIA, cache hit on 2nd

    async def test_nvidia_failure_falls_back_to_rules(self):
        cfg = Settings(NVIDIA_API_KEY="test-key", ABUSEIPDB_API_KEY="", CLASSIFY_CACHE_TTL=1800)
        ip_classifier._cache.clear()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503, text="unavailable")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await classify_ip("203.0.113.10", client, cfg)

        self.assertEqual(result.verdict, "UNKNOWN")
        self.assertEqual(result.engine, "rules-fallback")


if __name__ == "__main__":
    unittest.main()
