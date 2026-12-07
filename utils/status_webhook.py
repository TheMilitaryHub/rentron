"""Small, credential-safe Discord webhook notifications for Rentron status."""

import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class WebhookError(Exception):
    """A status notification failed; messages never include the webhook token."""


def validate_webhook_url(url):
    try:
        parts = urlsplit(url or "")
        port = parts.port
    except ValueError:
        raise WebhookError("Discord status webhook URL is missing or invalid") from None
    if (
        parts.scheme != "https"
        or parts.hostname != "discord.com"
        or port is not None
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or not re.fullmatch(r"/api/(?:v\d+/)?webhooks/\d+/[A-Za-z0-9._-]+", parts.path)
    ):
        raise WebhookError("Discord status webhook URL is missing or invalid")
    return url


def build_payload(event, image):
    if event not in {"startup", "deploy"}:
        raise WebhookError("Unknown status event")
    match = re.search(r":sha-([0-9a-f]{40})$", image or "")
    if not match:
        raise WebhookError("Release image SHA is missing or invalid")
    label = "Bot started and ready" if event == "startup" else "Production deploy healthy"
    return {
        "content": f"Rentron: {label} (`{match.group(1)[:12]}`).",
        "allowed_mentions": {"parse": []},
    }


def send_status_webhook(url, event, image, timeout=5):
    validate_webhook_url(url)
    payload = json.dumps(build_payload(event, image)).encode("utf-8")
    request = Request(
        url + "?wait=true",
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "Rentron-status/1"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status not in (200, 204):
                raise WebhookError(f"Discord status webhook returned HTTP {response.status}")
    except HTTPError as exc:
        raise WebhookError(f"Discord status webhook returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError):
        raise WebhookError("Discord status webhook request failed") from None


def send_from_environment(event):
    send_status_webhook(
        os.getenv("DISCORD_STATUS_WEBHOOK_URL", ""),
        event,
        os.getenv("RENTRON_IMAGE", ""),
    )


def main():
    try:
        if len(sys.argv) != 2:
            raise WebhookError("Use check or deploy")
        if sys.argv[1] == "check":
            validate_webhook_url(os.getenv("DISCORD_STATUS_WEBHOOK_URL", ""))
        elif sys.argv[1] == "deploy":
            send_from_environment("deploy")
        else:
            raise WebhookError("Use check or deploy")
    except WebhookError as exc:
        print(f"Status notification: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
