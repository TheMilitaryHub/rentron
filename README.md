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

## Layout

```
bot.py        Core: client, startup wiring, control API
commands/     Cogs, one per feature area
utils/        Shared helpers
tools/        Standalone maintenance scripts
deploy/       Compose definitions, preflight, release, and dev server tools
docs/         Operations guides and current-session handoff
web_assets/   Ticket verification example image
data/         Runtime state and config (gitignored)
```

## Requirements

- Python 3.11+
- FFmpeg (for music)
- GPG (for encode / decode)
- Blackbird (optional, for OSINT)

## Setup

```bash
git clone https://github.com/TheMilitaryHub/rentron.git
cd rentron

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env_sample .env
```

Fill in `.env` using `.env_sample`. Production also needs the application review,
ticket, and role IDs listed in the [deployment guide](docs/deployment.md). Run its
preflight before connecting a token to a new host.

Set roles by ID rather than name. Without an ID the bot falls back to matching on role name, and it
refuses to act when the name is ambiguous.

```bash
python bot.py
```

## Container development and deployment

Work on the `local` branch and promote code through pull requests to `dev`, then `main`, in **TheMilitaryHub/rentron**. `Rentron CI` runs tests and image checks. A successful `dev` push publishes an immutable development image and automatically deploys it to `maynard-doc-fed`; a successful `main` push does the same for production on `maynard-doc-vm`. The two bots have separate Discord applications, tokens, Compose projects, and SQLite state. Manual preflight and deploy runs remain available. See the [development and VM guide](docs/deployment.md), [dev server guide](docs/dev-server-setup.md), and [Discord cutover guide](docs/discord-cutover.md). Tokens and webhook URLs stay in the hosts' private `.env` files, never in GitHub.

### Application behavior

Joining sends a verification DM; it does **not** grant `Pending Application`. After a completed application submission, the bot grants that role only when `ASSIGN_PENDING_ROLE_ON_SUBMISSION=1`. Both live hosts had the flag enabled when the [session handoff](docs/session-handoff.md) was written; the sample files default it to `0`. Approval adds `Verified` and the selected branch role, removes `Pending Application`, updates the nickname, and sends a DM. The Current / Former / DEP answer does not assign a status role. A declined application blocks another attempt until a staff member with Manage Server runs `/app_reset user:@member reason:<reason>`; edit neither the SQLite row nor the old review card directly.

The dev server uses a deliberate `#start-here` gate, while production directs new members to `#check-in`. This is a known channel-path difference, documented in the [dev gate guide](docs/dev-entry-gate.md).

### Continue work in another chat

Read [AGENTS.md](AGENTS.md) and the dated [session handoff](docs/session-handoff.md). The handoff includes the live deployment snapshot, verified behavior, open checks, and a ready-to-paste starting prompt. Recheck live status before changing either host.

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

**Use the container health check, not Discord presence alone.** Startup registers commands and
persistent views before the loopback control API binds. A healthy container therefore indicates
those startup steps completed. Check logs when the container is restarting or unhealthy.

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
