"""Create a small, isolated Discord guild fixture from a Rentron export.

Dry-run is the default. The only write path requires ``--apply`` and a dev bot
token in the environment. No production role permissions or member data are
copied from the source export.
"""

import argparse
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PRODUCTION_GUILD_ID = "663035397416419351"
PRODUCTION_BOT_ID = "1435414302730489896"
API_BASE = "https://discord.com/api/v10"
ROLE_NAMES = (
    "Staff", "Pending Application", "Verified", "Army", "Navy", "Air Force",
    "Marines", "Coast Guard", "Space Force", "Family",
)
SOURCE_CHANNEL_NAMES = ("discord-applications", "ticket-logs")
VIEW_CHANNEL = 1 << 10
SEND_MESSAGES = 1 << 11
READ_MESSAGE_HISTORY = 1 << 16
CHANNEL_SPECS = (
    ("Dev Applications", 4, None, "staff"),
    ("start-here", 0, None, "public"),
    ("general-dev", 0, None, "verified"),
    ("discord-applications", 0, "Dev Applications", "staff"),
    ("ticket-logs", 0, "Dev Applications", "staff"),
)
ROLE_ENV_NAMES = {
    "Staff": "STAFF_ROLE_ID",
    "Pending Application": "PENDING_ROLE_ID",
    "Verified": "VERIFIED_ROLE_ID",
    "Army": "ARMY_ROLE_ID",
    "Navy": "NAVY_ROLE_ID",
    "Air Force": "AIR_FORCE_ROLE_ID",
    "Marines": "MARINES_ROLE_ID",
    "Coast Guard": "COAST_GUARD_ROLE_ID",
    "Space Force": "SPACE_FORCE_ROLE_ID",
    "Family": "FAMILY_ROLE_ID",
}


class BootstrapError(Exception):
    """The target or source is unsafe or incomplete for bootstrap."""


class DiscordAPI:
    def __init__(self, token: str):
        if not token:
            raise BootstrapError("DISCORD_BOT_TOKEN is required")
        self.token = token

    def request(self, method: str, path: str, payload: dict | None = None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            API_BASE + path,
            data=body,
            headers={
                "Authorization": f"Bot {self.token}",
                "User-Agent": "Rentron dev server bootstrap",
                "Content-Type": "application/json",
            },
            method=method,
        )
        for attempt in range(6):
            try:
                with urlopen(request, timeout=30) as response:
                    return json.load(response)
            except HTTPError as exc:
                status = exc.code
                if status == 429 and attempt < 5:
                    try:
                        delay = float(exc.headers.get("Retry-After", ""))
                    except (TypeError, ValueError):
                        try:
                            delay = float(json.load(exc).get("retry_after", 1))
                        except (ValueError, TypeError, OSError):
                            delay = 1
                    finally:
                        exc.close()
                    time.sleep(min(max(delay, 0.1), 60))
                    continue
                exc.close()
                raise BootstrapError(f"Discord API returned HTTP {status} for {method} {path}") from None
            except (URLError, TimeoutError, OSError):
                raise BootstrapError(f"Discord API network error for {method} {path}") from None

    def get_bot_user(self):
        return self.request("GET", "/users/@me")

    def get_guild(self, guild_id):
        return self.request("GET", f"/guilds/{guild_id}")

    def get_roles(self, guild_id):
        return self.request("GET", f"/guilds/{guild_id}/roles")

    def get_bot_member(self, guild_id, bot_id):
        return self.request("GET", f"/guilds/{guild_id}/members/{bot_id}")

    def get_channels(self, guild_id):
        return self.request("GET", f"/guilds/{guild_id}/channels")

    def create_role(self, guild_id, payload):
        return self.request("POST", f"/guilds/{guild_id}/roles", payload)

    def create_channel(self, guild_id, payload):
        return self.request("POST", f"/guilds/{guild_id}/channels", payload)


def _one_by_name(items: list[dict], name: str, kind: str) -> dict | None:
    matches = [item for item in items if item.get("name") == name]
    if len(matches) > 1:
        raise BootstrapError(f"Ambiguous {kind} name: {name}")
    return matches[0] if matches else None


def build_blueprint(export: dict) -> dict:
    sections = export.get("sections", {})
    for section in ("roles", "channels"):
        if not sections.get(section, {}).get("ok"):
            raise BootstrapError(f"Source export lacks a successful {section} section")
    source_roles = sections["roles"]["data"]
    source_channels = sections["channels"]["data"]
    roles = {}
    for name in ROLE_NAMES:
        role = _one_by_name(source_roles, name, "source role")
        if role is None:
            raise BootstrapError(f"Missing source role: {name}")
        roles[name] = str(role["id"])
    channels = {}
    for name in SOURCE_CHANNEL_NAMES:
        channel = _one_by_name(source_channels, name, "source channel")
        if channel is None or channel.get("type") != 0:
            raise BootstrapError(f"Missing source text channel: {name}")
        channels[name] = str(channel["id"])
    return {"source_guild_id": str(export.get("guild_id", "")), "roles": roles, "channels": channels}


def _overwrites(scope: str, guild_id: str, roles: dict[str, str], bot_id: str) -> list[dict]:
    if scope == "public":
        return []
    entries = [{"id": guild_id, "type": 0, "allow": "0", "deny": str(VIEW_CHANNEL)}]
    allowed = ("Staff", "Verified") if scope == "verified" else ("Staff",)
    for name in allowed:
        entries.append({
            "id": roles[name], "type": 0,
            "allow": str(VIEW_CHANNEL | SEND_MESSAGES | READ_MESSAGE_HISTORY), "deny": "0",
        })
    entries.append({
        "id": bot_id, "type": 1,
        "allow": str(VIEW_CHANNEL | SEND_MESSAGES | READ_MESSAGE_HISTORY), "deny": "0",
    })
    return entries


def _channel_payload(spec, guild_id: str, role_ids: dict[str, str], category_id: str | None, bot_id: str) -> dict:
    name, channel_type, parent_name, scope = spec
    payload = {"name": name, "type": channel_type, "permission_overwrites": _overwrites(scope, guild_id, role_ids, bot_id)}
    if parent_name:
        payload["parent_id"] = category_id
    return payload


def _normalized_overwrites(overwrites: list[dict]) -> set[tuple[str, int, int, int]]:
    return {
        (str(item["id"]), int(item["type"]), int(item.get("allow", 0)), int(item.get("deny", 0)))
        for item in overwrites
    }


def bootstrap(export: dict, api, target_guild_id: str, *, apply: bool = False) -> dict:
    blueprint = build_blueprint(export)
    if not target_guild_id.isdecimal() or target_guild_id in (PRODUCTION_GUILD_ID, blueprint["source_guild_id"]):
        raise BootstrapError("Target must be a different numeric development guild ID")
    bot_id = str(api.get_bot_user()["id"])
    if bot_id == PRODUCTION_BOT_ID:
        raise BootstrapError("Production bot token cannot bootstrap the development guild")
    guild = api.get_guild(target_guild_id)
    if str(guild["id"]) != target_guild_id:
        raise BootstrapError("Discord returned a different target guild")
    existing_roles = api.get_roles(target_guild_id)
    existing_channels = api.get_channels(target_guild_id)
    member = api.get_bot_member(target_guild_id, bot_id)
    bot_role_ids = {str(role_id) for role_id in member.get("roles", [])}
    bot_roles = [role for role in existing_roles if str(role.get("id")) in bot_role_ids]
    if not bot_roles or not any(int(role.get("permissions", "0")) & 8 for role in bot_roles):
        raise BootstrapError("Dev bot needs Administrator permission for initial bootstrap")
    bot_top_position = max(int(role.get("position", 0)) for role in bot_roles)

    # Resolve every name before any writes so ambiguous targets fail atomically.
    found_roles = {name: _one_by_name(existing_roles, name, "target role") for name in ROLE_NAMES}
    for name, role in found_roles.items():
        if role and (int(role.get("permissions", "0")) != 0 or role.get("managed", False)):
            raise BootstrapError(f"Target role {name} has permissions or is managed")
        if role and int(role.get("position", 0)) >= bot_top_position:
            raise BootstrapError(f"Target role {name} is above the dev bot role")
    found_channels = {spec[0]: _one_by_name(existing_channels, spec[0], "target channel") for spec in CHANNEL_SPECS}
    for name, channel_type, _, _ in CHANNEL_SPECS:
        if found_channels[name] and found_channels[name].get("type") != channel_type:
            raise BootstrapError(f"Target channel {name} has a different type")
    existing_category = found_channels["Dev Applications"]
    existing_category_id = str(existing_category["id"]) if existing_category else None
    known_role_ids = {name: str(role["id"]) for name, role in found_roles.items() if role is not None}
    for spec in CHANNEL_SPECS:
        name, _, parent_name, scope = spec
        channel = found_channels[name]
        if channel is None:
            continue
        if parent_name:
            if existing_category_id is None or str(channel.get("parent_id")) != existing_category_id:
                raise BootstrapError(f"Target channel {name} is in another category")
        elif channel.get("parent_id") is not None:
            raise BootstrapError(f"Target channel {name} must be top level")
        required_roles = ("Staff", "Verified") if scope == "verified" else (("Staff",) if scope == "staff" else ())
        if any(role_name not in known_role_ids for role_name in required_roles):
            raise BootstrapError(f"Cannot verify permissions for existing channel {name} before its roles exist")
        expected = _channel_payload(spec, target_guild_id, known_role_ids, existing_category_id, bot_id)
        if _normalized_overwrites(channel.get("permission_overwrites", [])) != _normalized_overwrites(expected["permission_overwrites"]):
            raise BootstrapError(f"Target channel {name} has different permission overwrites")

    planned = [
        {"kind": "role", "name": name} for name in ROLE_NAMES if found_roles[name] is None
    ] + [
        {"kind": "channel", "name": spec[0]} for spec in CHANNEL_SPECS if found_channels[spec[0]] is None
    ]
    if not apply:
        return {"target_guild_id": target_guild_id, "target_name": guild.get("name"), "planned": planned}

    role_ids = {}
    source_to_dev = {}
    for name in ROLE_NAMES:
        role = found_roles[name]
        if role is None:
            role = api.create_role(target_guild_id, {"name": name, "permissions": "0", "mentionable": False})
        role_ids[name] = str(role["id"])
        source_to_dev[blueprint["roles"][name]] = str(role["id"])

    category_id = None
    channel_ids = {}
    for spec in CHANNEL_SPECS:
        name, _, parent_name, _ = spec
        payload = _channel_payload(spec, target_guild_id, role_ids, category_id, bot_id)
        channel = found_channels[name]
        if channel is not None:
            if parent_name and str(channel.get("parent_id")) != category_id:
                raise BootstrapError(f"Target channel {name} is in another category")
        else:
            channel = api.create_channel(target_guild_id, payload)
        channel_ids[name] = str(channel["id"])
        if name == "Dev Applications":
            category_id = str(channel["id"])
        if name in blueprint["channels"]:
            source_to_dev[blueprint["channels"][name]] = str(channel["id"])

    ids = {"HOME_GUILD_ID": target_guild_id, "GUILD_ID": target_guild_id}
    ids.update({env_name: role_ids[name] for name, env_name in ROLE_ENV_NAMES.items()})
    ids.update({
        "STAFF_REVIEW_CHANNEL_ID": channel_ids["discord-applications"],
        "TICKET_CATEGORY_ID": category_id,
        "TICKET_LOG_CHANNEL_ID": channel_ids["ticket-logs"],
        "APPLICATION_FOLLOWUP_CATEGORY_ID": category_id,
        "WELCOME_CHANNEL_ID": channel_ids["start-here"],
    })
    return {"target_guild_id": target_guild_id, "ids": ids, "source_to_dev": source_to_dev, "planned": planned}


def write_outputs(result: dict, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    mapping_path = output_dir / "dev-id-map.json"
    env_path = output_dir / "dev-ids.env"
    mapping_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    env_path.write_text("".join(f"{key}={value}\n" for key, value in result["ids"].items()), encoding="utf-8")
    os.chmod(mapping_path, 0o600)
    os.chmod(env_path, 0o600)
    return mapping_path, env_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_export", type=Path)
    parser.add_argument("--guild-id", required=True, help="New development Discord server ID")
    parser.add_argument("--output-dir", type=Path, help="Private directory for dev ID mapping (required with --apply)")
    parser.add_argument("--apply", action="store_true", help="Create missing resources in the dev server")
    args = parser.parse_args()
    if args.apply and args.output_dir is None:
        parser.error("--output-dir is required with --apply")
    try:
        export = json.loads(args.source_export.read_text(encoding="utf-8"))
        result = bootstrap(export, DiscordAPI(os.getenv("DISCORD_BOT_TOKEN", "")), args.guild_id, apply=args.apply)
        if args.apply:
            mapping_path, env_path = write_outputs(result, args.output_dir)
            print(f"Created/reused {len(result['planned'])} resources in dev guild {args.guild_id}.")
            print(f"ID map: {mapping_path}")
            print(f"Environment IDs: {env_path}")
        else:
            print(json.dumps(result, indent=2))
            print("Dry run only. Pass --apply and --output-dir to create the listed resources.")
        return 0
    except (BootstrapError, OSError, ValueError, KeyError) as exc:
        print(f"Bootstrap stopped: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
