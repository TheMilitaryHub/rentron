# Rentron agent guidance

Start with [docs/session-handoff.md](docs/session-handoff.md) for the dated state of this work. Recheck GitHub branch heads and both hosts before relying on that snapshot. [docs/deployment.md](docs/deployment.md) is the operations guide.

## Repository and workflow

- The controlled repository is `TheMilitaryHub/rentron`; `Rennygayde-exe/rentron` is the upstream fork source. Check PR base and head repositories before creating or merging a PR.
- Make ordinary changes on `local`. Promote by PR from `local` to `dev`, then from `dev` to `main`. Do not commit code directly to `dev` or `main`.
- `dev` deploys to `maynard-doc-fed` and the separate `tmh_dev` Discord server. `main` deploys to `maynard-doc-vm` and the production TMH server. Keep their tokens, state, and Compose projects separate.
- Versioning (owner's rule): bug fixes and new features raise the minor number, security revisions raise the patch number, a release with both raises both, and the patch number never resets (from 0.4.1: features 0.5.1, security 0.4.2, both 0.5.2). The first dated `CHANGELOG.md` heading is the version baked into the image; see `docs/deployment.md` → release notes.
- Run `python -m unittest discover -s tests -v` for code changes; CI also validates both Compose files, builds the image, and checks startup. Confirm the relevant GitHub run and container health after a deployment.
- For larger work, branch from `local` (e.g. `phase-0-hardening`), PR into `local`, then delete the branch. Fill in the PR template: changelog entry, docs, both env samples (`.env_sample`, `deploy/dev.env.sample`), tests and deployment notes.
- `main` requires one approving review; the owner bypasses it through a PR only ("Merge without waiting for requirements"). The `verify` check can never be bypassed. Enforced GitHub settings are recorded in `docs/deployment.md`; update that table whenever they change.
- Both deploy workflows run `deploy/release*.sh` from `main`, so release-script changes take effect only after reaching `main`.
- Authorize with `utils/permissions.py` (`is_staff`, `is_operator`): never by role name. Dependencies: edit `requirements.in`, regenerate the pinned `requirements.txt`, and add only imported packages. Numeric settings in env samples must be `0` or commented out, never blank.

## Data and safety

- Never print or commit bot tokens, webhook URLs, application documents, private server exports, SQLite databases, or VM `.env` contents. Ask for only nonsecret status when diagnosing configuration.
- Save future security scan results in the repository being scanned, under `docs/security-scans/`. Use a dated subdirectory for each scan and include the report and any findings files that are safe to store in the repository. Link to the saved report in the scan summary.
- Preserve the user's drafts under `docs/rentron-*.md`, `docs/sop/`, `docs/word/`, `docs/cy27-roadmap.md`, and `docs/todo.md`; edit them only to keep facts current, and do not regenerate `docs/word/` documents without being asked. Use explicit file paths when staging; never `git add -A`.
- Use the bot's `/app_reset` command for a denied or stuck application. Do not edit application rows directly to reopen them.
- The `Pending Application` flag grants the role after a completed submission, never on join. Approval grants `Verified` and the selected branch role and removes Pending. Confirm actual Discord roles after a test because role API failures may be logged or ignored.
- Before host changes, inspect the exact Compose project and running image, back up affected state or configuration, change only the intended host, and confirm health and Discord readiness. Keep production changes scoped to what the user has authorized.
- Monitoring and backups live partly outside the image: Uptime Kuma Push monitors #48–#51 and the nightly restic job (`/usr/local/lib/rentron-backup/`, `/etc/rentron-backup.conf`, root cron) on each host. After changing `deploy/backup-rentron.sh` or `deploy/state_snapshot.py`, reinstall them from `main` on both hosts and run the restore test in `docs/deployment.md`. Never print Kuma push URLs, restic passwords or `/root/.restic*.env`.
- CI and the image run Python 3.12; local Python may be newer. Before promoting code, build the image and run the CI extension-load check, not only the unit tests.
- Host access: `ssh maynard-doc-fed` (dev, passwordless `sudo -n`) and `ssh root@maynard-doc-vm` (production, shared with other services: touch only Rentron containers and images). Remove images only with `docker rmi` (no `--force`), never `docker system prune`.
