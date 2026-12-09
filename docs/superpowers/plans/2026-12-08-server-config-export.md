# Server Configuration Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an administrator-only `/server_export` command that returns a current, broad Discord guild configuration inventory as an ephemeral JSON attachment.

**Architecture:** A focused export module fetches the approved read-only Discord API sections and serializes a per-section result. A thin cog checks guild administrator access and attaches the JSON to an ephemeral interaction response. The main bot loads the cog during startup.

**Tech Stack:** Python 3.12, discord.py, aiohttp, pytest.

**Spec:** `docs/superpowers/specs/2026-12-08-server-config-export-design.md`

## Global Constraints

- Do not include messages, member lists, application records, invites, webhook URLs, or tokens.
- Use only read-only API requests.
- Return the attachment ephemerally to the administrator; do not persist it in a channel or tracked file.
- Do not alter existing `/snapshot` or `/restore` behavior.

## Review Focus

- Missing Administrator permission rejects the request before any API call.
- A Discord 403/404 for one section leaves other sections in the JSON.
- Network errors are recorded without leaking the authorization header or token.
- Missing or malformed guild ID cannot fetch another guild.
- Attachment size and interaction defer behavior work for the real server.

---

### Task 1: Export data and partial failures

**Files:**
- Create: `commands/server_export.py`
- Test: `tests/test_server_export.py`

**Interfaces:**
- Produces `fetch_server_config(session, guild_id, token)` returning a JSON-serializable inventory.

- [ ] Write tests for section success, partial HTTP failure, and safe error serialization.
- [ ] Run the tests and confirm they fail for the missing module/behavior.
- [ ] Implement selected GET requests, per-section status, and JSON structure.
- [ ] Run the targeted tests and confirm they pass.

### Task 2: Administrator command and bot registration

**Files:**
- Modify: `commands/server_export.py`
- Modify: `bot.py`
- Test: `tests/test_server_export.py`

**Interfaces:**
- Produces `/server_export`, available only to administrators inside a guild.

- [ ] Write tests for permission rejection, ephemeral attachment, and command registration.
- [ ] Run the tests and confirm they fail for the missing behavior.
- [ ] Implement the command and load its extension.
- [ ] Run targeted tests and the relevant existing suite.

### Task 3: Delivery

**Files:**
- Modify: `docs/superpowers/plans/2026-12-08-server-config-export.md` to record results.

- [ ] Inspect the diff and verify no secrets or data exports are tracked.
- [ ] Commit the implementation on `local` without adding the user's untracked documents.
- [ ] Push `local`, then follow the repository's `local` → `dev` → `main` release flow if authorized by the standing workflow.
- [ ] After deployment, run `/server_export` and save the returned JSON in a Git-ignored local directory if UI access permits.
