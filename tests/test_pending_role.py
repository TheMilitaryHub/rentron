import unittest

from utils.pending_role import assign_and_report_pending_role, grant_pending_role, pending_role_enabled


class FakeMember:
    def __init__(self, roles=(), error=None):
        self.roles = list(roles)
        self.error = error
        self.grants = []

    async def add_roles(self, role, *, reason):
        if self.error:
            raise self.error
        self.grants.append((role, reason))
        self.roles.append(role)


class FakeGuild:
    def __init__(self, role=None, member=None, *, cached=True):
        self.role = role
        self.member = member
        self.cached = cached
        self.lookups = []

    def get_role(self, role_id):
        self.lookups.append(("role", role_id))
        return self.role

    def get_member(self, user_id):
        self.lookups.append(("member", user_id))
        return self.member if self.cached else None

    async def fetch_member(self, user_id):
        self.lookups.append(("fetch", user_id))
        return self.member


class FakeStaffChannel:
    def __init__(self):
        self.messages = []

    async def send(self, content):
        self.messages.append(content)


class PendingRoleTests(unittest.IsolatedAsyncioTestCase):
    async def test_flag_is_off_by_default(self):
        self.assertFalse(pending_role_enabled({}))
        self.assertFalse(pending_role_enabled({"ASSIGN_PENDING_ROLE_ON_SUBMISSION": "0"}))
        self.assertTrue(pending_role_enabled({"ASSIGN_PENDING_ROLE_ON_SUBMISSION": "1"}))

    async def test_disabled_flag_does_not_look_up_or_grant_role(self):
        guild = FakeGuild()
        result = await grant_pending_role(guild, 42, 99, enabled=False)
        self.assertEqual(result, "disabled")
        self.assertEqual(guild.lookups, [])

    async def test_grants_configured_role_to_member_once(self):
        role = object()
        member = FakeMember()
        guild = FakeGuild(role, member)
        self.assertEqual(await grant_pending_role(guild, 42, 99, enabled=True), "assigned")
        self.assertEqual(await grant_pending_role(guild, 42, 99, enabled=True), "already_assigned")
        self.assertEqual(member.grants, [(role, "Application submitted")])

    async def test_missing_role_or_member_is_reported(self):
        self.assertEqual(await grant_pending_role(FakeGuild(), 42, 99, enabled=True), "role_missing")
        self.assertEqual(await grant_pending_role(FakeGuild(role=object()), 42, 99, enabled=True), "member_missing")

    async def test_cache_miss_fetches_member_before_grant(self):
        role = object()
        member = FakeMember()
        guild = FakeGuild(role, member, cached=False)
        self.assertEqual(await grant_pending_role(guild, 42, 99, enabled=True), "assigned")
        self.assertIn(("fetch", 42), guild.lookups)

    async def test_grant_failure_is_reported_without_raising(self):
        guild = FakeGuild(object(), FakeMember(error=RuntimeError("Discord rejected role")))
        with self.assertLogs(level="ERROR"):
            self.assertEqual(await grant_pending_role(guild, 42, 99, enabled=True), "grant_failed")

    async def test_staff_is_warned_when_saved_applicant_cannot_get_role(self):
        staff = FakeStaffChannel()
        with self.assertLogs(level="WARNING"):
            status = await assign_and_report_pending_role(FakeGuild(), 42, 99, enabled=True, staff_channel=staff)
        self.assertEqual(status, "role_missing")
        self.assertIn("42", staff.messages[0])
        self.assertIn("role_missing", staff.messages[0])

    async def test_disabled_flag_does_not_send_staff_warning(self):
        staff = FakeStaffChannel()
        status = await assign_and_report_pending_role(FakeGuild(), 42, 99, enabled=False, staff_channel=staff)
        self.assertEqual(status, "disabled")
        self.assertEqual(staff.messages, [])


if __name__ == "__main__":
    unittest.main()
