# Rentron session handoff — December 14, 2026

This is a point-in-time snapshot. Recheck GitHub heads, open PRs and both hosts
before acting. The controlled repository is **TheMilitaryHub/rentron**;
**Rennygayde-exe/rentron** is the upstream fork source. Follow [AGENTS.md](../AGENTS.md)
and [deployment.md](deployment.md). Ordinary work happens on a short feature branch
merged into `local`, then promoted by PR `local` → `dev` → `main`.

## Versioning rule (from December 14)

The owner's rule: bug fixes and new features raise the **minor** number; security
revisions raise the **patch** number; a release with both raises both. The patch
number never resets (from 0.4.1: features → 0.5.1, security → 0.4.2, both → 0.5.2).
Major stays for breaking releases. Recorded in [deployment.md → release notes](deployment.md) and AGENTS.md.

## Released baseline: v0.4.1 (Phase 2 security fixes)

The Phase 2 code (PR #64 → #65 → #66) reached production on December 14 at 02:50 UTC,
while the changelog still had it under `[Unreleased]`, so the running builds report
**v0.4.0**. The `release-0.4.1` branch dates that entry as **0.4.1** and refreshes the
docs; once it is promoted to `dev` and `main`, both hosts rebuild and post one startup
alert each showing v0.4.1. Check which state you are in before acting.

| Environment | Running image at writing | Host / Compose project | Disk free |
|---|---|---|---|
| Production | `ghcr.io/themilitaryhub/rentron:sha-a2acbdf52bedbc90451919b9f21b53aabe10626c` (`main`, labelled v0.4.0) | maynard-doc-vm / `rentron` (container `rentron-rentron-1`) | 18 GB of 59 GB |
| Development | `ghcr.io/themilitaryhub/rentron:dev-sha-8d7c608e9d6bb8d69f568c7eddb65cbabdc8643f` (`dev`, labelled v0.4.0-dev) | maynard-doc-fed / `rentron-dev` (container `rentron-dev-rentron-1`) | 40 GB of 55 GB |

Both containers were healthy, up 13 hours, with no ERROR lines in their logs. Branch
heads at writing: `main` a2acbdf, `dev` 8d7c608, `local` aae6bd1; no open PRs before
the v0.4.1 release PRs.

## Releases so far

See [CHANGELOG.md](../CHANGELOG.md).

- **v0.2.1 / v0.2.2 — Phase 0 hardening.** ID-based authorization (`utils/permissions.py`),
  removed the DM shell and dormant code, stdout logging, 50 pinned dependencies,
  image hygiene in the release scripts, index-aware weekly GHCR retention (10 + 10),
  MC money-role safety fix, log-noise fixes.
- **v0.3.0 — health and monitoring.** `/healthz` on the loopback control API backs the
  Compose health check; `utils/kuma_push.py` heartbeats to Uptime Kuma every 60 s.
- **v0.4.0 — Phase 1 close-out.** Startup alert once per image, nightly off-host
  backups, `/massshadowgenerator` preview and confirmation.
- **v0.4.1 — Phase 2 security fixes** from the December 7 Codex scan
  ([status](security-scans/2026-12-07/status.md)): all four findings fixed.
  - Self-service role menus, reaction roles and panels check the configuring member's
    hierarchy and never hand out @everyone, integration-managed or moderator roles (finding 1).
  - `/attach_search` checks the searched and log channels (finding 2).
  - Ember/Medic tickets use `EMBER_ROLE_ID`/`MEDIC_ROLE_ID`, matching by name with a
    warning only while unset (finding 3).
  - `/say` checks the target channel and limits pings to the member's own rights (finding 4).
  - Scheduled messages and `!remind` deliver with the author's own rights (overview §11 item 6).
  - Tests: `tests/test_target_permissions.py`.

## Configuration state (no values recorded)

| Setting | Production | Development |
|---|---|---|
| `EMBER_ROLE_ID`, `MEDIC_ROLE_ID` | set | set December 14 in `.env`; the running container predates them and picks them up on its next recreate (the v0.4.1 dev deploy) |
| `BOT_OPERATOR_ROLE_IDS` | unset | unset |

## Operations (added December 13)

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
Each run also trims `backups/state-*.tgz` to the newest 10. The first scheduled (cron)
runs at 02:15 on December 14 completed on both hosts.

Not Rentron's, but seen: production's `backup-nextcloud-data.sh` (separate repository,
`/root/.restic-nextcloud.env`) failed on December 13 with `Fatal: DecodeIndex`. The
owner was told; nothing was changed.

### Host changes by hand (December 13)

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

- Promote v0.4.1 (`release-0.4.1` → `local` → `dev` → `main`); confirm both startup
  alerts show v0.4.1 and both containers are healthy.
- In tmh_dev, exercise the v0.4.1 refusals: a role menu/panel/reaction role offering a
  role above the configurer's own, `/attach_search` on a channel the member cannot read,
  `/say` into a channel the member cannot post in, and a scheduled post with an
  `@everyone` ping from a member without Mention Everyone.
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
  `/purgechannel` (3), high-risk roster (7), tickets (8), resource review buttons (9),
  content-prune defaults (11), `/set_prune_config` side effect (12). Items 3, 11 and 12
  are destructive-action safety and would ship as patch (security) releases; 7–9 are
  mostly bug fixes (minor); a release with both bumps both.
- `snapshots/` (weekly server snapshots inside `/state`) still has no retention.
- Owner's own list in [todo.md](todo.md) (MariaDB migration, LLM alert triage, nightly
  docs sync). Only tick items there once agreed done; never add or reword them.
- `docs/word/` was generated for v0.4.0; regenerate only when the owner asks.

## Start a new session

> Continue in TheMilitaryHub/rentron from AGENTS.md and docs/session-handoff.md.
> Recheck GitHub heads, open PRs, checkout status and both hosts. v0.4.1 (Phase 2
> security fixes from the December 7 Codex scan) is done; confirm it is promoted and
> both hosts report v0.4.1. Versioning: features and bug fixes bump minor, security
> revisions bump patch, both bumps both; patch never resets. Then agree the next phase with the owner (overview §11 items).
> Never print tokens, push URLs, restic passwords or `.env` contents. Preserve drafts
> and ignored state.
