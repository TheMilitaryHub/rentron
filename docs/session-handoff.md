# Rentron session handoff — December 13, 2026

This is a point-in-time snapshot. Recheck GitHub heads and both hosts before
acting. The controlled repository is **TheMilitaryHub/rentron**;
**Rennygayde-exe/rentron** is the upstream fork source. Follow [AGENTS.md](../AGENTS.md)
and [deployment.md](deployment.md). Ordinary work happens on `local` (or a short
feature branch merged into `local`) and is promoted through PRs `local` → `dev` → `main`.

## Released baseline: v0.2.2

| Environment | Running image | Host / Compose project | Disk at handoff |
|---|---|---|---|
| Production | `ghcr.io/themilitaryhub/rentron:sha-6076fdb11ca3cdce0be62f4f117c7f495f996de6` (`main`) | maynard-doc-vm / `rentron` | 59 GB root, 18 GB free |
| Development | `ghcr.io/themilitaryhub/rentron:dev-sha-6020dcc13dec2d8ac16870472ab67504fb9415ea` (`dev`) | maynard-doc-fed / `rentron-dev` | 55 GB root, 40 GB free |

Both containers were healthy, logged in, completed guild command sync and had
**zero ERROR lines** since startup. Each host holds only its current and previous
Rentron image. Successful runs: [main CI](https://github.com/TheMilitaryHub/rentron/actions/runs/49159054645),
[production deploy](https://github.com/TheMilitaryHub/rentron/actions/runs/49159471681),
[dev CI](https://github.com/TheMilitaryHub/rentron/actions/runs/49158805854),
[dev deploy](https://github.com/TheMilitaryHub/rentron/actions/runs/49156885667).
Local suite: **196 tests passed**.

## What changed this session (PRs #42–#49)

See [CHANGELOG.md](../CHANGELOG.md) for release notes.

**v0.2.1: Phase 0 hardening (#42, #44; promoted by #43, #45, #46)**

- Authorization by ID only: `utils/permissions.py` (`is_staff`, `is_operator`) backs
  `/restart_bot`, `/blackbird`, `/say`, ticket close/claim and `/gitissue`.
  `BOT_OPERATOR_ROLE_IDS` is intentionally **blank** on both hosts (staff-only).
  Ember/Medic ticket tiers still match by role name.
- Removed the `/shellstart` DM shell and dormant `massdata`, `dblookup` and Signal code.
- Logs go to stdout (`docker logs`), `LOG_LEVEL` sets verbosity; a global slash-command
  error handler logs tracebacks and replies privately.
- Dependencies cut from 106 to 50 pins (`requirements.in` + pinned `requirements.txt`);
  image about 1.3 GB. Dependabot targets `local` weekly.
- Release scripts check for 4 GiB free before pulling and prune superseded images after
  a healthy deploy (`deploy/image_hygiene.sh`). Both deploy workflows run these scripts
  **from `main`**.
- CI no longer publishes `:latest`. The weekly **GHCR image retention** workflow keeps the
  newest 10 production and 10 dev images; it is index-aware (platform/attestation
  manifests of kept images are never deleted). First deleting run removed 33 versions;
  all 20 kept images were verified intact.
- PR checklist template (`.github/pull_request_template.md`).

**v0.2.2: log noise and a safety fix (#47; promoted by #48, #49)**

- MC top-money sync is disabled when `MC_TOP_MONEY_FILE` is unset (as on both hosts) and
  skips, changing no roles, when the file is missing, unreadable or empty. Previously it
  could strip the role from every holder.
- `!`-prefixed messages no longer log `CommandNotFound`; each log line prints once.

## Host and GitHub changes made by hand

- **maynard-doc-fed:** root filesystem was 100% full (15 stale images) and the first
  v0.2.1 dev pull failed. Removed 14 unused Rentron images and grew the root LV
  35 → 55 GB (`lvextend -r -L +20G`, XFS online); about 23 GB remains unallocated.
- **maynard-doc-vm:** 90% full. Removed 10 superseded `sha-` images and the unused
  `:latest`; no resize (about 19.5 GB unallocated in `ubuntu-vg`). Shared host: TVP,
  Nextcloud, Guacamole and others run there. Touch only Rentron containers and images.
- **GitHub:** secret scanning and push protection on; `production` environment limited to
  `main`; new ruleset **Require approval on main** (1 review, admin bypass via PR only)
  alongside **Protect dev and main** (PR + `verify`, no bypass). Runner groups
  `rentron-production` / `rentron-dev` were audited: one runner each, this repository
  only, pinned to `deploy.yml` / `deploy-dev.yml` at `refs/heads/main`. See the settings
  table in [deployment.md](deployment.md#enforced-repository-settings-verified-december-2026).
- No `.env`, state or application data was changed on either host.

## Access notes

- `ssh maynard-doc-fed` (dev) works with passwordless `sudo -n`.
- `ssh root@maynard-doc-vm` (production). The `stephanie` and `bryan` accounts do not
  accept this workstation's keys.
- The local git checkout has no configured identity; commits used
  `Steph <463486+bjmaynard01@users.noreply.github.com>` via `git -c`.
- `gh` is authenticated with `admin:org` and `read:packages` scopes.

## Open items and next steps

Manual checks not yet reported in tmh_dev or production:

- `/say`, ticket close and `/restart_bot` with a staff and a non-staff account.
- Music and TTS playback after the dependency trim.
- `v0.2.1-dev`/`v0.2.2` startup alerts in the operations channels.
- Earlier onboarding checks (Pending → Verified + branch role on approval) remain
  unrevalidated; use `/app_reset` for test applications.

**Phase 1** (complete, v0.3.0 and v0.4.0):

1. `/healthz` gateway health check; Uptime Kuma Push monitors #48 Rentron Prod and
   #49 Rentron Dev (group Rentron, on maynard-doc-fed) receive a heartbeat every
   60 s over the LAN. Outage alerting was tested on dev.
2. Nightly 02:15 restic backups on both hosts to the NAS (192.168.130.17), with
   restore tests passed on both; local deploy archives trimmed to 10. Kuma monitors
   #50/#51 alert on a failed or missing backup. See the backups section of
   [deployment.md](deployment.md).
3. `/massshadowgenerator` preview and confirmation, exact-name matching, protected
   accounts and invoker in the audit-log reason.

Other known risks are listed in [rentron-overview.md §11](rentron-overview.md#11-risks-and-defects-found-during-review)
and [rentron-scheduled-jobs.md](rentron-scheduled-jobs.md). The generated Word documents
under `docs/word/` predate v0.2.1 (they still mention `/shellstart`) and were not regenerated.

## Repository and checkout state

At handoff `main`, `dev` and `local` had identical tracked contents apart from this
documentation refresh. Feature branches from this session were deleted after merge.
The detached checkout under `/home/stephanie/.codex/worktrees/289a/rentron` is an older
external snapshot; leave it alone. The ignored local `data/emoji_imports.db` and the
private archive under `.git/session-archives/` from the previous session are preserved.

## Start a new session

> Continue in TheMilitaryHub/rentron from AGENTS.md and docs/session-handoff.md.
> Work on local or a feature branch into local. Recheck GitHub heads, PRs, checkout
> status and both hosts. v0.2.2 is in production and dev, both healthy with zero errors.
> Phase 0 hardening and image hygiene are done; Phase 1 (health monitoring, off-host
> backups, safer mass-ban) is proposed but not started. Preserve drafts and ignored state.
