import unittest
from unittest.mock import patch

from deploy.dev_entrypoint import DevConfigError, main, validate_dev_identity


class DevEntrypointTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "HOME_GUILD_ID": "1580067605975269486",
            "GUILD_ID": "1580067605975269486",
            "DEV_BOT_USER_ID": "1580067978396049500",
            "DISCORD_BOT_TOKEN": "dev-token",
        }

    def test_accepts_matching_separate_identity(self):
        validate_dev_identity(self.config, "1580067978396049500", ["1580067605975269486"])

    def test_rejects_another_bot_and_guild_even_when_env_matches(self):
        config = dict(self.config, HOME_GUILD_ID="999999999999999999", GUILD_ID="999999999999999999", DEV_BOT_USER_ID="555555555555555555")
        with self.assertRaises(DevConfigError):
            validate_dev_identity(config, "555555555555555555", ["999999999999999999"])

    def test_rejects_production_bot_even_if_expected_id_is_changed(self):
        changed = dict(self.config, DEV_BOT_USER_ID="1435414302730489896")
        with self.assertRaises(DevConfigError):
            validate_dev_identity(changed, "1435414302730489896", ["1580067605975269486"])

    def test_rejects_production_guild_and_mismatched_token(self):
        with self.assertRaises(DevConfigError):
            validate_dev_identity(dict(self.config, HOME_GUILD_ID="663035397416419351"), "1580067978396049500", ["663035397416419351"])
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "1435414302730489896", ["1580067605975269486"])

    def test_rejects_missing_token_or_mismatched_guild(self):
        with self.assertRaises(DevConfigError):
            validate_dev_identity(dict(self.config, DISCORD_BOT_TOKEN=""), "1580067978396049500", ["1580067605975269486"])
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "1580067978396049500", ["888888888888888888"])

    def test_rejects_dev_bot_installed_in_production_or_another_server(self):
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "1580067978396049500", ["1580067605975269486", "663035397416419351"])
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "1580067978396049500", ["1580067605975269486", "888888888888888888"])

    def test_check_only_validates_identity_without_starting_bot(self):
        responses = [
            {"id": "1580067978396049500"},
            [{"id": "1580067605975269486"}],
        ]
        with patch.dict("os.environ", self.config), patch("sys.argv", ["dev_entrypoint.py", "--check-only"]), patch("deploy.dev_entrypoint._get_json", side_effect=responses) as get_json, patch("deploy.dev_entrypoint.os.execv") as execv:
            self.assertEqual(main(), 0)
        self.assertEqual(get_json.call_count, 2)
        execv.assert_not_called()


if __name__ == "__main__":
    unittest.main()
