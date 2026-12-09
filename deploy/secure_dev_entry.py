"""Gate tmh_dev newcomers in start-here until their application is approved.

Dry-run by default. The tool only touches the dedicated dev guild's original
general text/voice channels and the bootstrap start-here channel.
"""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from deploy.mirror_dev_server import DEV_BOT_ID, DEV_GUILD_ID, DiscordAPI, _private_json


VIEW_CHANNEL = 1 << 10
SEND_MESSAGES = 1 << 11
READ_MESSAGE_HISTORY = 1 << 16
CONNECT = 1 << 20
SPEAK = 1 << 21
CREATE_PUBLIC_THREADS = 1 << 35
CREATE_PRIVATE_THREADS = 1 << 36
SEND_MESSAGES_IN_THREADS = 1 << 38

APPLY_MESSAGE = (
    "Welcome to TMH Dev. Complete the verification in your DMs, then press "
    "**Apply** below to start your application. Staff will review it before "
    "you receive access to the rest of the server."
)


class EntryError(Exception):
    """The development entry gate cannot be installed safely."""


def _one(items, name, kind):
    matches = [item for item in items if item.get("name") == name]
    if len(matches) != 1:
        raise EntryError(f"Expected exactly one {kind} named {name}")
    return matches[0]


def select_resources(roles, channels):
    verified = _one(roles, "Verified", "role")
    found = {
        "verified_id": str(verified["id"]),
        "general_text": _one(channels, "general", "channel"),
        "general_voice": _one(channels, "General", "channel"),
        "start_here": _one(channels, "start-here", "channel"),
        "check_in": _one(channels, "check-in", "channel"),
        "ttrpg_1": _one(channels, "TTRPG Room 1", "channel"),
        "ttrpg_2": _one(channels, "TTRPG Room 2", "channel"),
        "ttrpg_3": _one(channels, "TTRPG Room 3", "channel"),
    }
    for key, kind in (("general_text", 0), ("general_voice", 2), ("start_here", 0),
                      ("check_in", 0), ("ttrpg_1", 2), ("ttrpg_2", 2), ("ttrpg_3", 2)):
        if found[key].get("type") != kind:
            raise EntryError(f"Unexpected channel type for {key}")
    if not any(str(role.get("id")) == DEV_GUILD_ID for role in roles):
        raise EntryError("Dev @everyone role is missing")
    return found


def planned_overwrites(channel, guild_id, verified_id, kind):
    result = [dict(item) for item in channel.get("permission_overwrites", [])]

    def set_bits(role_id, allow=0, deny=0):
        overwrite = next((item for item in result if item.get("type") == 0
                          and str(item.get("id")) == role_id), None)
        if overwrite is None:
            overwrite = {"id": role_id, "type": 0, "allow": "0", "deny": "0"}
            result.append(overwrite)
        overwrite["allow"] = str((int(overwrite.get("allow", "0")) | allow) & ~deny)
        overwrite["deny"] = str((int(overwrite.get("deny", "0")) | deny) & ~allow)

    if kind == "check_in":
        set_bits(guild_id, deny=VIEW_CHANNEL)
    elif kind in ("ttrpg_1", "ttrpg_2", "ttrpg_3"):
        set_bits(guild_id, deny=VIEW_CHANNEL)
        set_bits(verified_id, allow=VIEW_CHANNEL)
    elif kind == "start_here":
        set_bits(guild_id, allow=VIEW_CHANNEL | READ_MESSAGE_HISTORY,
                 deny=SEND_MESSAGES | CREATE_PUBLIC_THREADS
                 | CREATE_PRIVATE_THREADS | SEND_MESSAGES_IN_THREADS)
    elif kind == "general_text":
        set_bits(guild_id, deny=VIEW_CHANNEL)
        set_bits(verified_id, allow=VIEW_CHANNEL | SEND_MESSAGES | READ_MESSAGE_HISTORY)
    elif kind == "general_voice":
        set_bits(guild_id, deny=VIEW_CHANNEL)
        set_bits(verified_id, allow=VIEW_CHANNEL | CONNECT | SPEAK)
    else:
        raise EntryError("Unknown entry channel")
    return result


def _normalized(items):
    return sorted((str(item["id"]), int(item["type"]),
                   int(item.get("allow", "0")), int(item.get("deny", "0"))) for item in items)


def has_apply_button(messages):
    return any(button.get("custom_id") == "app:open"
               and not button.get("disabled", False)
               for message in messages
               if str(message.get("author", {}).get("id")) == DEV_BOT_ID
               for row in message.get("components", [])
               for button in row.get("components", []))


def fetch_state(api):
    user = api.request("GET", "/users/@me")
    if str(user.get("id")) != DEV_BOT_ID:
        raise EntryError("Authenticated bot is not Rentron Dev")
    guild = api.request("GET", f"/guilds/{DEV_GUILD_ID}")
    if str(guild.get("id")) != DEV_GUILD_ID:
        raise EntryError("Target is not tmh_dev")
    roles = api.request("GET", f"/guilds/{DEV_GUILD_ID}/roles")
    channels = api.request("GET", f"/guilds/{DEV_GUILD_ID}/channels")
    found = select_resources(roles, channels)
    messages = api.request("GET", f"/channels/{found['start_here']['id']}/messages?limit=50")
    return {"resources": found, "messages": messages}


def changes_needed(state):
    found = state["resources"]
    changes = {}
    for key in ("general_text", "general_voice", "start_here", "check_in",
                "ttrpg_1", "ttrpg_2", "ttrpg_3"):
        desired = planned_overwrites(found[key], DEV_GUILD_ID, found["verified_id"], key)
        changes[key] = _normalized(found[key].get("permission_overwrites", [])) != _normalized(desired)
    changes["post_apply_button"] = not has_apply_button(state["messages"])
    return changes


def run(output_dir, apply, token):
    api = DiscordAPI(token)
    state = fetch_state(api)
    changes = changes_needed(state)
    report = {"applied": apply, "changes": changes}
    if not apply:
        return report
    output_dir = Path(output_dir)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    _private_json(output_dir / f"entry-before-{stamp}.json", state)
    found = state["resources"]
    for key in ("general_text", "general_voice", "start_here", "check_in",
                "ttrpg_1", "ttrpg_2", "ttrpg_3"):
        if changes[key]:
            overwrites = planned_overwrites(found[key], DEV_GUILD_ID, found["verified_id"], key)
            api.request("PATCH", f"/channels/{found[key]['id']}",
                        {"permission_overwrites": overwrites})
    if changes["post_apply_button"]:
        api.request("POST", f"/channels/{found['start_here']['id']}/messages", {
            "content": APPLY_MESSAGE,
            "allowed_mentions": {"parse": []},
            "components": [{"type": 1, "components": [
                {"type": 2, "style": 1, "label": "Apply", "custom_id": "app:open"},
            ]}],
        })
    after = changes_needed(fetch_state(api))
    report["postcheck"] = {"clean": not any(after.values()), "changes": after}
    _private_json(output_dir / f"entry-report-{stamp}.json", report)
    if not report["postcheck"]["clean"]:
        raise EntryError("Entry gate postcheck found drift; see private report")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--target-guild", default=DEV_GUILD_ID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if args.target_guild != DEV_GUILD_ID:
        parser.error("Only the dedicated dev guild is allowed")
    try:
        report = run(args.output_dir, args.apply, os.getenv("DISCORD_BOT_TOKEN"))
    except (EntryError, OSError, KeyError, ValueError) as exc:
        parser.exit(1, f"Dev entry failed: {exc}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
