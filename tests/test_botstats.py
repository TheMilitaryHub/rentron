import unittest
import importlib.util


class BotStatsTests(unittest.TestCase):
    def test_formats_live_bot_metrics_without_external_programs(self):
        self.assertIsNotNone(importlib.util.find_spec("commands.botstats"))
        from commands.botstats import format_bot_stats

        self.assertEqual(
            format_bot_stats(
                uptime_seconds=3661,
                latency_seconds=0.1234,
                guild_count=1,
                member_count=941,
            ),
            "**Uptime:** 1:01:01\n"
            "**Gateway latency:** 123 ms\n"
            "**Servers:** 1\n"
            "**Members:** 941",
        )


if __name__ == "__main__":
    unittest.main()
