import unittest

from deploy.mirror_dev_server import (
    MirrorError,
    automod_payload,
    channel_payload,
    classify_channels,
    comparable_channel_field,
    dev_newcomer_overwrites,
    mapped_overwrites,
    public_to_everyone,
    role_order_drift,
    role_payload,
    validate_export,
)


class MirrorPolicyTests(unittest.TestCase):
    def test_rejects_wrong_source_guild(self):
        with self.assertRaises(MirrorError):
            validate_export({"guild_id": "wrong", "sections": {}})

    def test_rejects_administrator_everyone_snapshot(self):
        source = {"guild_id": "663035397416419351", "sections": {
            key: {"ok": True, "data": [] if key in ("roles", "channels", "auto_moderation_rules") else {}}
            for key in ("guild", "roles", "channels", "onboarding", "welcome_screen", "auto_moderation_rules")}}
        source["sections"]["roles"]["data"] = [
            {"id": "663035397416419351", "name": "@everyone", "permissions": "8"}]
        with self.assertRaises(MirrorError):
            validate_export(source)

    def test_excludes_live_tickets_and_personal_archive_chats(self):
        channels = [
            {"id": "1", "name": "Archive", "type": 4},
            {"id": "2", "name": "Service member application tickets", "type": 4},
            {"id": "3", "name": "chat-with-person", "type": 0, "parent_id": "1", "permission_overwrites": [{"type": 1}]},
            {"id": "4", "name": "ticket-person", "type": 0, "parent_id": "2"},
            {"id": "5", "name": "rules", "type": 0, "permission_overwrites": [{"type": 1}]},
            {"id": "6", "name": "discord-applications", "type": 0, "parent_id": "2"},
            {"id": "7", "name": "private-person", "type": 0, "parent_id": "2",
             "permission_overwrites": [{"type": 1}]},
        ]
        included, skipped = classify_channels(channels)
        self.assertEqual({c["id"] for c in included}, {"1", "2", "5", "6"})
        self.assertEqual({c["id"] for c in skipped}, {"3", "4", "7"})

    def test_member_overwrites_dropped_and_roles_remapped(self):
        channel = {"permission_overwrites": [
            {"id": "10", "type": 0, "allow": "1024", "deny": "0"},
            {"id": "20", "type": 1, "allow": "1024", "deny": "0"},
        ]}
        self.assertEqual(mapped_overwrites(channel, {"10": "30"}), [
            {"id": "30", "type": 0, "allow": "1024", "deny": "0"},
        ])

    def test_unmapped_everyone_deny_fails_closed(self):
        channel = {"permission_overwrites": [{"id": "10", "type": 0, "allow": "0", "deny": "1024"}]}
        with self.assertRaises(MirrorError):
            mapped_overwrites(channel, {})

    def test_role_payload_preserves_permissions_without_icon_hash(self):
        source = {"name": "Staff", "permissions": "8", "color": 123,
                  "hoist": True, "mentionable": False, "icon": "image-hash"}
        self.assertEqual(role_payload(source), {"name": "Staff", "permissions": "8", "color": 123,
                                                "hoist": True, "mentionable": False})

    def test_channel_payload_remaps_parent_and_role(self):
        source = {"id": "1", "name": "staff", "type": 0, "parent_id": "2",
                  "topic": "test", "permission_overwrites": [
                      {"id": "10", "type": 0, "allow": "1024", "deny": "0"},
                      {"id": "20", "type": 1, "allow": "1024", "deny": "0"},
                  ]}
        payload = channel_payload(source, {"10": "30"}, {"2": "40"})
        self.assertEqual(payload["parent_id"], "40")
        self.assertEqual(payload["permission_overwrites"], [
            {"id": "30", "type": 0, "allow": "1024", "deny": "0"},
        ])

    def test_root_channel_clears_old_parent(self):
        payload = channel_payload({"id": "1", "name": "general", "type": 0}, {}, {})
        self.assertIsNone(payload["parent_id"])

    def test_automod_alert_requires_mapped_channel(self):
        rule = {"name": "test", "event_type": 1, "trigger_type": 1,
                "actions": [{"type": 2, "metadata": {"channel_id": "10"}}]}
        with self.assertRaises(MirrorError):
            automod_payload(rule, {})
        self.assertEqual(automod_payload(rule, {"10": "20"})["actions"][0]["metadata"]["channel_id"], "20")

    def test_forum_generated_ids_do_not_cause_false_drift(self):
        expected = [{"name": "Updates", "moderated": False}]
        actual = [{"id": "123", "name": "Updates", "moderated": False}]
        self.assertEqual(comparable_channel_field(actual, "available_tags"), expected)
        self.assertEqual(comparable_channel_field({"emoji_id": None, "emoji_name": "😀"},
                                                  "default_reaction_emoji"), {"emoji_name": "😀"})

    def test_welcome_channel_uses_own_overwrites_not_category(self):
        guild_id = "663035397416419351"
        category = {"id": "2", "name": "Private", "type": 4, "permission_overwrites": [
            {"id": guild_id, "type": 0, "allow": "0", "deny": "1024"}]}
        channel = {"id": "3", "name": "rules", "type": 0, "parent_id": "2",
                   "permission_overwrites": []}
        self.assertTrue(public_to_everyone(channel, [category, channel], "1024"))
        channel["permission_overwrites"] = [{"id": guild_id, "type": 0,
                                             "allow": "0", "deny": "1024"}]
        self.assertFalse(public_to_everyone(channel, [category, channel], "1024"))

    def test_dev_gate_survives_snapshot_replay(self):
        mapping = {"663035397416419351": "1580067605975269486",
                   "663038933789311016": "20"}
        channel = {"id": "1", "name": "new-public-channel", "type": 0,
                   "permission_overwrites": []}
        result = dev_newcomer_overwrites(channel, [], mapping, "1024")
        self.assertEqual(int(result[0]["deny"]) & 1024, 1024)
        self.assertEqual(int(result[1]["allow"]) & 1024, 1024)
        channel["permission_overwrites"] = [{"id": "663038933789311016", "type": 0,
                                             "allow": "0", "deny": "1024"}]
        result = dev_newcomer_overwrites(channel,
                                          [{"id": "20", "type": 0, "allow": "0", "deny": "1024"}],
                                          mapping, "1024")
        self.assertEqual(len(result), 2)
        by_id = {item["id"]: item for item in result}
        self.assertEqual(int(by_id["20"]["deny"]) & 1024, 1024)
        self.assertEqual(int(by_id["1580067605975269486"]["deny"]) & 1024, 1024)

    def test_role_order_drift_detects_tied_or_reversed_positions(self):
        source = [
            {"id": "1", "name": "low", "position": 1},
            {"id": "2", "name": "high", "position": 2},
        ]
        mapping = {"1": "10", "2": "20"}
        self.assertTrue(role_order_drift(source, [{"id": "10", "position": 1},
                                                  {"id": "20", "position": 1}], mapping))
        self.assertFalse(role_order_drift(source, [{"id": "10", "position": 1},
                                                   {"id": "20", "position": 2}], mapping))


if __name__ == "__main__":
    unittest.main()
