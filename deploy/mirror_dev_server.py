"""Mirror a private Rentron server export into the isolated development guild.

Dry-run by default. This script never reads a production bot token and refuses
to target a guild or bot other than the dedicated Rentron development pair.
"""

import argparse
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


SOURCE_GUILD_ID = "663035397416419351"
DEV_GUILD_ID = "1580067605975269486"
DEV_BOT_ID = "1580067978396049500"
SOURCE_VERIFIED_ROLE_ID = "663038933789311016"
API_BASE = "https://discord.com/api/v10"
VIEW_CHANNEL = 1 << 10
AUDITED_GENERAL_MEMBER_OVERWRITE_CHANNELS = {
    "bot-spam", "mhw-topics-no-discussion", "mhw-guided-topic-discussion",
    "rules", "Staff VC", "news",
}
ROLE_FIELDS = ("name", "permissions", "color", "hoist", "mentionable")
CHANNEL_FIELDS = (
    "name", "type", "topic", "bitrate", "user_limit", "rate_limit_per_user",
    "position", "nsfw", "rtc_region", "video_quality_mode",
    "default_auto_archive_duration", "default_sort_order", "default_forum_layout",
    "default_thread_rate_limit_per_user",
)
GUILD_FIELDS = (
    "verification_level", "default_message_notifications", "explicit_content_filter",
    "afk_timeout", "system_channel_flags", "preferred_locale", "description",
)
GUILD_CHANNEL_FIELDS = (
    "afk_channel_id", "system_channel_id", "rules_channel_id",
    "public_updates_channel_id", "safety_alerts_channel_id",
)
MANUAL_COMMUNITY_CHANNEL_FIELDS = {
    "rules_channel_id", "public_updates_channel_id", "safety_alerts_channel_id",
}


class MirrorError(Exception):
    """A source, target, or Discord state cannot be migrated safely."""


class DiscordAPI:
    def __init__(self, token):
        if not token:
            raise MirrorError("DISCORD_BOT_TOKEN is required")
        self.token = token

    def request(self, method, path, payload=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            API_BASE + path, data=body, method=method,
            headers={
                "Authorization": "Bot " + self.token,
                "User-Agent": "Rentron dev server mirror",
                "Content-Type": "application/json",
                "X-Audit-Log-Reason": "Rentron development snapshot mirror",
            },
        )
        for attempt in range(8):
            try:
                with urlopen(request, timeout=40) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else None
            except HTTPError as exc:
                if exc.code == 429 and attempt < 7:
                    try:
                        retry = float(exc.headers.get("Retry-After") or json.load(exc).get("retry_after", 1))
                    except (ValueError, TypeError, OSError):
                        retry = 1
                    exc.close()
                    time.sleep(min(max(retry, 0.1), 60))
                    continue
                status = exc.code
                try:
                    error = json.load(exc)
                    detail = f" ({error.get('code')}: {error.get('message')})"
                    fields = error.get("errors", {})
                    if fields:
                        def error_paths(node, prefix=""):
                            if not isinstance(node, dict):
                                return []
                            found = [(prefix, item.get("code"), item.get("message"))
                                     for item in node.get("_errors", [])]
                            for key, value in node.items():
                                if key != "_errors":
                                    found.extend(error_paths(value, f"{prefix}.{key}" if prefix else key))
                            return found
                        detail += f" fields={error_paths(fields)}"
                except (ValueError, TypeError, OSError):
                    detail = ""
                exc.close()
                raise MirrorError(f"Discord HTTP {status} on {method} {path}{detail}") from None
            except (URLError, TimeoutError, OSError):
                raise MirrorError(f"Discord network error on {method} {path}") from None


def validate_export(source):
    if str(source.get("guild_id")) != SOURCE_GUILD_ID:
        raise MirrorError("Snapshot is not from the expected production guild")
    for section in ("guild", "roles", "channels", "onboarding", "welcome_screen", "auto_moderation_rules"):
        item = source.get("sections", {}).get(section)
        if not item or not item.get("ok") or item.get("data") is None:
            raise MirrorError(f"Snapshot section {section} is missing or incomplete")
    roles = source["sections"]["roles"]["data"]
    channels = source["sections"]["channels"]["data"]
    for label, items, key in (("role", roles, lambda x: x["name"]),
                              ("channel", channels, lambda x: (x["name"], x["type"]))):
        names = [key(x) for x in items]
        if len(names) != len(set(names)):
            raise MirrorError(f"Duplicate {label} names in source snapshot")
    everyone = next((r for r in roles if str(r.get("id")) == SOURCE_GUILD_ID), None)
    if everyone is None:
        raise MirrorError("Snapshot has no @everyone role")
    if int(everyone.get("permissions", "0")) & 8:
        raise MirrorError("Source @everyone has Administrator; channel gates would be bypassed")


def classify_channels(channels):
    included, skipped = [], []
    for channel in channels:
        has_member_access = any(o.get("type") == 1 for o in channel.get("permission_overwrites", []))
        personal = has_member_access and channel["name"] not in AUDITED_GENERAL_MEMBER_OVERWRITE_CHANNELS
        ticket = channel["name"].startswith("ticket-") and channel["name"] != "ticket-logs"
        (skipped if personal or ticket else included).append(channel)
    return included, skipped


def role_payload(role):
    return {key: role[key] for key in ROLE_FIELDS if key in role}


def mapped_overwrites(channel, role_map):
    result = []
    for overwrite in channel.get("permission_overwrites", []):
        if overwrite.get("type") == 1:
            continue
        old_id = str(overwrite["id"])
        new_id = role_map.get(old_id)
        if not new_id:
            if int(overwrite.get("deny", "0")) & VIEW_CHANNEL:
                raise MirrorError("Unmapped role has a private-channel deny")
            continue
        result.append({
            "id": str(new_id), "type": 0,
            "allow": str(overwrite.get("allow", "0")),
            "deny": str(overwrite.get("deny", "0")),
        })
    return result


def dev_newcomer_overwrites(channel, overwrites, role_map, everyone_permissions):
    """Hide source-public channels from new members while preserving Verified access."""
    if channel.get("type") == 4 or not public_to_everyone(channel, (), everyone_permissions):
        return overwrites
    everyone_id = role_map.get(SOURCE_GUILD_ID)
    verified_id = role_map.get(SOURCE_VERIFIED_ROLE_ID)
    if everyone_id != DEV_GUILD_ID or not verified_id:
        raise MirrorError("Dev entry role mapping is incomplete")
    result = [dict(item) for item in overwrites]
    everyone = next((item for item in result if item["type"] == 0 and item["id"] == everyone_id), None)
    if everyone is None:
        everyone = {"id": everyone_id, "type": 0, "allow": "0", "deny": "0"}
        result.append(everyone)
    everyone["allow"] = str(int(everyone["allow"]) & ~VIEW_CHANNEL)
    everyone["deny"] = str(int(everyone["deny"]) | VIEW_CHANNEL)
    source_verified = next((item for item in channel.get("permission_overwrites", [])
                            if item.get("type") == 0 and str(item.get("id")) == SOURCE_VERIFIED_ROLE_ID), None)
    if not source_verified or not (int(source_verified.get("deny", "0")) & VIEW_CHANNEL):
        verified = next((item for item in result if item["type"] == 0 and item["id"] == verified_id), None)
        if verified is None:
            verified = {"id": verified_id, "type": 0, "allow": "0", "deny": "0"}
            result.append(verified)
        verified["allow"] = str(int(verified["allow"]) | VIEW_CHANNEL)
        verified["deny"] = str(int(verified["deny"]) & ~VIEW_CHANNEL)
    return result


def channel_payload(channel, role_map, channel_map, *, source_everyone_permissions="0"):
    payload = {key: channel[key] for key in CHANNEL_FIELDS if key in channel}
    parent_id = channel.get("parent_id")
    if parent_id:
        if str(parent_id) not in channel_map:
            raise MirrorError("Channel parent was not mapped")
        payload["parent_id"] = channel_map[str(parent_id)]
    elif channel.get("type") != 4:
        payload["parent_id"] = None
    payload["permission_overwrites"] = dev_newcomer_overwrites(
        channel, mapped_overwrites(channel, role_map), role_map, source_everyone_permissions)
    if channel.get("type") == 15:
        tags = []
        for tag in channel.get("available_tags", []):
            item = {key: tag[key] for key in ("name", "moderated", "emoji_name") if key in tag}
            tags.append(item)
        if tags:
            payload["available_tags"] = tags
        reaction = channel.get("default_reaction_emoji")
        if reaction and reaction.get("emoji_name"):
            payload["default_reaction_emoji"] = {"emoji_name": reaction["emoji_name"]}
    return payload


def comparable_channel_field(value, key):
    if key == "available_tags" and isinstance(value, list):
        return [{field: tag[field] for field in ("name", "moderated", "emoji_name") if field in tag}
                for tag in value]
    if key == "default_reaction_emoji" and isinstance(value, dict):
        return {"emoji_name": value.get("emoji_name")} if value.get("emoji_name") else None
    return value


def _source_section(source, name):
    return source["sections"][name]["data"]


def _unique_named(items, name, kind):
    matches = [x for x in items if x.get("name") == name]
    if len(matches) > 1:
        raise MirrorError(f"Ambiguous target {kind} name")
    return matches[0] if matches else None


def fetch_target(api):
    bot = api.request("GET", "/users/@me")
    if str(bot.get("id")) != DEV_BOT_ID:
        raise MirrorError("Authenticated bot is not Rentron Dev")
    guild = api.request("GET", f"/guilds/{DEV_GUILD_ID}")
    if str(guild.get("id")) != DEV_GUILD_ID:
        raise MirrorError("Target is not tmh_dev")
    roles = api.request("GET", f"/guilds/{DEV_GUILD_ID}/roles")
    channels = api.request("GET", f"/guilds/{DEV_GUILD_ID}/channels")
    member = api.request("GET", f"/guilds/{DEV_GUILD_ID}/members/{DEV_BOT_ID}")
    rules = api.request("GET", f"/guilds/{DEV_GUILD_ID}/auto-moderation/rules")
    try:
        welcome = api.request("GET", f"/guilds/{DEV_GUILD_ID}/welcome-screen")
    except MirrorError as exc:
        if "HTTP 403" not in str(exc) and "HTTP 404" not in str(exc):
            raise
        welcome = None
    return {"guild": guild, "roles": roles, "channels": channels, "member": member,
            "auto_moderation_rules": rules, "welcome_screen": welcome}


def _bot_role(target):
    member_roles = {str(x) for x in target["member"].get("roles", [])}
    matches = [r for r in target["roles"] if str(r["id"]) in member_roles and r.get("managed")]
    if len(matches) != 1 or not (int(matches[0].get("permissions", "0")) & 8):
        raise MirrorError("Expected one managed Administrator role for the dev bot")
    return matches[0]


def role_order_drift(source_roles, target_roles, mapping):
    ordered = sorted((r for r in source_roles if not r.get("managed")
                      and str(r["id"]) != SOURCE_GUILD_ID),
                     key=lambda r: (r.get("position", 0), int(r["id"])))
    positions = {str(role["id"]): role["position"] for role in target_roles}
    mapped = [mapping.get(str(role["id"])) for role in ordered]
    if any(role_id not in positions for role_id in mapped):
        return True
    actual = [positions[role_id] for role_id in mapped]
    return any(left >= right for left, right in zip(actual, actual[1:]))


def sync_roles(api, source, target, mapping, apply):
    source_roles = _source_section(source, "roles")
    bot_role = _bot_role(target)
    roles = list(target["roles"])
    changes = {"created": 0, "updated": 0, "managed_skipped": 0,
               "order_deferred": False, "order_drift": False}
    mapping[SOURCE_GUILD_ID] = DEV_GUILD_ID
    for role in sorted(source_roles, key=lambda r: (r.get("position", 0), int(r["id"]))):
        old_id = str(role["id"])
        if old_id == SOURCE_GUILD_ID:
            current = next(r for r in roles if str(r["id"]) == DEV_GUILD_ID)
            wanted = {"permissions": str(role["permissions"])}
            if str(current.get("permissions")) != wanted["permissions"]:
                changes["updated"] += 1
                if apply:
                    api.request("PATCH", f"/guilds/{DEV_GUILD_ID}/roles/{DEV_GUILD_ID}", wanted)
            continue
        if role.get("managed"):
            if role["name"] == "Rennybot":
                mapping[old_id] = str(bot_role["id"])
            else:
                changes["managed_skipped"] += 1
            continue
        current = _unique_named(roles, role["name"], "role")
        if current and current.get("managed"):
            raise MirrorError("Source role conflicts with managed dev role")
        desired = role_payload(role)
        if current is None:
            changes["created"] += 1
            if apply:
                creation = dict(desired, permissions="0")
                current = api.request("POST", f"/guilds/{DEV_GUILD_ID}/roles", creation)
                roles.append(current)
        elif any(current.get(k) != v for k, v in desired.items()):
            changes["updated"] += 1
        if current:
            mapping[old_id] = str(current["id"])
    if not apply:
        desired_count = sum(not r.get("managed") and str(r["id"]) != SOURCE_GUILD_ID
                            for r in source_roles)
        changes["order_deferred"] = bot_role["position"] <= desired_count
        changes["order_drift"] = role_order_drift(source_roles, roles, mapping)
        return changes
    roles = api.request("GET", f"/guilds/{DEV_GUILD_ID}/roles")
    bot_position = next(r["position"] for r in roles if str(r["id"]) == str(bot_role["id"]))
    desired_roles = [r for r in source_roles if not r.get("managed") and str(r["id"]) != SOURCE_GUILD_ID]
    if any(r["position"] >= bot_position for r in roles if str(r["id"]) in mapping.values() and str(r["id"]) != DEV_GUILD_ID and str(r["id"]) != str(bot_role["id"])):
        raise MirrorError("Dev bot role is not above every imported role")
    changes["order_drift"] = role_order_drift(source_roles, roles, mapping)
    if bot_position > len(desired_roles) and changes["order_drift"]:
        positions = [{"id": mapping[str(r["id"])], "position": i + 1}
                     for i, r in enumerate(sorted(desired_roles, key=lambda r: (r.get("position", 0), int(r["id"]))))]
        api.request("PATCH", f"/guilds/{DEV_GUILD_ID}/roles", positions)
        roles = api.request("GET", f"/guilds/{DEV_GUILD_ID}/roles")
        bot_position = next(r["position"] for r in roles if str(r["id"]) == str(bot_role["id"]))
    else:
        changes["order_deferred"] = bot_position <= len(desired_roles) and changes["order_drift"]
    for role in desired_roles:
        current = next(r for r in roles if str(r["id"]) == mapping[str(role["id"])])
        if current["position"] >= bot_position:
            raise MirrorError("Imported role reached or exceeded the dev bot role")
        desired = role_payload(role)
        if any(current.get(k) != v for k, v in desired.items()):
            api.request("PATCH", f"/guilds/{DEV_GUILD_ID}/roles/{current['id']}", desired)
    return changes


def sync_channels(api, source, target, mapping, apply):
    included, skipped = classify_channels(_source_section(source, "channels"))
    if any(channel["name"] == "start-here" for channel in included):
        raise MirrorError("Source start-here would conflict with the dev entry channel")
    everyone = next(role for role in _source_section(source, "roles")
                    if str(role["id"]) == SOURCE_GUILD_ID)
    categories = [c for c in included if c["type"] == 4]
    children = [c for c in included if c["type"] != 4]
    channels = list(target["channels"])
    changes = {"created": 0, "updated": 0, "personal_skipped": len(skipped),
               "unavailable": [], "member_overwrites_dropped": 0}
    for channel in categories + children:
        changes["member_overwrites_dropped"] += sum(o.get("type") == 1 for o in channel.get("permission_overwrites", []))
        current = _unique_named(channels, channel["name"], "channel")
        if current and current.get("type") != channel["type"]:
            raise MirrorError("Existing dev channel has a different type")
        if current:
            mapping[str(channel["id"])] = str(current["id"])
        if not apply and current is None:
            changes["created"] += 1
            continue
        try:
            payload = channel_payload(channel, mapping, mapping,
                                      source_everyone_permissions=everyone["permissions"])
        except MirrorError:
            if not apply:
                continue
            raise
        if current is None:
            try:
                current = api.request("POST", f"/guilds/{DEV_GUILD_ID}/channels", payload)
            except MirrorError as exc:
                if channel["type"] in (5, 13, 15) and ("HTTP 400" in str(exc) or "HTTP 403" in str(exc)):
                    changes["unavailable"].append({"source_id": str(channel["id"]), "type": channel["type"]})
                    continue
                raise
            changes["created"] += 1
            channels.append(current)
            mapping[str(channel["id"])] = str(current["id"])
        else:
            check_fields = list(payload) + ["parent_id", "permission_overwrites"]
            desired_overwrites = sorted(payload["permission_overwrites"], key=lambda x: x["id"])
            actual_overwrites = sorted(current.get("permission_overwrites", []), key=lambda x: x["id"])
            differs = any(comparable_channel_field(current.get(k), k) != comparable_channel_field(payload.get(k), k)
                          for k in check_fields if k != "permission_overwrites")
            differs = differs or desired_overwrites != actual_overwrites
            if differs:
                changes["updated"] += 1
                if apply:
                    api.request("PATCH", f"/channels/{current['id']}", payload)
    return changes


def _mapped_id(source_id, mapping):
    if source_id is None:
        return None
    return mapping.get(str(source_id))


def automod_payload(rule, mapping):
    actions = []
    for action in rule["actions"]:
        item = dict(action)
        metadata = dict(item.get("metadata") or {})
        if metadata.get("channel_id"):
            new_id = _mapped_id(metadata["channel_id"], mapping)
            if not new_id:
                raise MirrorError("AutoMod alert channel was not mapped")
            metadata["channel_id"] = new_id
        if metadata:
            item["metadata"] = metadata
        actions.append(item)
    roles = [_mapped_id(x, mapping) for x in rule.get("exempt_roles", [])]
    channels = [_mapped_id(x, mapping) for x in rule.get("exempt_channels", [])]
    if any(x is None for x in roles + channels):
        raise MirrorError("AutoMod exemption was not mapped")
    return {key: rule[key] for key in ("name", "event_type", "trigger_type", "trigger_metadata", "enabled") if key in rule} | {
        "actions": actions, "exempt_roles": roles, "exempt_channels": channels,
    }


def public_to_everyone(channel, channels, everyone_permissions):
    visible = bool(int(everyone_permissions) & VIEW_CHANNEL)
    overwrite = next((o for o in channel.get("permission_overwrites", [])
                      if o.get("type") == 0 and str(o.get("id")) == SOURCE_GUILD_ID), None)
    if overwrite:
        if int(overwrite.get("deny", "0")) & VIEW_CHANNEL:
            visible = False
        if int(overwrite.get("allow", "0")) & VIEW_CHANNEL:
            visible = True
    return visible


def sync_settings(api, source, target, mapping, apply):
    result = {"guild_updated": False, "welcome_updated": False, "automod_created": 0,
              "automod_updated": 0, "unavailable": []}
    original = _source_section(source, "guild")
    guild = target["guild"]
    features = set(guild.get("features", []))
    community_fields = {"preferred_locale", "description", "rules_channel_id",
                        "public_updates_channel_id", "safety_alerts_channel_id"}
    wanted = {key: original[key] for key in GUILD_FIELDS
              if key in original and ("COMMUNITY" in features or key not in community_fields)}
    for key in GUILD_CHANNEL_FIELDS:
        if original.get(key):
            if key in MANUAL_COMMUNITY_CHANNEL_FIELDS:
                result["unavailable"].append(f"guild:{key}:manual-community-setup")
                continue
            if key in community_fields and "COMMUNITY" not in features:
                result["unavailable"].append(f"guild:{key}:enable-community")
                continue
            mapped = _mapped_id(original[key], mapping)
            if mapped:
                wanted[key] = mapped
            else:
                result["unavailable"].append(f"guild:{key}:unmapped")
    if any(guild.get(k) != v for k, v in wanted.items()):
        result["guild_updated"] = True
        if apply:
            api.request("PATCH", f"/guilds/{DEV_GUILD_ID}", wanted)
    welcome = _source_section(source, "welcome_screen")
    if "COMMUNITY" in features:
        source_channels = _source_section(source, "channels")
        channels_by_id = {str(item["id"]): item for item in source_channels}
        everyone = next(r for r in _source_section(source, "roles")
                        if str(r["id"]) == SOURCE_GUILD_ID)
        entries = []
        private_welcome = False
        for item in welcome.get("welcome_channels", []):
            source_channel = channels_by_id.get(str(item.get("channel_id")))
            if source_channel and not public_to_everyone(source_channel, source_channels, everyone["permissions"]):
                private_welcome = True
                continue
            new_id = _mapped_id(item.get("channel_id"), mapping)
            if not new_id:
                result["unavailable"].append("welcome:unmapped-channel")
                continue
            if item.get("emoji_id"):
                result["unavailable"].append("welcome:custom-emoji-omitted")
            entries.append({"channel_id": new_id, "description": item.get("description", ""),
                            "emoji_id": None,
                            "emoji_name": item.get("emoji_name") if not item.get("emoji_id") else None})
        desired = {"description": welcome.get("description"), "welcome_channels": entries,
                   "enabled": "WELCOME_SCREEN_ENABLED" in set(original.get("features", []))}
        current_welcome = target.get("welcome_screen") or {}
        current_entries = current_welcome.get("welcome_channels", [])
        current_entries = [{key: entry.get(key) for key in ("channel_id", "description", "emoji_id", "emoji_name")}
                           for entry in current_entries]
        welcome_differs = (current_welcome.get("description") != desired["description"]
                           or current_entries != entries
                           or ("WELCOME_SCREEN_ENABLED" in features) != desired["enabled"])
        if private_welcome:
            result["unavailable"].append("welcome:source-channels-private")
        elif welcome_differs:
            result["welcome_updated"] = True
            if apply:
                api.request("PATCH", f"/guilds/{DEV_GUILD_ID}/welcome-screen", desired)
    else:
        result["unavailable"].append("welcome:enable-community")
    if _source_section(source, "onboarding").get("enabled"):
        result["unavailable"].append("onboarding:manual-review")
    rules = _source_section(source, "auto_moderation_rules")
    for rule in rules:
        try:
            desired = automod_payload(rule, mapping)
        except MirrorError:
            result["unavailable"].append("automod:unmapped-reference")
            continue
        if "COMMUNITY" not in features:
            result["unavailable"].append("automod:enable-community")
            continue
        current = _unique_named(target["auto_moderation_rules"], rule["name"], "AutoMod rule")
        if current is None:
            result["automod_created"] += 1
            if apply:
                api.request("POST", f"/guilds/{DEV_GUILD_ID}/auto-moderation/rules", desired)
        elif any(current.get(k) != v for k, v in desired.items()):
            result["automod_updated"] += 1
            if apply:
                api.request("PATCH", f"/guilds/{DEV_GUILD_ID}/auto-moderation/rules/{current['id']}", desired)
    return result


def _private_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        path.parent.chmod(0o700)
    fd, temp_name = tempfile.mkstemp(prefix=".mirror-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def run(source_path, output_dir, apply, token):
    source = json.loads(Path(source_path).read_text(encoding="utf-8"))
    validate_export(source)
    api = DiscordAPI(token)
    target = fetch_target(api)
    _bot_role(target)
    output_dir = Path(output_dir)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if apply:
        _private_json(output_dir / f"dev-before-{stamp}.json", target)
    mapping = {}
    role_result = sync_roles(api, source, target, mapping, apply)
    if apply:
        target = fetch_target(api)
    channel_result = sync_channels(api, source, target, mapping, apply)
    if apply:
        target = fetch_target(api)
    settings_result = sync_settings(api, source, target, mapping, apply)
    report = {"applied": apply, "source_exported_at": source.get("exported_at"),
              "roles": role_result, "channels": channel_result, "settings": settings_result,
              "mapped_ids": len(mapping)}
    if apply:
        _private_json(output_dir / "dev-id-map.json", mapping)
        actual = fetch_target(api)
        verified_map = {}
        verified_roles = sync_roles(api, source, actual, verified_map, False)
        verified_channels = sync_channels(api, source, actual, verified_map, False)
        verified_settings = sync_settings(api, source, actual, verified_map, False)
        clean = (verified_roles["created"] == 0 and verified_roles["updated"] == 0
                 and not verified_roles["order_drift"] and verified_channels["created"] == 0
                 and verified_channels["updated"] == 0 and not verified_channels["unavailable"]
                 and not verified_settings["guild_updated"]
                 and verified_settings["automod_created"] == 0
                 and verified_settings["automod_updated"] == 0)
        report["postcheck"] = {"clean": clean, "roles": verified_roles,
                               "channels": verified_channels, "settings": verified_settings}
        _private_json(output_dir / f"mirror-report-{stamp}.json", report)
        if not clean:
            raise MirrorError("Post-apply comparison found drift; see private mirror report")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--target-guild", default=DEV_GUILD_ID)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if args.target_guild != DEV_GUILD_ID:
        parser.error("Only the dedicated development guild is allowed")
    try:
        report = run(args.source, args.output_dir, args.apply, os.getenv("DISCORD_BOT_TOKEN"))
    except (MirrorError, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Mirror failed: {exc}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
