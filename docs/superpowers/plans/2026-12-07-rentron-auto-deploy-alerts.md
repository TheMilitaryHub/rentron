# Rentron Auto Deploy and Alerts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy each successfully published `main` image to maynard-doc-vm and post separate Discord alerts for a healthy deployment and successful bot startup.

**Architecture:** A `workflow_run` trigger starts the production deploy workflow after `Rentron CI` completes successfully. The bot and deploy workflow share one webhook notifier and one VM-held URL. A dedicated, restricted runner performs the host deployment.

**Tech Stack:** GitHub Actions, Docker Compose, Python 3.12, Discord incoming webhook.

**Spec:** `docs/superpowers/specs/2026-12-07-rentron-auto-deploy-alerts-design.md`

## Global Constraints

- Only reviewed `main` commits deploy to production; `local` and `dev` remain non-production.
- The GHCR image tag is the full commit SHA, never `latest`.
- The webhook URL stays in `/srv/rentron/.env`; do not print it in logs.
- Preserve `/srv/rentron/state` and the TVP Compose project.
- A public repository's Docker-capable runner requires workflow and branch access controls before registration.

## Review Focus

- A completed PR CI run must not deploy.
- A successful older `main` run must not roll production backward.
- A missing or invalid webhook URL must fail preflight before stopping the bot.
- A failed webhook POST must not make a working bot crash.
- A failed deploy must leave a local state backup and attempt to restore the previous image.

---

### Task 1: Webhook notifier and startup alert

**Files:** Create `utils/status_webhook.py`; modify `bot.py`, `deploy/compose.yaml`, `.env_sample`; test `tests/test_status_webhook.py`.

- [ ] Write failing tests for URL validation, payload content, and no mentions.
- [ ] Implement a bounded-time webhook POST with sanitized errors and a CLI mode for deployment.
- [ ] Call it once after the control API starts; keep bot startup healthy if notification fails.
- [ ] Run the focused tests and Python compilation.

### Task 2: Automatic production workflow

**Files:** Modify `.github/workflows/deploy.yml`; create `deploy/release.sh` if needed; update `docs/deployment.md`.

- [ ] Add a successful `main` `workflow_run` trigger while retaining manual dispatch.
- [ ] Validate event origin, current main SHA, published image, webhook configuration, and Compose config.
- [ ] Back up state, deploy only Rentron, wait for health, and send the deploy alert.
- [ ] Verify workflow syntax, script tests, and the tokenless image build.

### Task 3: Host and GitHub setup

**Files:** VM `/opt/actions-runner-rentron` and `/srv/rentron/.env`; GitHub ruleset and runner group.

- [ ] Prepare runner directory without touching TVP.
- [ ] Have an admin create the webhook and save its URL in the protected VM env file.
- [ ] Require PR checks on `dev` and `main`, and restrict the runner to the production workflow.
- [ ] Register and start the dedicated runner without placing its registration token in chat or the repo.
- [ ] Merge through `local → dev → main`, observe an automatic deployment, and verify both alerts.
