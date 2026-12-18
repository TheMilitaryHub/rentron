# Changelog

## [0.5.1] - 2026-12-18

- Rentron reports missed joins, departures and rejoins to the configured exit log after connecting, resuming a Discord session and daily. The first full roster sets a silent baseline.

## [0.4.1] - 2026-12-14

Security fixes from the December 7 Codex security scan (`docs/security-scans/2026-12-07/`) and §11 of the overview:

- Self-service role menus, reaction roles and role panels refuse, when configured, any role at or above the configuring member's highest role (the owner is exempt), and never hand out the everyone role, integration-managed roles or roles with moderator permissions (Administrator, Manage Roles, Ban Members and similar), including on menus configured before this fix (scan finding 1).
- `/attach_search` requires View Channel and Read Message History in the channel it searches, and View Channel and Send Messages in the optional log channel (scan finding 2).
- `/say` requires View Channel and Send Messages (and Attach Files for files) in the target channel, and pings only what the member could ping there (scan finding 4).
- Ember and Medic tickets use `EMBER_ROLE_ID` and `MEDIC_ROLE_ID` for claiming, channel access and pings. While unset they still match by name and log a warning (rest of scan finding 3).
- Scheduled messages and `!remind` require View Channel and Send Messages; at delivery the author must still be able to post there, and the bot pings only what the author could ping (overview §11 item 6).

## [0.4.0] - 2026-12-13

- The startup alert with release notes is posted once per build; restarting the same build no longer repeats it (Uptime Kuma reports restarts and outages).
- Nightly off-host backups: `deploy/state_snapshot.py` takes a consistent copy of `/state` while the bot runs (SQLite online backup, integrity check, checksum manifest), and `deploy/backup-rentron.sh` stores it with `.env` and `compose.yaml` in an encrypted restic repository on the NAS, applies 14 daily / 8 weekly / 6 monthly retention and keeps the newest 10 local deploy archives.
- Backup failures are reported from an exit handler, so every failure logs `FAILED` and pushes `down` to the optional Uptime Kuma backup monitor (a missing credentials file previously exited silently).
- `/massshadowgenerator` now previews before banning: a private summary with the full plan attached, and bans only after its invoker presses the confirm button within 5 minutes. Names must match exactly one member (no substring matching, no name fallback after a failed ID ban, and none at all if the member list is incomplete). The owner, invoker, bot, staff and anyone at or above the invoker's top role are never banned. Each ban's audit-log reason names who ran it; the result is posted in the channel. Lists are capped at 1 MB and 2,000 entries.

## [0.3.0] - 2026-12-13

- Health endpoint: `/healthz` on the loopback control API reports healthy only when startup finished, the Discord gateway is ready and latency is under `HEALTH_MAX_LATENCY_SECONDS` (default 10). The container health check now uses it instead of only testing that the port is open.
- Uptime Kuma heartbeat: with `UPTIME_KUMA_PUSH_URL` set, the bot pushes up (with gateway latency) or down (with the reason) every 60 s; Kuma alerts when pushes stop.
- HTTP access lines from the control API are no longer logged at INFO.

## [0.2.2] - 2026-12-13

- Minecraft top-money role sync no longer runs when `MC_TOP_MONEY_FILE` is unset, and skips (changing no roles) when the file is missing, unreadable or empty instead of stripping the role from every holder. Problems are logged once per change instead of every 90 seconds.
- Messages that merely start with `!` no longer log `CommandNotFound` errors.
- Each log line appears once in `docker logs` (discord.py's duplicate handler is disabled).

## [0.2.1] - 2026-12-12

- Security hardening: privileged commands (`/restart_bot`, `/blackbird`, `/say`, ticket close, ticket claiming for Staff, `/gitissue`) now authorize by `STAFF_ROLE_ID`, Discord permissions, or the new `BOT_OPERATOR_ROLE_IDS`, never by role name. Application ticket channels no longer fall back to a role named "Staff".
- Removed the Discord DM shell (`/shellstart`), and dormant `massdata`, `dblookup` and Signal modules.
- Logs now go to stdout (`docker logs`) instead of an unread in-memory buffer; `LOG_LEVEL` sets verbosity.
- Unhandled slash-command errors are logged with tracebacks and users get a clear private reply.
- Release scripts check for at least 4 GiB free (`RENTRON_MIN_FREE_GB`) before pulling and, after a healthy deploy, remove superseded Rentron images while keeping the current and previous ones for rollback.
- CI no longer publishes `:latest`. A weekly **GHCR image retention** workflow keeps the newest 10 production and 10 dev images in the registry and deletes older ones.
- Runtime dependencies trimmed to what the bot imports, with a fully pinned lock; Dependabot opens weekly update PRs against `local`.

## [0.2.0] - 2026-12-12

- `/yoink server_id:<ID> export_csv:true` privately exports the full server emoji list as an editable CSV with original names, ready to trim and upload through `/yoink csv:`.
- `EMOJI_IMPORT_MAX_ITEMS` configures the CSV, pasted and message import limit from 1 to 1000, defaulting to 50; existing file, time, rate and capacity limits still apply.

## [0.1.0] - 2026-12-11

- Startup alerts show the Rentron version, build commit, and release notes.
- Dev builds can post startup alerts to the separate test server.
- `/yoink` lets members with Manage Expressions preview and import custom emoji from raw emoji IDs (single or comma-separated lists), Discord CDN links, pasted emoji, messages, or CSV files.
- `/yoink server_id:` imports from bot-joined or Discoverable servers, with full-list previews, capacity counts and resumable preparation for large servers.
- Dev-only `/clearemojis` previews and confirms clearing tmh_dev's custom emoji library, with pinned identity checks, import locking and private results.
