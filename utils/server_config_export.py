"""Read-only Discord guild configuration inventory for administrators."""

import json
import re
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_BASE = "https://discord.com/api/v10"
SECTION_PATHS = {
    "guild": "/guilds/{guild_id}",
    "roles": "/guilds/{guild_id}/roles",
    "channels": "/guilds/{guild_id}/channels",
    "onboarding": "/guilds/{guild_id}/onboarding",
    "welcome_screen": "/guilds/{guild_id}/welcome-screen",
    "auto_moderation_rules": "/guilds/{guild_id}/auto-moderation/rules",
}
GUILD_FIELDS = {
    "id", "name", "description", "features", "verification_level",
    "explicit_content_filter", "default_message_notifications", "mfa_level",
    "nsfw_level", "system_channel_id", "system_channel_flags",
    "rules_channel_id", "public_updates_channel_id", "safety_alerts_channel_id",
    "afk_channel_id", "afk_timeout", "preferred_locale", "premium_tier",
    "approximate_member_count", "max_members", "max_presences",
}
WEBHOOK_URL = re.compile(
    r"https?://(?:canary\.|ptb\.)?discord(?:app)?\.com/api(?:/v\d+)?/webhooks/\d+/[^\s\"'<>]+",
    re.IGNORECASE,
)
INVITE_URL = re.compile(
    r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/[^\s\"'<>]+",
    re.IGNORECASE,
)


class ExportTooLarge(ValueError):
    """The JSON exceeds Discord's attachment limit for this interaction."""


def serialize_export(inventory: dict, max_bytes: int) -> bytes:
    data = json.dumps(inventory, indent=2, ensure_ascii=False).encode("utf-8")
    if len(data) > max_bytes:
        raise ExportTooLarge("Server configuration export exceeds attachment limit")
    return data


def _redact(value, bot_token: str):
    if isinstance(value, str):
        value = value.replace(bot_token, "[redacted bot token]")
        return INVITE_URL.sub("[redacted invite]", WEBHOOK_URL.sub("[redacted webhook]", value))
    if isinstance(value, list):
        return [_redact(item, bot_token) for item in value]
    if isinstance(value, dict):
        return {key: _redact(item, bot_token) for key, item in value.items()}
    return value


def fetch_server_config(guild_id: str, token: str) -> dict:
    """Fetch selected guild settings, keeping failures isolated by section."""
    if not guild_id.isdecimal() or not guild_id:
        raise ValueError("Invalid guild ID")
    if not token:
        raise ValueError("Bot token is missing")

    sections = {}
    for name, path in SECTION_PATHS.items():
        request = Request(
            API_BASE + path.format(guild_id=guild_id),
            headers={"Authorization": f"Bot {token}", "User-Agent": "Rentron server config export"},
            method="GET",
        )
        try:
            with urlopen(request, timeout=15) as response:
                data = json.load(response)
            if name == "guild" and isinstance(data, dict):
                data = {key: value for key, value in data.items() if key in GUILD_FIELDS}
            sections[name] = {"ok": True, "data": _redact(data, token)}
        except HTTPError as exc:
            sections[name] = {"ok": False, "status": exc.code, "error": "HTTP error"}
            exc.close()
        except (URLError, TimeoutError, OSError, HTTPException):
            sections[name] = {"ok": False, "error": "Network error"}
        except (ValueError, UnicodeError):
            sections[name] = {"ok": False, "error": "Invalid JSON response"}

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "guild_id": guild_id,
        "sections": sections,
    }
