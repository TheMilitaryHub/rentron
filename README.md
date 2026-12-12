<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue?style=for-the-badge&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/discord.py-2.7.1-5865F2?style=for-the-badge&logo=discord&logoColor=white">
  <img src="https://img.shields.io/badge/platform-linux-brightgreen?style=for-the-badge&logo=linux&logoColor=white">
  <img src="https://img.shields.io/badge/license-MIT-purple?style=for-the-badge">
</p>

<h1 align="center">Rentron</h1>

<p align="center">
  A Discord bot for member onboarding, moderation, ticketing and OSINT.
</p>

---

## Features

| Area | What it does |
|---|---|
| **Applications** | DM-based application flow with staff review, approve / deny / open-ticket actions and pending tracking |
| **Tickets** | Private channels created on demand, with transcript export |
| **Verification** | Captcha gate on join, backed by a persistent view |
| **Moderation** | Kick, ban, timeout, audit log access, mass actions, keyword alerts, regex history search |
| **Roles** | Self-service role panels, reaction role menus and per-member colour roles |
| **XP** | Message-based levelling with cooldowns, leaderboard and opt-out |
| **Feedback** | Anonymous submission panels |
| **OSINT** | Optional [Blackbird](https://github.com/p1ngul1n0/blackbird) integration with argument passthrough |
| **Media** | Music playback (yt-dlp + FFmpeg) and TTS via edge-tts |
| **Encryption** | Fernet encode / decode with PGP-wrapped output and per-user GPG key linking |
| **Scheduling** | Scheduled messages, content pruning and guild snapshots |
| **Calendar** | Google Calendar view via a service account |
| **Minecraft** | Whitelist management and top-balance role sync |
| **Resources** | Airtable-backed resource directory with a submission flow |
| **Emoji** | `/yoink` previews custom emoji imports from pasted emoji/CDN links, messages, or CSV; `/importemoji` remains available |

## Importing custom emoji

Run `/yoink` in the destination server with **exactly one** of `emojis`, `message`,
or `csv`. Both you and the bot need **Manage Expressions**. Every import starts with
a private preview listing source IDs, proposed names, animation, skips and rejected
items. Only you can click **Import** or **Cancel**. Cancel or a two-minute preview
timeout creates nothing. A bot restart invalidates pending previews; run the command
again. Import rechecks permissions, names, duplicates and separate static/animated
capacity. If the preview name becomes occupied, run a fresh preview for that item.

Examples (replace the example IDs with real Discord IDs):

```text
/yoink emojis:<:wave:123456789012345678> name:hello
/yoink emojis:<:wave:123456789012345678> <a:dance:123456789012345679>
/yoink emojis:https://cdn.discordapp.com/emojis/123456789012345678.png
/yoink emojis:https://cdn.discordapp.com/emojis/123456789012345678.png https://cdn.discordapp.com/emojis/123456789012345679.gif
/yoink message:https://discord.com/channels/111111111111111111/222222222222222222/333333333333333333
/yoink message:333333333333333333 channel:#emoji-source
/yoink csv:<attach emoji-list.csv>
```

Pasted lists may use spaces, commas or newlines. `name` only applies to a single
pasted item, before deduplication. Image links must use HTTPS on `cdn.discordapp.com`
or `media.discordapp.net` with an `/emojis/ID.png`, `.gif`, `.webp`, `.jpg` or `.jpeg`
path. Animation is detected from the image bytes, so a `.png` URL can still import
the original animated emoji. Message mode scans custom emoji in text, embed text
(including fields, footer and author), and reactions. Both you and the bot must have
View Channel and Read Message History in the source channel, and membership for a
private thread unless Manage Threads permits access. Cross-server message links
require both of you to be members of that source server.

CSV attachments must be UTF-8, at most 64 KiB, with exactly these headers (either
order). Each nonblank row contains one Discord emoji CDN URL and a name:

```csv
url,name
https://cdn.discordapp.com/emojis/123456789012345678.png,wave
https://cdn.discordapp.com/emojis/123456789012345679.gif,
```

A blank CSV name or a pasted CDN link uses `emoji_<source-ID>`. Names are sanitized
to 2–32 ASCII letters, digits or underscores; a name with no usable characters is
rejected. Conflicts use deterministic `_2`, `_3`, … suffixes. Invalid CSV rows are
identified by row number in the preview; Import confirms only valid ready rows.
Malformed headers/CSV reject the submission. Submit at most 50 items per request;
images must be at most 256 KiB. Large private reports are attached as text so every
item remains visible. Preview preparation and creation each have a two-minute work
budget for the command's wait; slow CDN responses or Discord rate limits may require
a smaller batch. If an accepted creation is still in flight at the deadline, it may
finish in the background. The server stays locked until that request settles and
its successful mapping is saved; remaining items stop. A private result update follows
when possible. This also avoids cancelling discord.py while it holds a global
rate-limit gate.
Individual failures preserve successful imports and appear in the final counts.

`/importemoji message:<link-or-ID> channel:<optional-channel>` uses the same preview
and import logic. A bare message ID defaults to the current channel for both commands.

Duplicate identity is tracked per destination server in `data/emoji_imports.db`,
inside the existing persistent container state. Keep this database in state backups.
Sources already in the server or mapped to an existing imported emoji are skipped;
deleting the mapped destination permits reimport. Matching names alone never prove
a duplicate. Concurrent imports for a server are serialized; a busy confirmation
asks you to retry. Mappings are saved after each successful creation. Discord and
SQLite cannot commit atomically: a crash, disk failure, or uncertain network timeout
around creation may leave an unmapped emoji. The result warns when this is detected;
check server emoji before retrying an uncertain source.

After Stephanie merges this branch into `dev`, validate with Rennybot_Dev in tmh_dev:
check slash-command sync/headroom, all three input modes, static and animated imports,
Cancel/timeout, permission denial, duplicate skips and delete/reimport. Confirm restart
persistence and private result visibility. Production merge/deployment stays with Stephanie.

## Layout

```
bot.py        Core: client, startup wiring, control API
commands/     Cogs, one per feature area
utils/        Shared helpers
tools/        Standalone maintenance scripts
data/         Runtime state and config (gitignored)
```

## Requirements

- Python 3.11+
- FFmpeg (for music)
- GPG (for encode / decode)
- Blackbird (optional, for OSINT)

## Setup

```bash
git clone https://github.com/Rennygayde-exe/rentron.git
cd rentron

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env_sample .env
```

Fill in `.env`. Every setting is documented inline in `.env_sample`. The minimum to start is
`DISCORD_BOT_TOKEN`, `HOME_GUILD_ID` and `STAFF_ROLE_ID`.

Set roles by ID rather than name. Without an ID the bot falls back to matching on role name, and it
refuses to act when the name is ambiguous.

```bash
python bot.py
```

## Container development and deployment

Work on the `local` branch and promote code through `dev` to `main`. GitHub Actions tests and builds every branch; a successful `main` build publishes a commit-tagged image. Production deployment to `maynard-doc-vm` is a separate manual workflow. See the [development and VM guide](docs/deployment.md) and [guided Discord cutover](docs/discord-cutover.md). The Discord bot token is reset and installed by an administrator on the VM, never by CI.

### As a service

```ini
# /etc/systemd/system/rentron.service
[Unit]
Description=Rentron
After=network.target

[Service]
User=YOUR_USER
WorkingDirectory=/path/to/rentron
ExecStart=/path/to/rentron/.venv/bin/python /path/to/rentron/bot.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## Notes

**Startup is not fault tolerant.** Command sync and persistent view registration happen during
startup with no per-step error handling. If something raises early, slash commands and button
handlers go dead while the bot still appears online. The control API binds last, so a bound socket is
the only reliable proof startup finished.

**Discord caps global slash commands at 100.** Check headroom before adding a flat command. An
`app_commands.Group` costs one slot regardless of how many subcommands it holds.

**Never run `git add -A` here.** Databases, logs and credentials live alongside the source and a
blanket add will stage them. Use explicit paths.

## Troubleshooting

**Music is broken.** Check the environment before the code. Every outage so far has been one of
three things: FFmpeg missing, `yt-dlp` out of date, or `discord.py-self` installed over `discord.py`
(clobbers the voice gateway, surfaces as WebSocket 4017).

**Buttons stopped working after a restart.** Persistent views were not re-registered, which usually
means startup died early.

## License

MIT.
