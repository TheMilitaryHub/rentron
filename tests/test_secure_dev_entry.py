import unittest

from deploy.secure_dev_entry import (
    EntryError,
    has_apply_button,
    planned_overwrites,
    select_resources,
)


GUILD = "1580067605975269486"


class DevEntryTests(unittest.TestCase):
    def test_selects_exact_dev_defaults_and_verified_role(self):
        roles = [{"id": GUILD, "name": "@everyone"},
                 {"id": "20", "name": "Verified"}]
        channels = [{"id": "1", "name": "general", "type": 0},
                    {"id": "2", "name": "General", "type": 2},
                    {"id": "3", "name": "start-here", "type": 0},
                    {"id": "4", "name": "check-in", "type": 0},
                    {"id": "5", "name": "TTRPG Room 1", "type": 2},
                    {"id": "6", "name": "TTRPG Room 2", "type": 2},
                    {"id": "7", "name": "TTRPG Room 3", "type": 2}]
        found = select_resources(roles, channels)
        self.assertEqual(found["verified_id"], "20")
        self.assertEqual(found["general_text"]["id"], "1")

    def test_duplicate_general_refused(self):
        roles = [{"id": "20", "name": "Verified"}]
        channels = [{"id": "1", "name": "general", "type": 0},
                    {"id": "2", "name": "general", "type": 0}]
        with self.assertRaises(EntryError):
            select_resources(roles, channels)

    def test_general_is_hidden_from_everyone_and_open_to_verified(self):
        channel = {"permission_overwrites": [{"id": "other", "type": 0,
                                               "allow": "1", "deny": "0"}]}
        result = planned_overwrites(channel, GUILD, "20", "general_text")
        by_id = {x["id"]: x for x in result}
        self.assertEqual(int(by_id[GUILD]["deny"]) & 1024, 1024)
        self.assertEqual(int(by_id["20"]["allow"]) & 1024, 1024)
        self.assertIn("other", by_id)

    def test_start_here_is_read_only_for_everyone(self):
        result = planned_overwrites({}, GUILD, "20", "start_here")
        everyone = next(x for x in result if x["id"] == GUILD)
        self.assertEqual(int(everyone["allow"]) & 1024, 1024)
        self.assertEqual(int(everyone["deny"]) & 2048, 2048)

    def test_mirrored_public_channel_is_hidden_without_losing_other_denies(self):
        original = {"permission_overwrites": [{"id": GUILD, "type": 0,
                                                "allow": "64", "deny": "1048576"}]}
        result = planned_overwrites(original, GUILD, "20", "check_in")
        everyone = result[0]
        self.assertEqual(int(everyone["deny"]) & 1024, 1024)
        self.assertEqual(int(everyone["deny"]) & 1048576, 1048576)
        self.assertEqual(original["permission_overwrites"][0]["deny"], "1048576")

    def test_verified_can_still_see_ttrpg_without_bypassing_connect_deny(self):
        channel = {"permission_overwrites": [{"id": GUILD, "type": 0,
                                               "allow": "0", "deny": str(1 << 20)}]}
        result = planned_overwrites(channel, GUILD, "20", "ttrpg_1")
        by_id = {item["id"]: item for item in result}
        self.assertEqual(int(by_id[GUILD]["deny"]) & 1024, 1024)
        self.assertEqual(int(by_id[GUILD]["deny"]) & (1 << 20), 1 << 20)
        self.assertEqual(int(by_id["20"]["allow"]) & 1024, 1024)

    def test_detects_existing_apply_button(self):
        messages = [{"author": {"id": "1580067978396049500"},
                     "components": [{"components": [{"custom_id": "app:open"}]}]}]
        self.assertTrue(has_apply_button(messages))
        self.assertFalse(has_apply_button([{"author": {"id": "other"},
                                            "components": messages[0]["components"]}]))
        self.assertFalse(has_apply_button([{"author": {"id": "1580067978396049500"},
                                            "components": [{"components": [
                                                {"custom_id": "app:open", "disabled": True}]}]}]))
        self.assertFalse(has_apply_button([]))


if __name__ == "__main__":
    unittest.main()
