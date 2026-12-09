import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from deploy.bootstrap_dev_server import (
    PRODUCTION_BOT_ID,
    BootstrapError,
    DiscordAPI,
    bootstrap,
    build_blueprint,
)


SOURCE_GUILD = "663035397416419351"
DEV_GUILD = "999999999999999999"
ROLES = (
    "Staff", "Pending Application", "Verified", "Army", "Navy", "Air Force",
    "Marines", "Coast Guard", "Space Force", "Family",
)


def source_export():
    return {
        "guild_id": SOURCE_GUILD,
        "sections": {
            "roles": {"ok": True, "data": [
                {"id": str(i + 100), "name": name, "permissions": str(8 if name == "Staff" else 0)}
                for i, name in enumerate(ROLES)
            ]},
            "channels": {"ok": True, "data": [
                {"id": "201", "name": "discord-applications", "type": 0},
                {"id": "202", "name": "ticket-logs", "type": 0},
                {"id": "203", "name": "ticket-someone", "type": 0},
            ]},
        },
    }


class FakeAPI:
    def __init__(self, bot_id="555555555555555555", roles=None, channels=None):
        self.bot_id = bot_id
        self.roles = [{"id": "500", "name": "Rentron Dev", "position": 100, "permissions": "8", "managed": True}, *(roles or [])]
        self.channels = list(channels or [])
        self.writes = []
        self.next_id = 1000

    def get_bot_user(self):
        return {"id": self.bot_id}

    def get_guild(self, guild_id):
        return {"id": guild_id, "name": "TMH Development"}

    def get_roles(self, guild_id):
        return self.roles

    def get_bot_member(self, guild_id, bot_id):
        return {"roles": ["500"]}

    def get_channels(self, guild_id):
        return self.channels

    def create_role(self, guild_id, payload):
        self.writes.append(("role", payload))
        self.next_id += 1
        role = {"id": str(self.next_id), **payload}
        self.roles.append(role)
        return role

    def create_channel(self, guild_id, payload):
        self.writes.append(("channel", payload))
        self.next_id += 1
        channel = {"id": str(self.next_id), **payload}
        self.channels.append(channel)
        return channel


class BootstrapTests(unittest.TestCase):
    def test_discord_rate_limit_retries_after_requested_delay(self):
        error = HTTPError(
            "https://discord.com/api/v10/users/@me", 429, "rate limited",
            {"Retry-After": "0.25"}, BytesIO(b'{"retry_after":0.25}'),
        )

        class Response:
            def __enter__(self):
                return BytesIO(b'{"id":"123"}')

            def __exit__(self, *_args):
                pass

        with patch("deploy.bootstrap_dev_server.urlopen", side_effect=[error, Response()]) as request, patch("deploy.bootstrap_dev_server.time.sleep") as sleep:
            self.assertEqual(DiscordAPI("dev-token").get_bot_user(), {"id": "123"})
        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(0.25)

    def test_blueprint_selects_only_safe_resources(self):
        blueprint = build_blueprint(source_export())
        self.assertEqual(tuple(blueprint["roles"]), ROLES)
        self.assertNotIn("ticket-someone", str(blueprint))
        self.assertNotIn("permissions", str(blueprint))

    def test_refuses_production_guild_and_bot_before_writes(self):
        for target, bot_id in ((SOURCE_GUILD, "555555555555555555"), (DEV_GUILD, PRODUCTION_BOT_ID)):
            api = FakeAPI(bot_id=bot_id)
            with self.subTest(target=target, bot_id=bot_id):
                with self.assertRaises(BootstrapError):
                    bootstrap(source_export(), api, target, apply=True)
                self.assertEqual(api.writes, [])

    def test_dry_run_makes_no_writes(self):
        api = FakeAPI()
        result = bootstrap(source_export(), api, DEV_GUILD, apply=False)
        self.assertEqual(api.writes, [])
        self.assertEqual(len(result["planned"]), 15)

    def test_apply_creates_fresh_ids_without_admin_permissions_or_member_overwrites(self):
        api = FakeAPI()
        result = bootstrap(source_export(), api, DEV_GUILD, apply=True)
        self.assertEqual(len(api.writes), 15)
        self.assertNotEqual(result["ids"]["STAFF_ROLE_ID"], "100")
        self.assertEqual(result["ids"]["HOME_GUILD_ID"], DEV_GUILD)
        self.assertTrue(all(int(payload.get("permissions", "0")) & 8 == 0 for kind, payload in api.writes if kind == "role"))
        self.assertTrue(all(
            overwrite["type"] == 0 or overwrite["id"] == api.bot_id
            for kind, payload in api.writes if kind == "channel"
            for overwrite in payload.get("permission_overwrites", [])
        ))

        again = bootstrap(source_export(), api, DEV_GUILD, apply=True)
        self.assertEqual(len(api.writes), 15)
        self.assertEqual(again["ids"], result["ids"])

    def test_ambiguous_role_name_stops_before_writes(self):
        api = FakeAPI(roles=[{"id": "12", "name": "Staff"}, {"id": "13", "name": "Staff"}])
        with self.assertRaises(BootstrapError):
            bootstrap(source_export(), api, DEV_GUILD, apply=True)
        self.assertEqual(api.writes, [])

    def test_existing_admin_staff_role_is_rejected(self):
        api = FakeAPI(roles=[{"id": "12", "name": "Staff", "permissions": "8"}])
        with self.assertRaises(BootstrapError):
            bootstrap(source_export(), api, DEV_GUILD, apply=True)
        self.assertEqual(api.writes, [])

    def test_existing_privileged_or_managed_role_is_rejected(self):
        for role in (
            {"id": "12", "name": "Verified", "permissions": str(1 << 28)},
            {"id": "12", "name": "Verified", "permissions": "0", "managed": True},
        ):
            api = FakeAPI(roles=[role])
            with self.subTest(role=role):
                with self.assertRaises(BootstrapError):
                    bootstrap(source_export(), api, DEV_GUILD, apply=True)
                self.assertEqual(api.writes, [])

    def test_reused_role_above_bot_is_rejected(self):
        api = FakeAPI(roles=[{"id": "12", "name": "Verified", "permissions": "0", "position": 200}])
        with self.assertRaises(BootstrapError):
            bootstrap(source_export(), api, DEV_GUILD, apply=False)
        self.assertEqual(api.writes, [])

    def test_ambiguous_channel_name_is_rejected_before_writes(self):
        api = FakeAPI(channels=[
            {"id": "12", "name": "discord-applications", "type": 0},
            {"id": "13", "name": "discord-applications", "type": 0},
        ])
        with self.assertRaises(BootstrapError):
            bootstrap(source_export(), api, DEV_GUILD, apply=True)
        self.assertEqual(api.writes, [])

    def test_public_reused_review_channel_stops_before_any_write(self):
        api = FakeAPI(channels=[
            {"id": "12", "name": "Dev Applications", "type": 4, "permission_overwrites": []},
            {"id": "13", "name": "discord-applications", "type": 0, "parent_id": "12", "permission_overwrites": []},
        ])
        with self.assertRaises(BootstrapError):
            bootstrap(source_export(), api, DEV_GUILD, apply=True)
        self.assertEqual(api.writes, [])

    def test_wrong_parent_is_reported_in_dry_run(self):
        api = FakeAPI(channels=[
            {"id": "12", "name": "Dev Applications", "type": 4},
            {"id": "13", "name": "ticket-logs", "type": 0, "parent_id": "88"},
        ])
        with self.assertRaises(BootstrapError):
            bootstrap(source_export(), api, DEV_GUILD, apply=False)
        self.assertEqual(api.writes, [])


if __name__ == "__main__":
    unittest.main()
