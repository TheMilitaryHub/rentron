"""Who handles each ticket tier: configured role IDs, not role names.

Staff uses STAFF_ROLE_ID (utils.permissions). Ember and Medic use EMBER_ROLE_ID
and MEDIC_ROLE_ID. While one of those is unset, that tier falls back to
matching the role by name, with a warning, because anyone who can manage
roles can create a role with the same name.
"""

import logging
import os

import discord

from utils import permissions

log = logging.getLogger("rentron.tickets")

ROLE_ACCESS = {
    "Staff": ["staff", "ember", "medic"],
    "Ember": ["ember"],
    "Medic": ["medic"],
}


TIER_ROLE_ID_ENV = {"Ember": "EMBER_ROLE_ID", "Medic": "MEDIC_ROLE_ID"}
_warned_name_fallback: set[str] = set()


def tier_role_id(tier: str) -> int:
    """Configured role ID for a ticket tier (Staff uses STAFF_ROLE_ID); 0 when unset."""
    if tier == "Staff":
        return permissions.staff_role_id()
    ids = permissions.parse_role_ids(os.getenv(TIER_ROLE_ID_ENV[tier]))
    return next(iter(ids), 0)


def _warn_name_fallback(tier: str) -> None:
    if tier not in _warned_name_fallback:
        _warned_name_fallback.add(tier)
        log.warning(
            "%s is not set; matching the %s ticket role by name, which any role manager can imitate",
            TIER_ROLE_ID_ENV.get(tier, "STAFF_ROLE_ID"), tier)


def tier_role(guild: discord.Guild, tier: str) -> discord.Role | None:
    """The role that handles a ticket tier: by configured ID, else (legacy) by name."""
    role_id = tier_role_id(tier)
    if role_id:
        return guild.get_role(role_id)
    _warn_name_fallback(tier)
    return discord.utils.get(guild.roles, name=tier)


def get_allowed_types(member: discord.Member):
    # Staff access comes from STAFF_ROLE_ID / permissions, never the role name.
    # Ember and Medic use EMBER_ROLE_ID / MEDIC_ROLE_ID; by name only while unset.
    allowed = set()
    if permissions.is_staff(member):
        allowed.update(ROLE_ACCESS["Staff"])
    names = {r.name for r in member.roles}
    for tier in ("Ember", "Medic"):
        role_id = tier_role_id(tier)
        if role_id:
            holds = permissions.has_any_role_id(member, [role_id])
        else:
            _warn_name_fallback(tier)
            holds = tier in names
        if holds:
            allowed.update(ROLE_ACCESS[tier])
    return allowed
