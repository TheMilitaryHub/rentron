import json
from http.client import IncompleteRead
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from utils import server_config_export as export


class FakeResponse:
    def __init__(self, data):
        self.data = json.dumps(data).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.data


class ServerConfigExportTests(unittest.TestCase):
    def test_fetches_each_section_with_bot_auth(self):
        values = {
            "guild": {"id": "123", "name": "TMH", "verification_level": 2, "vanity_url_code": "TMH"},
            "roles": [{"id": "1", "name": "Staff"}],
            "channels": [{"id": "2", "name": "private", "permission_overwrites": []}],
            "onboarding": {"enabled": False, "prompts": []},
            "welcome_screen": {"description": "Welcome"},
            "auto_moderation_rules": [],
        }
        requests = []

        def fake_urlopen(request, timeout):
            requests.append((request.full_url, request.get_header("Authorization"), timeout))
            section = next(name for name, path in export.SECTION_PATHS.items() if request.full_url.endswith(path.format(guild_id="123")))
            return FakeResponse(values[section])

        with patch.object(export, "urlopen", side_effect=fake_urlopen):
            result = export.fetch_server_config("123", "secret-token")

        self.assertEqual(set(result["sections"]), set(values))
        self.assertEqual(result["sections"]["roles"]["data"], values["roles"])
        self.assertNotIn("vanity_url_code", result["sections"]["guild"]["data"])
        self.assertEqual(len(requests), len(values))
        self.assertTrue(all(auth == "Bot secret-token" for _, auth, _ in requests))
        self.assertNotIn("secret-token", json.dumps(result))

    def test_one_forbidden_section_does_not_stop_export(self):
        def fake_urlopen(request, timeout):
            if request.full_url.endswith("/onboarding"):
                raise HTTPError(request.full_url, 403, "Forbidden", {}, None)
            return FakeResponse([])

        with patch.object(export, "urlopen", side_effect=fake_urlopen):
            result = export.fetch_server_config("123", "secret-token")

        self.assertEqual(result["sections"]["onboarding"], {"ok": False, "status": 403, "error": "HTTP error"})
        self.assertTrue(result["sections"]["roles"]["ok"])

    def test_network_error_does_not_expose_token(self):
        with patch.object(export, "urlopen", side_effect=URLError("secret-token")):
            result = export.fetch_server_config("123", "secret-token")
        self.assertEqual(result["sections"]["roles"]["error"], "Network error")
        self.assertNotIn("secret-token", json.dumps(result))

    def test_rejects_invalid_guild_id(self):
        with self.assertRaises(ValueError):
            export.fetch_server_config("123/../../users", "secret-token")

    def test_redacts_invite_and_webhook_urls_in_all_sections(self):
        def fake_urlopen(request, timeout):
            return FakeResponse({
                "topic": "Join discord.gg/TMH and use https://discord.com/api/webhooks/123/secret-token; bot bot-token",
                "nested": ["https://discord.com/invite/TMH?ref=abc"],
            })

        with patch.object(export, "urlopen", side_effect=fake_urlopen):
            result = export.fetch_server_config("123", "bot-token")

        serialized = json.dumps(result)
        self.assertNotIn("discord.gg/TMH", serialized)
        self.assertNotIn("secret-token", serialized)
        self.assertNotIn("bot-token", serialized)
        self.assertNotIn("discord.com/invite/TMH", serialized)
        self.assertIn("[redacted invite]", serialized)
        self.assertIn("[redacted webhook]", serialized)

    def test_incomplete_response_does_not_stop_later_sections(self):
        def fake_urlopen(request, timeout):
            if request.full_url.endswith("/onboarding"):
                raise IncompleteRead(b"partial")
            return FakeResponse([])

        with patch.object(export, "urlopen", side_effect=fake_urlopen):
            result = export.fetch_server_config("123", "bot-token")

        self.assertEqual(result["sections"]["onboarding"]["error"], "Network error")
        self.assertTrue(result["sections"]["auto_moderation_rules"]["ok"])

    def test_export_size_is_checked_before_upload(self):
        inventory = {"sections": {"channels": {"data": [{"name": "A" * 100}]}}}
        with self.assertRaises(export.ExportTooLarge):
            export.serialize_export(inventory, max_bytes=50)
        self.assertLess(len(export.serialize_export(inventory, max_bytes=500)), 500)


if __name__ == "__main__":
    unittest.main()
