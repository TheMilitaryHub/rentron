import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from commands.member_reconciliation import MemberReconciliation


class ReconciliationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "members.db"
        self.channel = SimpleNamespace(send=AsyncMock())
        self.guild = SimpleNamespace(id=1, unavailable=False, member_count=2,
                                     get_channel=Mock(return_value=self.channel))
        self.bot = Mock(guilds=[self.guild])
        self.bot.is_ready.return_value = True
        self.tracker = MemberReconciliation(self.bot, self.path, 42)

    def member(self, uid, joined):
        return SimpleNamespace(id=uid, guild=self.guild,
                               joined_at=datetime.fromtimestamp(joined, timezone.utc))

    async def scan(self, *rows, count=None):
        async def fetch_members(limit):
            self.assertIsNone(limit)
            for row in rows:
                yield self.member(*row)
        self.guild.fetch_members = fetch_members
        self.guild.member_count = len(rows) if count is None else count
        await self.tracker.check()

    async def test_restart_rejoins_and_no_repeat(self):
        await self.scan((11, 1), (12, 1))
        self.channel.send.assert_not_awaited()
        self.tracker = MemberReconciliation(self.bot, self.path, 42)
        await self.scan((11, 2), (13, 2))
        await self.scan((11, 2), (13, 2))
        self.channel.send.assert_awaited_once()
        report = self.channel.send.await_args.args[0]
        for line in ['Rejoined <@11>', 'No longer present <@12>', 'Joined <@13>']:
            self.assertIn(line, report)

    async def test_live_events_excluded(self):
        await self.scan((11, 1))
        await self.tracker.on_member_remove(self.member(11, 1))
        await self.tracker.on_member_join(self.member(12, 2))
        await self.scan((12, 2))
        self.channel.send.assert_not_awaited()

    async def test_incomplete_snapshot_never_replaces_baseline(self):
        await self.scan((11, 1), (12, 1))
        await self.scan((11, 1), count=2)
        await self.scan((11, 1), (12, 1))
        self.channel.send.assert_not_awaited()

    async def test_failed_delivery_retries_after_restart(self):
        await self.scan((11, 1))
        self.channel.send.side_effect = RuntimeError("offline")
        with self.assertLogs(level="ERROR"):
            await self.scan((12, 1))
        self.channel.send.reset_mock(side_effect=True)
        self.tracker = MemberReconciliation(self.bot, self.path, 42)
        await self.scan((12, 1))
        self.channel.send.assert_awaited_once()

    async def test_large_diff_and_other_guild(self):
        await self.scan((11, 1))
        self.guild.get_channel.return_value = None
        await self.scan((13, 2))
        self.guild.get_channel.return_value = self.channel
        await self.scan(*[(100000000000000000+i, 2) for i in range(120)])
        self.assertGreater(self.channel.send.await_count, 1)
        for call in self.channel.send.await_args_list:
            self.assertLessEqual(len(call.args[0]), 2000)
            self.assertFalse(call.kwargs["allowed_mentions"].users)

    async def test_event_during_scan_discards_stale_results(self):
        await self.scan((11, 1))

        async def changing(limit):
            yield self.member(11, 1)
            await self.tracker.on_member_remove(self.member(11, 1))
            await self.tracker.on_member_join(self.member(12, 2))

        self.guild.fetch_members = changing
        await self.tracker.check()
        await self.scan((12, 2))
        self.channel.send.assert_not_awaited()

    async def test_disconnected_scan_retries_on_resume(self):
        await self.scan((11, 1))
        self.bot.is_ready.return_value = False
        await self.scan((12, 2))
        self.channel.send.assert_not_awaited()
        self.bot.is_ready.return_value = True
        await self.tracker.on_resumed()
        self.channel.send.assert_awaited_once()
