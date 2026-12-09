"""Fail closed on dev bot/guild identity before opening the Discord gateway."""

import json
import os
import sys
from collections.abc import Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PRODUCTION_GUILD_ID = "663035397416419351"
PRODUCTION_BOT_ID = "1435414302730489896"
API_BASE = "https://discord.com/api/v10"


class DevConfigError(Exception):
    """The dev container configuration could reach production."""


def validate_dev_identity(config: Mapping[str, str], actual_bot_id: str, actual_guild_ids: list[str]) -> None:
    target = config.get("HOME_GUILD_ID", "")
    expected_bot = config.get("DEV_BOT_USER_ID", "")
    if not config.get("DISCORD_BOT_TOKEN"):
        raise DevConfigError("Development bot token is missing")
    if not target.isdecimal() or target in ("0", PRODUCTION_GUILD_ID):
        raise DevConfigError("HOME_GUILD_ID must identify the separate dev server")
    if not expected_bot.isdecimal() or expected_bot in ("0", PRODUCTION_BOT_ID):
        raise DevConfigError("DEV_BOT_USER_ID must identify the separate dev bot")
    if actual_bot_id != expected_bot or actual_bot_id == PRODUCTION_BOT_ID:
        raise DevConfigError("Token belongs to a different bot")
    if set(actual_guild_ids) != {target}:
        raise DevConfigError("Dev bot must belong only to the configured dev server")
    other_guild = config.get("GUILD_ID", "0")
    if other_guild not in ("0", target):
        raise DevConfigError("GUILD_ID differs from HOME_GUILD_ID")


def _get_json(path: str, token: str) -> dict:
    request = Request(
        API_BASE + path,
        headers={"Authorization": f"Bot {token}", "User-Agent": "Rentron dev identity check"},
    )
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        raise DevConfigError(f"Discord identity check returned HTTP {status}") from None
    except (URLError, TimeoutError, OSError):
        raise DevConfigError("Discord identity check could not reach the API") from None


def main() -> int:
    config = os.environ
    token = config.get("DISCORD_BOT_TOKEN", "")
    try:
        if not token:
            raise DevConfigError("Development bot token is missing")
        bot_user = _get_json("/users/@me", token)
        target = config.get("HOME_GUILD_ID", "")
        if not target.isdecimal() or target in ("0", PRODUCTION_GUILD_ID):
            raise DevConfigError("HOME_GUILD_ID must identify the separate dev server")
        guilds = _get_json("/users/@me/guilds", token)
        validate_dev_identity(config, str(bot_user["id"]), [str(guild["id"]) for guild in guilds])
    except (DevConfigError, KeyError, ValueError) as exc:
        print(f"Dev startup blocked: {exc}", file=sys.stderr)
        return 1
    print(f"Dev bot identity verified for guild {target}.")
    os.execv(sys.executable, [sys.executable, "/app/deploy/entrypoint.py"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
