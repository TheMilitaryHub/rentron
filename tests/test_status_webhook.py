import importlib.util
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


class StatusWebhookTests(unittest.TestCase):
    def _module(self):
        self.assertIsNotNone(importlib.util.find_spec("utils.status_webhook"))
        from utils import status_webhook
        return status_webhook

    def test_accepts_only_discord_incoming_webhook_urls(self):
        module = self._module()
        good = "https://discord.com/api/webhooks/123456789/secret-token"
        self.assertEqual(module.validate_webhook_url(good), good)
        for bad in (
            "http://discord.com/api/webhooks/123/token",
            "https://example.com/api/webhooks/123/token",
            "https://discord.com.evil.test/api/webhooks/123/token",
            "https://discord.com/api/webhooks/123/token?thread_id=1",
            "https://discord.com:invalid/api/webhooks/123/token",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(module.WebhookError):
                    module.validate_webhook_url(bad)

    def test_startup_and_deploy_messages_use_sha_without_mentions(self):
        module = self._module()
        image = "ghcr.io/themilitaryhub/rentron:sha-" + "a" * 40
        for event in ("startup", "deploy"):
            with self.subTest(event=event):
                payload = module.build_payload(event, image)
                self.assertIn("aaaaaaa", payload["content"])
                self.assertEqual(payload["allowed_mentions"], {"parse": []})
                self.assertNotIn("@everyone", payload["content"])

    def test_http_error_does_not_expose_webhook_token(self):
        module = self._module()
        url = "https://discord.com/api/webhooks/123456789/secret-token"
        error = HTTPError(url, 404, "Not Found", {}, None)
        with patch("utils.status_webhook.urlopen", side_effect=error):
            with self.assertRaises(module.WebhookError) as caught:
                module.send_status_webhook(url, "deploy", "rentron:sha-" + "b" * 40)
        self.assertNotIn("secret-token", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
