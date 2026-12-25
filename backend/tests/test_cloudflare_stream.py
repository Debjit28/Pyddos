import unittest
from datetime import datetime, timedelta, timezone

from models.schemas import AttackArc
from services import store
from services.cloudflare import _empty_trends, _parse_cf_response
from services.cloudflare_stream import RadarSnapshot, snapshot_to_arcs


class CloudflareParsingTests(unittest.TestCase):
    def test_parse_timeseries(self):
        payload = {
            "success": True,
            "result": {
                "serie_0": {
                    "timestamps": [
                        "2026-09-22T10:00:00Z",
                        "2026-09-22T11:00:00Z",
                        "2026-09-22T12:00:00Z",
                    ],
                    "values": ["0.5", "0.8", "1.0"],
                },
                "meta": {"lastUpdated": "2026-09-22T11:30:00Z"},
            },
        }
        summary = _parse_cf_response(payload, "1h")
        self.assertEqual(len(summary.trends), 3)
        self.assertEqual(summary.avg_attack_activity, 0.7667)
        self.assertEqual(summary.source, "cloudflare_radar")
        self.assertFalse(summary.stale)

    def test_empty_series_returns_empty_not_mock(self):
        summary = _parse_cf_response(
            {"success": True, "result": {"serie_0": {"timestamps": [], "values": []}}},
            "1h",
        )
        self.assertEqual(summary.trends, [])
        self.assertTrue(summary.stale)
        self.assertEqual(summary.source, "unavailable")
        self.assertEqual(_empty_trends("24h").trends, [])


class RadarArcTests(unittest.TestCase):
    def setUp(self):
        store.clear_store()

    def test_snapshot_to_arcs_uses_country_centroids(self):
        snapshot = RadarSnapshot(
            configured=True,
            last_updated=datetime(2026, 9, 22, 11, 0, tzinfo=timezone.utc),
            window="1d",
            pairs={
                ("L7", "US", "FR"): {
                    "layer": "L7",
                    "origin_cc": "US",
                    "origin_name": "United States",
                    "target_cc": "FR",
                    "target_name": "France",
                    "value": 4.323214,
                }
            },
        )
        arcs = snapshot_to_arcs(snapshot, ttl_seconds=600)
        self.assertEqual(len(arcs), 1)
        arc = arcs[0]
        self.assertEqual(arc.id, "radar:L7:US:FR")
        self.assertEqual(arc.source, "cloudflare_radar")
        self.assertEqual(arc.metric, "share_percent")
        self.assertEqual(arc.confidence, 4)
        self.assertNotEqual((arc.src_lat, arc.src_lon), (0.0, 0.0))
        self.assertNotEqual((arc.dst_lat, arc.dst_lon), (0.0, 0.0))
        self.assertIsNotNone(arc.expires_at)

    def test_upsert_diff_and_expiry(self):
        now = datetime.now(timezone.utc)
        base = dict(
            src_lat=40.0,
            src_lon=-100.0,
            src_city="United States",
            src_country="United States",
            dst_lat=46.0,
            dst_lon=2.0,
            dst_city="France",
            confidence=3,
            ip="",
            timestamp=now,
            source="cloudflare_radar",
            layer="L7",
            metric="share_percent",
        )
        first = AttackArc(id="radar:L7:US:FR", expires_at=now + timedelta(seconds=60), **base)
        self.assertEqual(len(store.upsert_radar_arcs([first])), 1)
        self.assertEqual(len(store.upsert_radar_arcs([first])), 0)

        updated = first.model_copy(update={"confidence": 9})
        changed = store.upsert_radar_arcs([updated])
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0].confidence, 9)
        self.assertEqual(store.get_recent_arcs(10)[0].confidence, 9)

        expired = store.prune_expired(now + timedelta(seconds=120))
        self.assertIn("radar:L7:US:FR", expired)
        self.assertEqual(store.get_recent_arcs(10), [])


if __name__ == "__main__":
    unittest.main()
