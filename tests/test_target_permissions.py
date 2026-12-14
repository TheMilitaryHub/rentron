"""Authorization against the actual target: channels, roles and mentions.

Covers the December 7 Codex security scan findings: self-assign menus handing
out roles above the configurer (1), /attach_search and /say acting on channels
the member cannot use (2, 4), and role names as authorization (3, tickets).
"""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from utils import permissions, ticket_roles


class Perms(SimpleNamespace):
    def __getattr__(self, name):  # any permission not set is False
        return False


class FakeRole:
    def __init__(self, rid, position, name=None, managed=False, default=False, mentionable=False, **perms):
        self.id, self.position, self.name = rid, position, name or f"role{rid}"
        self.managed, self._default, self.mentionable = managed, default, mentionable
        self.permissions = Perms(**perms)

    def is_default(self):
        return self._default

    def __ge__(self, other):
        return self.position >= other.position

    def __lt__(self, other):
        return self.position < other.position


class FakeChannel:
    def __init__(self, grants, roles=()):
        self.grants, self.mention = grants, "#target"
        self.guild = SimpleNamespace(roles=list(roles))

    def permissions_for(self, member):
        return Perms(**self.grants.get(member.id, {}))


def member(uid, top=None, roles=(), owner_id=1, **guild_perms):
    return SimpleNamespace(id=uid, top_role=top, roles=list(roles),
                           guild=SimpleNamespace(owner_id=owner_id), guild_permissions=Perms(**guild_perms))


class ChannelAccessTests(unittest.TestCase):
    def test_reports_missing_permissions_in_the_target(self):
        channel = FakeChannel({5: {"view_channel": True}})
        problem = permissions.channel_access_problem(member(5), channel, "view_channel", "read_message_history")
        self.assertEqual(problem, "You need Read Message History in #target to do that.")
        channel.grants[5]["read_message_history"] = True
        self.assertIsNone(permissions.channel_access_problem(member(5), channel, "view_channel", "read_message_history"))

    def test_allowed_mentions_follow_the_members_own_rights(self):
        open_role, locked_role = FakeRole(10, 1, mentionable=True), FakeRole(11, 2)
        channel = FakeChannel({5: {}, 6: {"mention_everyone": True}}, roles=[open_role, locked_role])
        limited = permissions.allowed_mentions_for(member(5), channel)
        self.assertFalse(limited.everyone)
        self.assertEqual(limited.roles, [open_role])
        self.assertTrue(permissions.allowed_mentions_for(member(6), channel).everyone)
        nobody = permissions.allowed_mentions_for(None, channel)
        self.assertFalse(nobody.everyone)
        self.assertFalse(nobody.roles)
        self.assertFalse(nobody.users)


class RoleGrantTests(unittest.TestCase):
    def setUp(self):
        self.top = FakeRole(50, 5)

    def test_self_assign_refuses_everyone_managed_and_elevated_roles(self):
        self.assertIn("@everyone", permissions.self_assign_problem(FakeRole(1, 0, default=True)))
        self.assertIn("integration", permissions.self_assign_problem(FakeRole(2, 1, managed=True)))
        self.assertIn("ban_members", permissions.self_assign_problem(FakeRole(3, 1, ban_members=True)))
        self.assertIsNone(permissions.self_assign_problem(FakeRole(4, 1, send_messages=True)))

    def test_configurer_cannot_publish_roles_at_or_above_their_own(self):
        mod = member(7, top=self.top)
        self.assertIsNone(permissions.role_grant_problem(mod, FakeRole(20, 4)))
        self.assertIn("at or above your highest role", permissions.role_grant_problem(mod, FakeRole(21, 5)))
        self.assertIn("at or above your highest role", permissions.role_grant_problem(mod, FakeRole(22, 9)))

    def test_owner_may_publish_any_plain_role_but_never_an_elevated_one(self):
        owner = member(1, top=self.top, owner_id=1)
        self.assertIsNone(permissions.role_grant_problem(owner, FakeRole(23, 9)))
        self.assertIn("moderator permissions", permissions.role_grant_problem(owner, FakeRole(24, 2, administrator=True)))


class RoleMenuTests(unittest.IsolatedAsyncioTestCase):
    async def test_menu_never_hands_out_an_elevated_role(self):
        from commands import role_menu
        safe, elevated = FakeRole(30, 1), FakeRole(31, 2, manage_roles=True)
        guild = SimpleNamespace(get_role={30: safe, 31: elevated}.get)
        user = MagicMock(spec=discord.Member)
        user.roles, user.add_roles, user.remove_roles = [], AsyncMock(), AsyncMock()
        interaction = SimpleNamespace(guild=guild, user=user,
                                      response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
                                      followup=SimpleNamespace(send=AsyncMock()))
        cog = SimpleNamespace(menus={"m": {"entries": [{"role_id": 30}, {"role_id": 31}]}})
        await role_menu.RoleMenu.handle_selection(cog, "m", interaction, {30, 31})
        user.add_roles.assert_awaited_once()
        self.assertEqual(user.add_roles.await_args.args, (safe,))


class SayTests(unittest.IsolatedAsyncioTestCase):
    def interaction(self, can_send):
        channel = MagicMock()
        channel.mention = "#target"
        channel.permissions_for.return_value = Perms(view_channel=True, send_messages=can_send)
        channel.send = AsyncMock()
        user = SimpleNamespace(id=5, guild_permissions=Perms(manage_messages=True), roles=[])
        return channel, SimpleNamespace(user=user, guild=SimpleNamespace(id=1),
                                        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
                                        followup=SimpleNamespace(send=AsyncMock()))

    async def test_refuses_a_channel_the_member_cannot_post_in(self):
        from commands.say import Say
        channel, interaction = self.interaction(can_send=False)
        await Say.say.callback(Say(MagicMock()), interaction, channel, text="hi")
        channel.send.assert_not_awaited()
        self.assertIn("Send Messages", interaction.response.send_message.await_args.args[0])

    async def test_posts_when_the_member_can_post(self):
        from commands.say import Say
        channel, interaction = self.interaction(can_send=True)
        await Say.say.callback(Say(MagicMock()), interaction, channel, text="hi")
        channel.send.assert_awaited_once()
        self.assertFalse(channel.send.await_args.kwargs["allowed_mentions"].everyone)


class TicketRoleTests(unittest.TestCase):
    def setUp(self):
        ticket_roles._warned_name_fallback.clear()

    def test_configured_ids_ignore_look_alike_role_names(self):
        fake_medic = SimpleNamespace(id=999, name="Medic")
        real_medic = SimpleNamespace(id=77, name="Medic")
        with patch.dict(os.environ, {"MEDIC_ROLE_ID": "77", "EMBER_ROLE_ID": "", "STAFF_ROLE_ID": "0"}):
            self.assertEqual(ticket_roles.get_allowed_types(member(5, roles=[fake_medic])), set())
            self.assertEqual(ticket_roles.get_allowed_types(member(5, roles=[real_medic])), {"medic"})

    def test_unset_ids_fall_back_to_names_with_a_warning(self):
        with patch.dict(os.environ, {"MEDIC_ROLE_ID": "", "EMBER_ROLE_ID": "", "STAFF_ROLE_ID": "0"}), \
                self.assertLogs("rentron.tickets", "WARNING") as logs:
            allowed = ticket_roles.get_allowed_types(member(5, roles=[SimpleNamespace(id=3, name="Ember")]))
        self.assertEqual(allowed, {"ember"})
        self.assertTrue(any("EMBER_ROLE_ID is not set" in line for line in logs.output))

    def test_tier_role_uses_the_configured_id(self):
        real = SimpleNamespace(id=77, name="Medic")
        guild = SimpleNamespace(get_role={77: real}.get, roles=[SimpleNamespace(id=999, name="Medic"), real])
        with patch.dict(os.environ, {"MEDIC_ROLE_ID": "77"}):
            self.assertIs(ticket_roles.tier_role(guild, "Medic"), real)


if __name__ == "__main__":
    unittest.main()
