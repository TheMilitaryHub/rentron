"""/massshadowgenerator: planning rules, the confirmed run and the preview buttons."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from utils import mass_ban

A, B, C, D = 111111111111111111, 222222222222222222, 333333333333333333, 444444444444444444


def member(uid, name, display=None, global_name=None):
    return SimpleNamespace(id=uid, name=name, display_name=display or name, global_name=global_name)


MEMBERS = [member(A, "alice"), member(B, "bob", "Bobby"), member(C, "carol", global_name="Bob")]


class ParsePayloadTests(unittest.TestCase):
    def test_accepts_supported_shapes(self):
        self.assertEqual(mass_ban.parse_payload([str(A), B]), [
            mass_ban.Entry(A, None, "No reason provided"), mass_ban.Entry(B, None, "No reason provided")])
        self.assertEqual(mass_ban.parse_payload({"bans": [{"user_id": str(A), "username": " alice ", "reason": "spam"}]}),
                         [mass_ban.Entry(A, "alice", "spam")])
        self.assertEqual(mass_ban.parse_payload({str(A): "raid"}), [mass_ban.Entry(A, None, "raid")])

    def test_short_numbers_and_booleans_are_not_ids(self):
        entries = mass_ban.parse_payload([{"id": "12345", "name": "alice"}, {"id": True}, "12"])
        self.assertEqual([e.user_id for e in entries], [None, None, None])
        self.assertEqual(entries[0].name, "alice")

    def test_rejects_empty_oversized_and_wrong_shapes(self):
        for payload in ([], "nope", 5):
            with self.subTest(payload=payload), self.assertRaises(mass_ban.MassBanError):
                mass_ban.parse_payload(payload)
        with self.assertRaises(mass_ban.MassBanError):
            mass_ban.parse_payload([str(A)] * (mass_ban.MAX_ENTRIES + 1))


class BuildPlanTests(unittest.TestCase):
    def plan(self, entries, protected=()):
        return mass_ban.build_plan(entries, MEMBERS, set(protected))

    def test_ids_are_used_and_marked_in_or_out_of_server(self):
        plan = self.plan([mass_ban.Entry(A, None, "r"), mass_ban.Entry(D, None, "r")])
        self.assertEqual([(t.user_id, t.how, t.in_server) for t in plan.targets], [(A, "id", True), (D, "id", False)])
        self.assertEqual(plan.members_targeted, 1)

    def test_names_must_match_exactly_one_member(self):
        plan = self.plan([
            mass_ban.Entry(None, "ALICE", "r"),   # exact, case-insensitive
            mass_ban.Entry(None, "ali", "r"),     # substring: never matched
            mass_ban.Entry(None, "bob", "r"),     # bob's username and carol's global name
            mass_ban.Entry(None, "Bobby", "r"),   # display name, unique
        ])
        self.assertEqual([t.user_id for t in plan.targets], [A, B])
        self.assertEqual([s.why for s in plan.skipped], ["no member has exactly this name", "name matches 2 members"])

    def test_names_are_skipped_when_member_list_is_incomplete(self):
        plan = mass_ban.build_plan([mass_ban.Entry(None, "alice", "r"), mass_ban.Entry(B, None, "r")],
                                   MEMBERS, set(), match_names=False)
        self.assertEqual([t.user_id for t in plan.targets], [B])
        self.assertIn("member list unavailable", plan.skipped[0].why)

    def test_protected_duplicates_and_blank_entries_are_skipped(self):
        plan = self.plan([mass_ban.Entry(A, None, "r"), mass_ban.Entry(None, "alice", "r"),
                          mass_ban.Entry(B, None, "r"), mass_ban.Entry(None, None, "r")], protected={B})
        self.assertEqual([t.user_id for t in plan.targets], [A])
        self.assertEqual(plan.duplicates, 1)
        self.assertEqual(len(plan.skipped), 2)
        self.assertIn("protected", plan.skipped[0].why)

    def test_audit_reason_names_invoker_and_fits_discord_limit(self):
        reason = mass_ban.audit_reason("x" * 600, "mod", 42)
        self.assertEqual(len(reason), 512)
        self.assertTrue(reason.endswith(" | /massshadowgenerator by mod (42)"))

    def test_summary_and_report(self):
        plan = self.plan([mass_ban.Entry(A, None, "spam"), mass_ban.Entry(None, "zed", "r")])
        self.assertIn("**1** accounts will be banned", mass_ban.summary(plan))
        text = mass_ban.report(plan)
        self.assertIn("alice (111111111111111111) | id | spam", text)
        self.assertIn("zed | no member has exactly this name", text)


class CogTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.running = set()
        self.guild = SimpleNamespace(id=5, owner_id=7, ban=AsyncMock())
        progress = SimpleNamespace(edit=AsyncMock())
        self.interaction = SimpleNamespace(
            guild=self.guild, guild_id=5,
            user=SimpleNamespace(id=8, name="mod", mention="<@8>"),
            channel=SimpleNamespace(send=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock(return_value=progress)),
        )

    def plan(self, *ids):
        return mass_ban.Plan(targets=[mass_ban.Target(i, f"u{i}", "spam", "id", True) for i in ids])

    async def test_run_bans_each_target_with_audit_reason_and_reports(self):
        import discord
        error = discord.Forbidden(MagicMock(status=403), "Missing Permissions")
        self.guild.ban.side_effect = [None, error]
        await mass_ban.run_mass_ban(self.running, self.interaction, self.plan(A, B))
        self.assertEqual([c.args[0].id for c in self.guild.ban.await_args_list], [A, B])
        self.assertEqual(self.guild.ban.await_args_list[0].kwargs["reason"], "spam | /massshadowgenerator by mod (8)")
        posted = self.interaction.channel.send.await_args.args[0]
        self.assertIn("banned 1 of 2 accounts, 1 failed", posted)
        self.assertEqual(self.running, set())

    async def test_preview_bans_only_on_confirm_by_the_invoker(self):
        run = AsyncMock()
        view = mass_ban.MassBanPreview(set(), owner_id=8, plan=self.plan(A), run=run)
        self.assertEqual(view.confirm.label, "Ban 1")

        stranger = SimpleNamespace(user=SimpleNamespace(id=9), response=SimpleNamespace(send_message=AsyncMock()))
        self.assertFalse(await view.interaction_check(stranger))

        press = SimpleNamespace(user=SimpleNamespace(id=8), guild_id=5, permissions=SimpleNamespace(ban_members=True),
                                response=SimpleNamespace(edit_message=AsyncMock(), send_message=AsyncMock()))
        self.assertTrue(await view.interaction_check(press))
        await view.confirm.callback(press)
        run.assert_awaited_once()
        self.assertEqual(view.state, "confirmed")
        self.assertFalse(await view.interaction_check(press))  # a second press does nothing

    def test_protected_ids_cover_owner_invoker_bot_staff_and_higher_roles(self):
        class Role(int):  # discord.Role compares by position
            pass
        def m(uid, top, staff=False):
            return SimpleNamespace(id=uid, top_role=Role(top), staff=staff)
        members = [m(A, 1), m(B, 5), m(C, 9), m(D, 1, staff=True)]
        interaction = SimpleNamespace(guild=SimpleNamespace(owner_id=7), user=SimpleNamespace(id=8, top_role=Role(5)))
        bot = SimpleNamespace(user=SimpleNamespace(id=999))
        with patch.object(mass_ban.permissions, "is_staff", side_effect=lambda mem: mem.staff):
            self.assertEqual(mass_ban.protected_ids(bot, interaction, members), {7, 8, 999, B, C, D})
            interaction.user.id = 7  # the owner outranks everyone; only staff stay protected
            self.assertEqual(mass_ban.protected_ids(bot, interaction, members), {7, 999, D})

    async def test_cancel_bans_nobody(self):
        run = AsyncMock()
        view = mass_ban.MassBanPreview(set(), owner_id=8, plan=self.plan(A), run=run)
        press = SimpleNamespace(user=SimpleNamespace(id=8), response=SimpleNamespace(edit_message=AsyncMock()))
        await view.cancel.callback(press)
        run.assert_not_awaited()
        self.assertIn("Nobody was banned", press.response.edit_message.await_args.kwargs["content"])

    async def test_confirm_refused_without_ban_permission(self):
        run = AsyncMock()
        view = mass_ban.MassBanPreview(set(), owner_id=8, plan=self.plan(A), run=run)
        press = SimpleNamespace(user=SimpleNamespace(id=8), guild_id=5, permissions=SimpleNamespace(ban_members=False),
                                response=SimpleNamespace(send_message=AsyncMock()))
        await view.confirm.callback(press)
        run.assert_not_awaited()
        self.assertEqual(view.state, "ready")


if __name__ == "__main__":
    unittest.main()
