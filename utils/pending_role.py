"""Optional Pending Application role grant after a completed submission."""

import logging
from collections.abc import Mapping


def pending_role_enabled(config: Mapping[str, str]) -> bool:
    """Require an explicit opt-in; production defaults to disabled."""
    return config.get("ASSIGN_PENDING_ROLE_ON_SUBMISSION", "0").strip() == "1"


async def grant_pending_role(guild, user_id: int, role_id: int, *, enabled: bool, member=None) -> str:
    """Grant the configured role once, returning an observable outcome."""
    if not enabled:
        return "disabled"

    role = guild.get_role(role_id) if role_id else None
    if role is None:
        return "role_missing"

    member = member or guild.get_member(user_id)
    if member is None:
        try:
            member = await guild.fetch_member(user_id)
        except Exception:
            logging.exception("Could not fetch submitted applicant %s for Pending Application", user_id)
            return "member_missing"
    if member is None:
        return "member_missing"
    if role in member.roles:
        return "already_assigned"

    try:
        await member.add_roles(role, reason="Application submitted")
    except Exception:
        logging.exception("Could not grant Pending Application to submitted applicant %s", user_id)
        return "grant_failed"
    return "assigned"


async def assign_and_report_pending_role(
    guild, user_id: int, role_id: int, *, enabled: bool, staff_channel=None, member=None
) -> str:
    """Keep a saved application intact and alert staff if its role grant fails."""
    status = await grant_pending_role(guild, user_id, role_id, enabled=enabled, member=member)
    if status in {"role_missing", "member_missing", "grant_failed"}:
        logging.warning("Pending Application role status for applicant %s: %s", user_id, status)
        if staff_channel is not None:
            try:
                await staff_channel.send(
                    f"Pending Application role could not be assigned to applicant ID {user_id} "
                    f"({status}). Please assign it manually."
                )
            except Exception:
                logging.exception("Could not alert staff about Pending Application role for %s", user_id)
    return status
