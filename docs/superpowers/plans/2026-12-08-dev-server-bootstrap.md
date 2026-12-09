# Dev Server Bootstrap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a repeatable, safe, small Discord dev server layout from the TMH export and an isolated dev Compose deployment.

**Architecture:** A stdlib CLI reads a Git-ignored export, builds a fixed whitelist manifest, and queries the target guild. Dry-run is the default. Explicit apply creates missing roles/categories/channels, maps IDs, and writes an ID-only environment fragment. A separate Compose project uses a dev token and state directory.

**Tech Stack:** Python 3.12 stdlib, Discord HTTP API v10, Docker Compose, unittest.

**Spec:** `docs/superpowers/specs/2026-12-08-dev-server-bootstrap-design.md`

## Global Constraints

- Never use the production bot identity or production guild as a write target.
- Never copy production administrator permissions, individual tickets, member overwrites, messages, or secrets.
- Never write to Discord during dry-run.
- Do not print or persist the dev bot token.
- Keep dev `.env`, state, and Compose project separate from production.

## Review Focus

- Wrong guild or bot identity blocks all writes.
- Duplicate role/channel names stop with an error rather than guessing an ID.
- A partially created target can be rerun without creating duplicates.
- `@everyone` and member-specific overwrite IDs are not copied from the source export.
- The ID fragment references only actual created/found dev resources.

---

### Task 1: Dry-run manifest and safety checks

**Files:** Create `deploy/bootstrap_dev_server.py`; create `tests/test_bootstrap_dev_server.py`.

- [ ] Write failing tests for whitelist selection, production guild refusal, production bot refusal, and no writes in dry-run.
- [ ] Implement CLI manifest and read-only target discovery.
- [ ] Run targeted tests.

### Task 2: Idempotent apply and ID mapping

**Files:** Modify `deploy/bootstrap_dev_server.py`; modify `tests/test_bootstrap_dev_server.py`.

- [ ] Write failing tests for role/channel creation, existing-resource reuse, ambiguous-name stop, and ID output.
- [ ] Implement explicit apply with permission overwrites referencing new IDs only.
- [ ] Run targeted and full tests.

### Task 3: Isolated dev container configuration and guide

**Files:** Create `deploy/compose.dev.yaml`; create `deploy/dev.env.sample`; create `docs/dev-server-setup.md`.

- [ ] Add a distinct Compose project, state mount, and env file.
- [ ] Document creating the dev application/server, inviting the bot, dry run, apply, ID fragment, and validation.
- [ ] Validate Compose config, review diff, and commit only intended files on `local`.
