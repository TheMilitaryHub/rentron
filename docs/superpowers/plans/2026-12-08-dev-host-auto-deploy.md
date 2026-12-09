# Dev Host Auto Deploy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatically release tested `dev` commits to Rennybot_Dev on maynard-doc-fed without changing production.

**Architecture:** CI publishes immutable `dev-sha-<commit>` images. A default-branch workflow triggered by successful `dev` CI runs uses a dedicated restricted runner to execute a host-guarded release script. The script validates the token/guild, backs up state, updates only the dev Compose service, and rolls back the image if health fails.

**Tech Stack:** GitHub Actions, GHCR, Docker Compose, Bash, Python standard library, Discord API.

**Spec:** `docs/superpowers/specs/2026-12-08-dev-host-auto-deploy-design.md`

## Global Constraints

- Production stays on maynard-doc-vm and deploys only from `main`.
- Dev runs only on maynard-doc-fed, in Compose project `rentron-dev` with private `/srv/rentron-dev` state and token.
- The `rentron-dev` runner group is restricted to `TheMilitaryHub/rentron/.github/workflows/deploy-dev.yml@refs/heads/main`.
- Commit and push code only on `local`; promote through PRs to `dev` and `main`.

## Review Focus

- A successful PR run must not publish an image or reach the VM.
- A stale `dev` commit must not replace the currently running bot.
- A production token or guild ID must stop deployment before the old dev container is touched.
- A failed health check must restore the prior image and leave a private state backup.
- A host or runner group mismatch must prevent deployment.

---

### Task 1: Verify dev identity without opening the gateway

**Files:** `deploy/dev_entrypoint.py`, `tests/test_dev_entrypoint.py`

- [ ] Add a failing test for a `--check-only` path that validates the dev token, bot ID, and sole guild membership but does not execute the normal entrypoint.
- [ ] Implement the path with clear exit status and no token output.
- [ ] Run targeted and full unit tests.

### Task 2: Publish immutable dev images

**Files:** `.github/workflows/ci.yml`

- [ ] Add a publish job only for push events on `refs/heads/dev`, after `verify`, using tag `dev-sha-${GITHUB_SHA}`.
- [ ] Keep production publish job and tags unchanged.
- [ ] Validate workflow syntax and inspect branch/event conditions.

### Task 3: Restricted dev release workflow and script

**Files:** `.github/workflows/deploy-dev.yml`, `deploy/release-dev.sh`, `tests/test_release_dev.py`

- [ ] Add failing tests for host, SHA, branch, and tokenless preflight behavior using fake commands where practical.
- [ ] Implement a `workflow_run` trigger restricted to successful `dev` push runs from this repository, plus controlled manual dispatch.
- [ ] Implement the release script: host/current dev SHA checks, immutable image pull, preflight and identity check, state backup, Compose update, health wait, and image rollback.
- [ ] Run Bash syntax checks, unit tests, and a tokenless preflight against the live dev host after the image is published.

### Task 4: Documentation, runner setup, and end-to-end verification

**Files:** `docs/dev-server-setup.md`, `docs/deployment.md`, `deploy/dev.env.sample`

- [ ] Document maynard-doc-fed paths, role hierarchy, runner group and registration, image tags, and rollback.
- [ ] Prepare a dedicated runner account and directory; register only after verifying the group restriction and obtaining a short-lived registration token through the GitHub UI.
- [ ] Promote `local` → `dev` → `main` with required checks. Confirm production remains healthy.
- [ ] Trigger and inspect one `dev` deploy; confirm image SHA, health, bot identity, and no production changes.
