import unittest

from deploy.dev_entrypoint import DevConfigError, validate_dev_identity


class DevEntrypointTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "HOME_GUILD_ID": "999999999999999999",
            "GUILD_ID": "999999999999999999",
            "DEV_BOT_USER_ID": "555555555555555555",
            "DISCORD_BOT_TOKEN": "dev-token",
        }

    def test_accepts_matching_separate_identity(self):
        validate_dev_identity(self.config, "555555555555555555", ["999999999999999999"])

    def test_rejects_production_bot_even_if_expected_id_is_changed(self):
        changed = dict(self.config, DEV_BOT_USER_ID="1435414302730489896")
        with self.assertRaises(DevConfigError):
            validate_dev_identity(changed, "1435414302730489896", ["999999999999999999"])

    def test_rejects_production_guild_and_mismatched_token(self):
        with self.assertRaises(DevConfigError):
            validate_dev_identity(dict(self.config, HOME_GUILD_ID="663035397416419351"), "555555555555555555", ["663035397416419351"])
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "1435414302730489896", ["999999999999999999"])

    def test_rejects_missing_token_or_mismatched_guild(self):
        with self.assertRaises(DevConfigError):
            validate_dev_identity(dict(self.config, DISCORD_BOT_TOKEN=""), "555555555555555555", ["999999999999999999"])
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "555555555555555555", ["888888888888888888"])

    def test_rejects_dev_bot_installed_in_production_or_another_server(self):
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "555555555555555555", ["999999999999999999", "663035397416419351"])
        with self.assertRaises(DevConfigError):
            validate_dev_identity(self.config, "555555555555555555", ["999999999999999999", "888888888888888888"])


if __name__ == "__main__":
    unittest.main()
