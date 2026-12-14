# Rentron session handoff — December 13, 2026 (evening)

This is a point-in-time snapshot. Recheck GitHub heads, open PRs and both hosts
before acting. The controlled repository is **TheMilitaryHub/rentron**;
**Rennygayde-exe/rentron** is the upstream fork source. Follow [AGENTS.md](../AGENTS.md)
and [deployment.md](deployment.md). Ordinary work happens on a short feature branch
merged into `local`, then promoted by PR `local` → `dev` → `main`.

## Released baseline: v0.4.0 (Phase 0 and Phase 1 complete)

| Environment | Running image | Host / Compose project | Disk free |
|---|---|---|---|
| Production | `ghcr.io/themilitaryhub/rentron:sha-e7396f005c93cd5cc7d4f94a5a9f149423393b95` (`main`, v0.4.0) | maynard-doc-vm / `rentron` | 18 GB of 59 GB |
| Development | `ghcr.io/themilitaryhub/rentron:dev-sha-415a88ef67d5146c4f3ced01483ff6ce8f2b29c0` (`dev`, v0.4.0-dev) | maynard-doc-fed / `rentron-dev` | 40 GB of 55 GB |

Both containers were healthy (`/healthz` 200, latency 20–40 ms), heartbeating to Uptime
Kuma, with no ERROR lines. Local test suite: **232 tests pass**.

Branch heads at handoff: `main` e7396f0, `dev` 415a88e, `local` = `dev` plus the
regenerated Word documents (#61) and this handoff. **PR #62 (`local` → `dev`) is open**:
it stages those docs-only changes in `dev`, to reach `main` with the next code push.
Merging it rebuilds the dev image and posts one v0.4.0-dev startup alert.

## Releases this session

See [CHANGELOG.md](../CHANGELOG.md).

- **v0.2.1 / v0.2.2 — Phase 0 hardening.** ID-based authorization (`utils/permissions.py`),
  removed the DM shell and dormant code, stdout logging, 50 pinned dependencies,
  image hygiene in the release scripts, index-aware weekly GHCR retention (10 + 10),
  MC money-role safety fix, log-noise fixes.
- **v0.3.0 — health and monitoring.** `/healthz` on the loopback control API (gateway
  ready, latency under `HEALTH_MAX_LATENCY_SECONDS`) backs the Compose health check;
  `utils/kuma_push.py` heartbeats to Uptime Kuma every 60 s.
- **v0.4.0 — Phase 1 close-out.**
  - Startup alert posted **once per image** (`/state/last_startup_alert.txt`); a plain
    restart of the same build posts nothing.
  - Nightly off-host backups (`deploy/state_snapshot.py`, `deploy/backup-rentron.sh`).
  - `/massshadowgenerator` preview and confirmation (`utils/mass_ban.py`): private
    preview with the full plan, invoker-only confirm button (5 min), exact-name matching
    only (none when the member list is incomplete), protected owner/invoker/bot/staff/
    higher roles, invoker named in each audit-log reason.
- **Docs:** Word documents under `docs/word/` regenerated as Draft v0.2 (v0.4.0).

## Operations added this session

### Monitoring (Uptime Kuma)

Kuma 2.5.7 runs on maynard-doc-fed. Web UI `https://kuma.maynardfolks.com` (behind
nginx-proxy-manager with an ACL, 2FA login); the bots push over the LAN to
`http://192.168.130.18:3001/api/push/<token>` because the proxy ACL blocks them.

| Monitor | Type | Fed by | Alerts to (Discord notification) |
|---|---|---|---|
| #47 Rentron | group | — | — |
| #48 Rentron Prod | Push, 120 s, 1 retry | `UPTIME_KUMA_PUSH_URL` in `/srv/rentron/.env` | #5 Rentron Prod Monitor |
| #49 Rentron Dev | Push, 120 s, 1 retry | `UPTIME_KUMA_PUSH_URL` in `/srv/rentron-dev/.env` | #4 RennyBotDev |
| #50 Rentron Backup Prod | Push, 26 h, 0 retries | `RENTRON_BACKUP_PUSH_URL` in `/etc/rentron-backup.conf` | #5 |
| #51 Rentron Backup Dev | Push, 26 h, 0 retries | same, on maynard-doc-fed | #4 |

Tested: stopping the dev bot turned #49 DOWN after about 3.5 minutes and alerted
RennyBotDev; a forced dev backup failure turned #51 DOWN immediately. Push tokens are
credentials: never print them. Copies of the four push URLs are in
`~/.config/rentron-ops/` on the workstation (mode 600). Kuma API access used the
`uptime-kuma-api` Python library with a 2FA login; the session token
(`~/.config/rentron-ops/kuma.token`) may have been deleted by the owner — a new login
needs a fresh 2FA code from them.

### Nightly backups (restic to the NAS)

Full procedure, config format and restore test: [deployment.md → Nightly off-host backups](deployment.md#nightly-off-host-backups).

| | Production (maynard-doc-vm) | Development (maynard-doc-fed) |
|---|---|---|
| NAS share | `192.168.130.17:/mnt/zpool_backup/container_backups/maynard-doc-vm` at `/mnt/container_backups` (pre-existing) | `…/container_backups/maynard-doc-fed` at `/mnt/container_backups` (fstab entry added; `/etc/fstab.bak-rentron-backup`) |
| restic repository | the host's existing repository (other container jobs share it; 169 snapshots) | new, dedicated; password generated into `/root/.restic.env`, owner keeps off-host copies |
| Tag / retention | `rentron`; 14 daily, 8 weekly, 6 monthly | `rentron-dev`; same |
| Schedule / log | root crontab 02:15, `/var/log/restic-backup.log` | root crontab 02:15, `/var/log/rentron-backup.log` (logrotate) |
| Scripts | `/usr/local/lib/rentron-backup/` (installed from `main`) | same |

Restore tests passed on both hosts (all files matched the manifest, every database
passed `integrity_check`, row counts matched live, `.env`/`compose.yaml` matched).
Each run also trims `backups/state-*.tgz` to the newest 10. **The first scheduled
(cron) runs happen at 02:15 on December 14**; check both logs and monitors #50/#51.

Not Rentron's, but seen: production's `backup-nextcloud-data.sh` (separate repository,
`/root/.restic-nextcloud.env`) failed on December 13 with `Fatal: DecodeIndex`. The
owner was told; nothing was changed.

### Host changes by hand (all hosts, this session)

- maynard-doc-fed: root LV grown 35 → 55 GB; old images removed; restic installed;
  NAS mount, backup scripts, config, cron and logrotate added; `.env` gained
  `UPTIME_KUMA_PUSH_URL` (backup `/srv/rentron-dev/backups/env-20261213T211225Z.bak`).
- maynard-doc-vm: old images removed; `.env` gained `UPTIME_KUMA_PUSH_URL` (backup
  `/srv/rentron/backups/env-20261213T211242Z.bak`); backup scripts, config and one cron
  line added (crontab backup `/root/crontab-before-rentron-backup-20261213T235408Z`).
- GitHub: secret scanning and push protection, `production` environment limited to
  `main`, ruleset **Require approval on main** (owner bypasses through a PR with
  "Merge without waiting for requirements"; the box appears only after `verify` passes).

## Access notes

- `ssh maynard-doc-fed` (dev) with passwordless `sudo -n`; `ssh root@maynard-doc-vm`
  (production, shared with TVP, Nextcloud, Guacamole, NPM and others).
- The checkout has no git identity; commit with
  `git -c user.name="Steph" -c user.email="463486+bjmaynard01@users.noreply.github.com"`.
- CI runs only on PRs into `dev` and `main`; PRs into `local` have no checks, so run the
  suite locally first. **CI and the image use Python 3.12**: a newer local Python can
  hide errors (lazy annotations hid a missing name until the image build). Before
  promoting code, build the image and run the CI extension-load check
  (`.github/workflows/ci.yml`).
- Leave alone: the detached older checkout under `/home/stephanie/.codex/worktrees/289a/rentron`,
  the ignored local `data/emoji_imports.db` and the private archive under
  `.git/session-archives/`.
- The owner merges `dev` and `main` PRs; `local` merges of finished work are done by the
  agent when asked.

## Open items

Waiting on checks (no failures reported, just not yet done):

- First cron backups at 02:15 December 14 on both hosts (logs, #50/#51 green).
- `/massshadowgenerator` in tmh_dev with a small list: preview counts, Cancel, another
  user's click refused, Confirm, audit-log reason.
- Earlier manual checks still unreported: `/say`, ticket close and `/restart_bot` with
  staff and non-staff accounts; music/TTS after the dependency trim; onboarding
  (Pending → Verified + branch role), using `/app_reset` for test applications.
- `BOT_OPERATOR_ROLE_IDS` is blank on both hosts, so only admins and the Staff role can
  use `/restart_bot` and `/blackbird`. If S6 Professional should keep that access, the
  owner must add its role ID.

Candidate next work (none started; confirm with the owner):

- Remaining risks in [rentron-overview.md §11](rentron-overview.md#11-risks-and-defects-found-during-review):
  `/purgechannel` (3), `/attach_search` cross-channel leak (5), scheduler mention abuse
  (6), high-risk roster (7), tickets (8), resource review buttons (9), content-prune
  defaults (11), `/set_prune_config` side effect (12).
- `snapshots/` (weekly server snapshots inside `/state`) still has no retention.
- Owner's own list in [todo.md](todo.md) (MariaDB migration, LLM alert triage, nightly
  docs sync). Only tick items there once agreed done; never add or reword them.

## Start a new session

> Continue in TheMilitaryHub/rentron from AGENTS.md and docs/session-handoff.md.
> Recheck GitHub heads, open PRs (#62 stages docs in dev), checkout status and both
> hosts. v0.4.0 runs in production and dev; Phase 0 and Phase 1 (health monitoring with
> Uptime Kuma, nightly restic backups to the NAS, safer /massshadowgenerator) are done.
> First check the 02:15 backup runs and Kuma monitors #48–#51, then agree the next
> phase with the owner. Never print tokens, push URLs, restic passwords or `.env`
> contents. Preserve drafts and ignored state.
