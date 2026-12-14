"""/massshadowgenerator: parse a ban list, resolve it safely, preview and run it.

Rules:

* IDs are used as given (17-20 digit snowflakes).
* A name is used only when it matches exactly one member's username, display
  name or global name, ignoring case. There is no substring matching.
* Protected accounts (owner, the person running the command, the bot, staff
  and anyone at or above their top role) are never targeted.
* Nothing bans anyone until the person who ran the command presses the
  confirm button on the preview (MassBanPreview).
"""

import io
import logging
from dataclasses import dataclass, field

import discord

from utils import permissions

log = logging.getLogger("rentron.moderation")

MAX_FILE_BYTES = 1_000_000
MAX_ENTRIES = 2000
DEFAULT_REASON = "No reason provided"
ID_KEYS = ("id", "user_id", "uid", "snowflake")
NAME_KEYS = ("username", "name", "display_name", "global_name")


class MassBanError(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    user_id: int | None
    name: str | None
    reason: str


@dataclass(frozen=True)
class Target:
    user_id: int
    label: str
    reason: str
    how: str  # "id" or "exact name"
    in_server: bool


@dataclass(frozen=True)
class Skipped:
    label: str
    why: str


@dataclass
class Plan:
    targets: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    duplicates: int = 0

    @property
    def members_targeted(self):
        return sum(1 for t in self.targets if t.in_server)


def _snowflake(value):
    if isinstance(value, bool):
        return None
    text = str(value).strip()
    if text.isdigit() and 17 <= len(text) <= 20:
        return int(text)
    return None


def _reason(value):
    text = str(value).strip() if value is not None else ""
    return text or DEFAULT_REASON


def parse_payload(payload):
    """Accept ["id", ...], [{"id"|"user_id"|...: , "username"|...: , "reason": }],
    {"bans": [...]} or {"<id>": "reason"}; return a list of Entry."""
    if isinstance(payload, dict) and "bans" in payload:
        payload = payload["bans"]
    entries = []
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                uid = next((_snowflake(item[k]) for k in ID_KEYS if k in item and _snowflake(item[k])), None)
                name = next((item[k].strip() for k in NAME_KEYS
                             if isinstance(item.get(k), str) and item[k].strip()), None)
                entries.append(Entry(uid, name, _reason(item.get("reason"))))
            elif _snowflake(item) is not None:
                entries.append(Entry(_snowflake(item), None, DEFAULT_REASON))
            else:
                entries.append(Entry(None, None, DEFAULT_REASON))
    elif isinstance(payload, dict):
        for key, value in payload.items():
            entries.append(Entry(_snowflake(key), None, _reason(value)))
    else:
        raise MassBanError("The file must hold a list of bans, {\"bans\": [...]}, or {\"<user id>\": \"reason\"}.")
    if not entries:
        raise MassBanError("The file has no ban entries.")
    if len(entries) > MAX_ENTRIES:
        raise MassBanError(f"The file has {len(entries)} entries; the limit is {MAX_ENTRIES} per run.")
    return entries


def _member_label(member):
    return f"{member.name} ({member.id})"


def build_plan(entries, members, protected_ids, match_names=True):
    """match_names=False (member list incomplete) skips name-only entries:
    a name that looks unique in a partial list may not be."""
    members = list(members)
    by_id = {m.id: m for m in members}
    by_name = {}
    for m in members:
        for key in {(m.name or "").lower(), (m.display_name or "").lower(), (getattr(m, "global_name", None) or "").lower()}:
            if key:
                by_name.setdefault(key, set()).add(m.id)

    plan, seen = Plan(), set()
    for entry in entries:
        if entry.user_id is not None:
            uid, how = entry.user_id, "id"
            member = by_id.get(uid)
            label = _member_label(member) if member else f"{uid} (not in server)"
        elif entry.name and not match_names:
            plan.skipped.append(Skipped(entry.name, "member list unavailable, so names cannot be matched safely"))
            continue
        elif entry.name:
            matches = by_name.get(entry.name.lower(), set())
            if len(matches) > 1:
                plan.skipped.append(Skipped(entry.name, f"name matches {len(matches)} members"))
                continue
            if not matches:
                plan.skipped.append(Skipped(entry.name, "no member has exactly this name"))
                continue
            uid, how = next(iter(matches)), "exact name"
            label = _member_label(by_id[uid])
        else:
            plan.skipped.append(Skipped("(blank entry)", "no valid user ID or name"))
            continue
        if uid in seen:
            plan.duplicates += 1
            continue
        seen.add(uid)
        if uid in protected_ids:
            plan.skipped.append(Skipped(label, "protected (owner, you, the bot, staff or at/above your top role)"))
            continue
        plan.targets.append(Target(uid, label, entry.reason, how, uid in by_id))
    return plan


def audit_reason(reason, invoker_name, invoker_id):
    """Ban reason shown in Discord's audit log, which otherwise names only the bot."""
    suffix = f" | /massshadowgenerator by {invoker_name} ({invoker_id})"
    return (reason or DEFAULT_REASON)[: 512 - len(suffix)] + suffix


def summary(plan):
    by_name = sum(1 for t in plan.targets if t.how == "exact name")
    lines = [
        f"**{len(plan.targets)}** accounts will be banned "
        f"({plan.members_targeted} currently in the server, {len(plan.targets) - plan.members_targeted} not).",
        f"Matched by ID: {len(plan.targets) - by_name}. Matched by exact name: {by_name}.",
        f"Skipped: {len(plan.skipped)}. Duplicates ignored: {plan.duplicates}.",
    ]
    return "\n".join(lines)


def report(plan):
    """Full plan as plain text, attached to the preview."""
    lines = ["# Will ban (user | matched by | reason)"]
    lines += [f"{t.label} | {t.how} | {t.reason}" for t in plan.targets]
    lines += ["", "# Skipped (entry | why)"]
    lines += [f"{s.label} | {s.why}" for s in plan.skipped] or ["(none)"]
    return "\n".join(lines) + "\n"


def _progress_bar(current, total, width=30):
    filled = int(width * current / total) if total else 0
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def protected_ids(bot, interaction, members):
    guild, invoker = interaction.guild, interaction.user
    protected = {guild.owner_id, invoker.id}
    if bot.user is not None:
        protected.add(bot.user.id)
    invoker_is_owner = invoker.id == guild.owner_id
    invoker_top = getattr(invoker, "top_role", None)
    for member in members:
        if permissions.is_staff(member):
            protected.add(member.id)
        elif not invoker_is_owner and invoker_top is not None and member.top_role >= invoker_top:
            protected.add(member.id)
    return protected


async def run_mass_ban(running, interaction, plan):
    guild, invoker = interaction.guild, interaction.user
    targets = plan.targets
    total, banned, failed = len(targets), 0, []
    every = max(1, total // 20)
    running.add(guild.id)
    log.info("massshadowgenerator confirmed by %s (%s) in guild %s: %d targets",
             invoker.name, invoker.id, guild.id, total)
    try:
        progress = await interaction.followup.send(f"Banning 0/{total}...", ephemeral=True, wait=True)
        for index, target in enumerate(targets, start=1):
            try:
                await guild.ban(discord.Object(id=target.user_id), delete_message_seconds=0,
                                reason=audit_reason(target.reason, invoker.name, invoker.id))
                banned += 1
            except discord.HTTPException as exc:
                failed.append(f"{target.label} | {type(exc).__name__} {exc.status}")
            if index % every == 0 or index == total:
                try:
                    await progress.edit(content=f"{_progress_bar(index, total)}\nBanning {index}/{total}")
                except discord.HTTPException:
                    pass  # The interaction token lasts 15 minutes; long runs continue regardless.
    finally:
        running.discard(guild.id)
        log.info("massshadowgenerator by %s (%s) in guild %s finished: %d banned, %d failed",
                 invoker.name, invoker.id, guild.id, banned, len(failed))

    result = (f"Mass Shadow Generator run by {invoker.mention}: banned {banned} of {total} accounts"
              f"{f', {len(failed)} failed' if failed else ''}. Each ban's audit-log reason names who ran it.")
    try:
        await interaction.channel.send(result, allowed_mentions=discord.AllowedMentions.none())
    except (discord.HTTPException, AttributeError):
        log.warning("Could not post the mass ban result in the channel")
    if failed:
        try:
            await interaction.followup.send(
                f"{len(failed)} bans failed; details attached.", ephemeral=True,
                file=discord.File(io.BytesIO(("\n".join(failed) + "\n").encode("utf-8")), filename="mass-ban-failures.txt"))
        except discord.HTTPException:
            log.warning("Could not send the mass ban failure report: %s", "; ".join(failed[:20]))


class MassBanPreview(discord.ui.View):
    """Confirm or cancel a /massshadowgenerator plan. Only the person who ran it can press the buttons."""

    def __init__(self, running, owner_id, plan, run=None):
        super().__init__(timeout=300)
        self.running, self.owner_id, self.plan = running, owner_id, plan
        self.run = run or run_mass_ban
        self.state, self.message = "ready", None
        self.confirm.label = f"Ban {len(plan.targets)}"

    def _finish(self, state):
        self.state = state
        for button in self.children:
            button.disabled = True
        self.stop()

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who ran this preview can use these buttons.", ephemeral=True)
            return False
        if self.state != "ready":
            await interaction.response.send_message(f"This preview is already {self.state}. Run /massshadowgenerator again.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Ban", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.permissions.ban_members:
            await interaction.response.send_message("You no longer have the Ban Members permission.", ephemeral=True)
            return
        if interaction.guild_id in self.running:
            await interaction.response.send_message("A mass ban is already running in this server.", ephemeral=True)
            return
        self._finish("confirmed")
        await interaction.response.edit_message(view=self)
        plan, self.plan = self.plan, None
        await self.run(self.running, interaction, plan)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self._finish("cancelled")
        self.plan = None
        await interaction.response.edit_message(content="Mass ban cancelled. Nobody was banned.", attachments=[], view=self)

    async def on_timeout(self):
        if self.state == "ready":
            self._finish("expired")
            self.plan = None
            if self.message is not None:
                try:
                    await self.message.edit(content="Mass ban preview expired. Nobody was banned.", attachments=[], view=self)
                except discord.HTTPException:
                    pass
