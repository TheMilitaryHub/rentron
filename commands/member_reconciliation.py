"""Report membership changes missed by the gateway without modifying server state."""

import asyncio
import logging
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import discord
from discord.ext import commands, tasks


class MemberReconciliation(commands.Cog):
    def __init__(self, bot, path, channel_id):
        self.bot = bot
        self.path = path
        self.channel_id = channel_id
        self.lock = asyncio.Lock()
        self.revision = 0
        self.next_check = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS roster (
                    guild INTEGER, member INTEGER, joined TEXT,
                    PRIMARY KEY (guild, member)
                );
                CREATE TABLE IF NOT EXISTS scans (
                    guild INTEGER PRIMARY KEY, checked INTEGER
                );
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY, guild INTEGER, body TEXT
                );
            """)

    async def cog_load(self):
        self.periodic.start()

    def cog_unload(self):
        self.periodic.cancel()

    @tasks.loop(minutes=10)
    async def periodic(self):
        if time.monotonic() >= self.next_check:
            await self.check()

    @commands.Cog.listener()
    async def on_ready(self):
        await self.check()

    @commands.Cog.listener()
    async def on_resumed(self):
        await self.check()

    @commands.Cog.listener()
    async def on_member_join(self, member):
        self.record(member, True)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        self.record(member, False)

    def record(self, member, present):
        guild = member.guild
        if guild.get_channel(self.channel_id) is None:
            return
        self.revision += 1
        with closing(sqlite3.connect(self.path)) as db, db:
            if present and member.joined_at:
                db.execute("INSERT OR REPLACE INTO roster VALUES (?, ?, ?)",
                           (guild.id, member.id, member.joined_at.isoformat()))
            elif not present:
                db.execute("DELETE FROM roster WHERE guild=? AND member=?", (guild.id, member.id))

    def save(self, gid, current):
        now = int(time.time())
        with closing(sqlite3.connect(self.path)) as db, db:
            last = db.execute("SELECT checked FROM scans WHERE guild=?", (gid,)).fetchone()
            old = dict(db.execute("SELECT member, joined FROM roster WHERE guild=?", (gid,)))
            if last:
                lines = []
                for uid in sorted(old.keys() | current.keys()):
                    if uid not in current:
                        lines.append(f"No longer present <@{uid}> (`{uid}`)")
                    elif uid not in old:
                        lines.append(f"Joined <@{uid}> (`{uid}`)")
                    elif old[uid] != current[uid]:
                        lines.append(f"Rejoined <@{uid}> (`{uid}`)")
                header = (f"**Membership changes missed by live tracking**\n"
                          f"Last scan <t:{last[0]}:f> · Checked <t:{now}:f>\n"
                          "Exact departure times and reasons are unknown.\n")
                for start in range(0, len(lines), 25):
                    body = header + "\n".join(lines[start:start+25])
                    db.execute("INSERT INTO reports(guild, body) VALUES (?, ?)", (gid, body))
            db.execute("DELETE FROM roster WHERE guild=?", (gid,))
            db.executemany("INSERT INTO roster VALUES (?, ?, ?)",
                           ((gid, uid, joined) for uid, joined in current.items()))
            db.execute("INSERT OR REPLACE INTO scans VALUES (?, ?)", (gid, now))

    async def deliver(self, gid, channel):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT id, body FROM reports WHERE guild=? ORDER BY id",
                              (gid,)).fetchall()
            for key, body in rows:
                await channel.send(body, allowed_mentions=discord.AllowedMentions.none())
                with db:
                    db.execute("DELETE FROM reports WHERE id=?", (key,))

    async def check(self):
        async with self.lock:
            self.next_check = 0
            if not self.bot.is_ready():
                return
            try:
                for guild in self.bot.guilds:
                    channel = guild.get_channel(self.channel_id)
                    if channel is None or guild.unavailable:
                        continue
                    await self.deliver(guild.id, channel)
                    revision = self.revision
                    members = {m.id: m.joined_at.isoformat() if m.joined_at else None
                               async for m in guild.fetch_members(limit=None)}
                    if (not members or None in members.values() or len(members) != guild.member_count
                            or revision != self.revision or not self.bot.is_ready() or guild.unavailable):
                        logging.warning("Skipping incomplete or changing membership scan")
                        return
                    self.save(guild.id, members)
                    await self.deliver(guild.id, channel)
                    logging.info("Membership reconciliation complete (%d members)", len(members))
                    self.next_check = time.monotonic() + 86400
                    return
            except Exception:
                logging.exception("Membership reconciliation failed, will retry")


async def setup(bot):
    channel_id = int(os.getenv("USEREXITLOGS") or 0)
    if channel_id:
        await bot.add_cog(MemberReconciliation(bot, Path("data/member_roster.db"), channel_id))
