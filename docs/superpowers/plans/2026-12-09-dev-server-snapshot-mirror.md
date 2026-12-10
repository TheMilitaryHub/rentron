# Dev Server Snapshot Mirror Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Recreate the production snapshot's safe structural roles, channels, permissions, and supported server settings in `tmh_dev`.

**Architecture:** A standalone Python CLI reads the private export and queries the target through Discord REST. It plans source-to-target mappings and writes only with `--apply`, saving a private backup and mapping/report on the dev host. Independent phases reconcile roles, channels, then supported guild and moderation settings.

**Tech Stack:** Python standard library, Discord REST v10, existing `deploy/bootstrap_dev_server.py` REST pattern, unittest/pytest.

**Spec:** `docs/superpowers/specs/2026-12-09-dev-server-snapshot-mirror-design.md`

## Global Constraints

- Source guild `663035397416419351`; target guild `1580067605975269486`; dev bot ID `1580067978396049500`.
- Source snapshot and target backup/map stay private and out of Git, logs, and chat.
- Dry-run by default; apply requires `--apply` and identity validation.
- Preserve the existing dev application-review and ticket-log channel IDs.
- Exclude members, messages, personal chats, existing tickets, member overwrites, unrelated managed roles, role icons, and guild boost assets.
- Refuse any channel or overwrite whose remapping could broaden private access; report unsupported settings.

## Review Focus

- Duplicate source names within a type/parent: stop rather than map arbitrarily. Test in Task 1.
- Managed role overwrite with no dev counterpart: report and avoid opening a private channel. Test in Task 2.
- Bot role hierarchy below imported roles: stop before copying privileged role permissions. Test in Task 2.
- Existing dev channel with same name but different type/parent: stop rather than overwrite. Test in Task 3.
- AutoMod alert action referencing an omitted channel: skip that rule with a report. Test in Task 4.

---

### Task 1: Snapshot policy and mapping planner

**Files:** Create `deploy/mirror_dev_server.py`; test `tests/test_mirror_dev_server.py`.

**Interfaces:** `load_source(path) -> dict`; `classify_channels(source) -> (included, skipped)`; `plan(source, target) -> dict`.

- [ ] Write tests for source/target ID validation, personal ticket exclusion, duplicate ambiguity, and safe handling of ordinary channels with member overwrites.
- [ ] Run `python -m pytest tests/test_mirror_dev_server.py -q`; expect failures.
- [ ] Implement parser, classification, mapping preflight, and summary output with no private values.
- [ ] Run the focused tests; expect passes.

### Task 2: Roles and role permissions

**Files:** Modify `deploy/mirror_dev_server.py`; test `tests/test_mirror_dev_server.py`.

**Interfaces:** `sync_roles(api, source, target, mapping, apply) -> dict`.

- [ ] Write tests for `@everyone`, unmanaged roles, managed bot role mapping, unrelated managed roles, role properties, and hierarchy guard.
- [ ] Run focused tests; expect failures.
- [ ] Implement idempotent role reconciliation and source-relative order below the dev bot role.
- [ ] Run focused tests; expect passes.

### Task 3: Categories, channels, and overwrites

**Files:** Modify `deploy/mirror_dev_server.py`; test `tests/test_mirror_dev_server.py`.

**Interfaces:** `sync_channels(api, source, target, mapping, apply) -> dict`.

- [ ] Write tests for category-first mapping, existing dev channel reuse, role overwrite remapping, personal channel exclusion, channel type conflict, and private-channel fail-closed behavior.
- [ ] Run focused tests; expect failures.
- [ ] Implement channel creation/update and position reconciliation for supported fields; retain dev application-review and ticket-log IDs.
- [ ] Run focused tests; expect passes.

### Task 4: Guild settings, welcome screen, AutoMod

**Files:** Modify `deploy/mirror_dev_server.py`; test `tests/test_mirror_dev_server.py`.

**Interfaces:** `sync_settings(api, source, target, mapping, apply) -> dict`.

- [ ] Write tests for remapped guild channel references, disabled onboarding, welcome screen, AutoMod exemptions and alert channel actions, and unsupported-feature reports.
- [ ] Run focused tests; expect failures.
- [ ] Implement supported setting reconciliation and explicit skips for unavailable Discord features.
- [ ] Run focused tests; expect passes.

### Task 5: Private execution and verification

**Files:** Modify `deploy/mirror_dev_server.py`; test `tests/test_mirror_dev_server.py`; create `docs/dev-server-mirror.md`.

**Interfaces:** `main(argv) -> int`.

- [ ] Write tests for dry-run no writes, backup-before-apply, map/report persistence, and repeat-run idempotence.
- [ ] Run focused tests; expect failures.
- [ ] Implement CLI and operator instructions.
- [ ] Run focused and existing bootstrap/export tests; expect passes.
- [ ] Stage script privately on maynard-doc-fed, run dry-run, inspect summary, apply to `tmh_dev`, then run the dry-run again and verify bot workflow and target state.

## Execution record

Implemented on `local` and applied to `tmh_dev` on 2026-12-09. The final read-only check and the apply postcheck found zero role, channel, guild, or AutoMod drift. The dev container reported `running`, `healthy`, and zero restarts. The two configured application channel IDs were preserved. A staff-run application flow remains a manual Discord check. The source welcome-screen channel references are private and Discord rejects them, so the welcome screen remains a documented exception.
