"""Shared authorization checks.

Authorization is decided by Discord permissions and configured role IDs only,
never by role names: anyone with Manage Roles can create or rename a role to
"Staff", but cannot forge a role ID.
"""

from __future__ import annotations

import logging
import os
from typing import Iterable

logger = logging.getLogger(__name__)


def _parse_id(raw: str | None) -> int:
    try:
        return int((raw or "").strip() or 0)
    except ValueError:
        logger.warning("Ignoring non-numeric role ID setting %r", raw)
        return 0


def parse_role_ids(raw: str | None) -> frozenset[int]:
    """Parse a comma/space separated list of role IDs, ignoring bad entries."""
    ids = set()
    for part in (raw or "").replace(",", " ").split():
        value = _parse_id(part)
        if value:
            ids.add(value)
    return frozenset(ids)


def staff_role_id() -> int:
    return _parse_id(os.getenv("STAFF_ROLE_ID"))


def operator_role_ids() -> frozenset[int]:
    """Extra roles (e.g. S6 Professional) allowed to run operator commands."""
    return parse_role_ids(os.getenv("BOT_OPERATOR_ROLE_IDS"))


def _role_ids(member) -> set[int]:
    return {getattr(role, "id", None) for role in (getattr(member, "roles", None) or [])}


def has_any_role_id(member, role_ids: Iterable[int]) -> bool:
    wanted = {rid for rid in role_ids if rid}
    return bool(wanted & _role_ids(member))


def is_admin(member) -> bool:
    perms = getattr(member, "guild_permissions", None)
    return bool(perms is not None and (perms.administrator or perms.manage_guild))


def is_staff(member) -> bool:
    """Administrator / Manage Server, or the configured STAFF_ROLE_ID."""
    if is_admin(member):
        return True
    return has_any_role_id(member, [staff_role_id()])


def is_operator(member) -> bool:
    """Staff, or a role listed in BOT_OPERATOR_ROLE_IDS."""
    return is_staff(member) or has_any_role_id(member, operator_role_ids())


# ---------------------------------------------------------------- targets
# Command decorators such as has_permissions() check the channel the command
# was run in. When a command acts on a *different* channel or hands out a
# role, check the member's authority over that target as well.

# Permissions that make a role unsuitable for self-assignment.
ELEVATED_PERMISSIONS = (
    "administrator", "manage_guild", "manage_roles", "manage_channels", "manage_webhooks",
    "manage_messages", "manage_threads", "manage_nicknames", "manage_expressions",
    "manage_events", "ban_members", "kick_members", "moderate_members", "mention_everyone",
    "view_audit_log", "move_members", "mute_members", "deafen_members",
)

_PERMISSION_LABELS = {
    "view_channel": "View Channel",
    "read_message_history": "Read Message History",
    "send_messages": "Send Messages",
    "attach_files": "Attach Files",
    "mention_everyone": "Mention @everyone, @here and All Roles",
}


def missing_channel_permissions(member, channel, *names: str) -> list[str]:
    perms = channel.permissions_for(member)
    return [name for name in names if not getattr(perms, name, False)]


def channel_access_problem(member, channel, *names: str) -> str | None:
    """A user-facing refusal if the member lacks any named permission in channel."""
    missing = missing_channel_permissions(member, channel, *names)
    if not missing:
        return None
    labels = ", ".join(_PERMISSION_LABELS.get(n, n.replace("_", " ").title()) for n in missing)
    return f"You need {labels} in {channel.mention} to do that."


def elevated_permissions(role) -> list[str]:
    perms = getattr(role, "permissions", None)
    return [name for name in ELEVATED_PERMISSIONS if perms is not None and getattr(perms, name, False)]


def self_assign_problem(role) -> str | None:
    """Why a role must never be handed out by a self-service menu, or None."""
    if role.is_default():
        return "@everyone cannot be assigned"
    if role.managed:
        return f"{role.name} is managed by an integration"
    elevated = elevated_permissions(role)
    if elevated:
        return f"{role.name} grants moderator permissions ({', '.join(elevated[:3])})"
    return None


def role_grant_problem(actor, role) -> str | None:
    """Why actor may not put role on a self-service menu, or None.

    Discord stops a member assigning roles at or above their own top role;
    a menu would otherwise let them do it with the bot's authority.
    """
    problem = self_assign_problem(role)
    if problem:
        return problem
    guild = getattr(actor, "guild", None)
    if guild is not None and getattr(guild, "owner_id", None) == actor.id:
        return None
    top = getattr(actor, "top_role", None)
    if top is None or role >= top:
        return f"{role.name} is at or above your highest role"
    return None


def allowed_mentions_for(member, channel):
    """Mentions the bot may make on member's behalf: what they could ping themselves."""
    import discord  # local import keeps this module importable without discord.py

    if member is None:
        return discord.AllowedMentions.none()
    if channel.permissions_for(member).mention_everyone:
        return discord.AllowedMentions(everyone=True, roles=True, users=True, replied_user=True)
    mentionable = [role for role in getattr(channel.guild, "roles", []) if role.mentionable]
    return discord.AllowedMentions(everyone=False, roles=mentionable, users=True, replied_user=True)
