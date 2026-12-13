import asyncio
import math
import unittest
from pathlib import Path

from utils import health, kuma_push
from utils.health import Health

REPO = Path(__file__).resolve().parents[1]
TOKEN_URL = "https://kuma.example.org/api/push/SeCrEtToKeN"


def ok(**kw):
    args = dict(startup_done=True, ready=True, closed=False, latency=0.120, max_latency=10.0)
    args.update(kw)
    return health.evaluate(**args)


class HealthTests(unittest.TestCase):
    def test_healthy_reports_latency(self):
        h = ok()
        self.assertTrue(h.healthy)
        self.assertEqual(h.latency_ms, 120)

    def test_unhealthy_states(self):
        cases = {
            "startup not finished": ok(startup_done=False),
            "Discord client closed": ok(closed=True),
            "Discord gateway not ready": ok(ready=False),
            "no gateway heartbeat yet": ok(latency=math.inf),
        }
        for reason, h in cases.items():
            self.assertFalse(h.healthy, reason)
            self.assertEqual(h.reason, reason)
        self.assertFalse(ok(latency=float("nan")).healthy)
        slow = ok(latency=12.5)
        self.assertFalse(slow.healthy)
        self.assertIn("12500 ms over 10000 ms", slow.reason)

    def test_as_json_includes_details(self):
        h = ok(details={"version": "v0.3.0 abc1234"})
        self.assertEqual(h.as_json()["version"], "v0.3.0 abc1234")

    def test_compose_healthchecks_use_healthz(self):
        for name in ("compose.yaml", "compose.dev.yaml"):
            text = (REPO / "deploy" / name).read_text(encoding="utf-8")
            self.assertIn("/healthz", text, name)
            self.assertNotIn("create_connection", text, name)


class KumaPushTests(unittest.TestCase):
    def test_validate_accepts_push_urls_and_strips_query(self):
        self.assertEqual(kuma_push.validate_push_url(TOKEN_URL + "?status=up&msg=OK"), TOKEN_URL)
        self.assertEqual(kuma_push.validate_push_url("http://10.0.0.5:3001/api/push/abc"),
                         "http://10.0.0.5:3001/api/push/abc")

    def test_validate_rejects_bad_urls_without_echoing_them(self):
        for bad in ("", "ftp://h/api/push/x", "https://h/api/other/x", "https://h/api/push/",
                    "https://user:pw@h/api/push/x"):
            with self.assertRaises(kuma_push.PushConfigError) as cm:
                kuma_push.validate_push_url(bad)
            self.assertNotIn("pw", str(cm.exception))

    def test_build_push_url(self):
        up = kuma_push.build_push_url(TOKEN_URL, Health(True, "OK", 87), "v0.3.0")
        self.assertEqual(up, TOKEN_URL + "?status=up&msg=OK+v0.3.0&ping=87")
        down = kuma_push.build_push_url(TOKEN_URL, Health(False, "Discord gateway not ready", None))
        self.assertEqual(down, TOKEN_URL + "?status=down&msg=Discord+gateway+not+ready")

    def test_run_pushes_and_never_logs_the_token(self):
        sent = []
        states = iter([Health(True, "OK", 50), Health(False, "Discord gateway not ready", None),
                       Health(True, "OK", 60)])

        async def failing_then_ok(url):
            sent.append(url)
            if len(sent) == 2:
                raise ConnectionError("refused")

        with self.assertLogs("rentron.kuma", level="INFO") as logs:
            asyncio.run(kuma_push.run(lambda: next(states), url=TOKEN_URL, interval=0,
                                      send=failing_then_ok, iterations=3))
        self.assertEqual([u.split("?")[1].split("&")[0] for u in sent],
                         ["status=up", "status=down", "status=up"])
        joined = "\n".join(logs.output)
        self.assertNotIn("SeCrEtToKeN", joined)
        self.assertIn("kuma.example.org", joined)
        self.assertIn("failed: ConnectionError", joined)
        self.assertIn("recovered", joined)

    def test_interval_floor(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"KUMA_PUSH_INTERVAL_SECONDS": "5"}):
            self.assertEqual(kuma_push.interval_seconds(), kuma_push.MIN_INTERVAL_SECONDS)
        with mock.patch.dict(os.environ, {"KUMA_PUSH_INTERVAL_SECONDS": "junk"}):
            self.assertEqual(kuma_push.interval_seconds(), kuma_push.DEFAULT_INTERVAL_SECONDS)


if __name__ == "__main__":
    unittest.main()
