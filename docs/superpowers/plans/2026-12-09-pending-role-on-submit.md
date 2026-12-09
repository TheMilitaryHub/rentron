# Pending Application Role on Submission Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Grant Pending Application after completed dev submissions while production remains disabled.

**Architecture:** Add a default-off environment flag and a dependency-light asynchronous role helper. Publish review cards without buttons, then record the submission, attempt the role grant, and activate buttons. Report assignment problems separately from submission success.

**Tech Stack:** Python 3.12, discord.py, unittest, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-09-pending-role-on-submit-design.md`

## Global Constraints

- Work on `local`, merge to the organization repo's `dev` branch, and do not merge to `main`.
- Leave user-owned untracked documentation untouched.
- Keep bot tokens and private `.env` values out of Git.

## Review Focus

- Disabled flag must not assign any role.
- Submission must be recorded before assignment.
- Repeat submission must not duplicate a role grant.
- Missing member/role or Discord failure must not turn a saved submission into a false failure.
- Both DM and control API submission paths must behave consistently.
- Review buttons must remain inactive until the role attempt finishes.

### Task 1: Role assignment helper and tests

**Files:** Create `utils/pending_role.py`, `tests/test_pending_role.py`.

- [ ] Write tests for disabled flag, grant, existing role, missing role/member, and grant failure.
- [ ] Run the tests and confirm they fail for the missing helper.
- [ ] Implement the helper and rerun tests.

### Task 2: Wire both submission paths and configuration

**Files:** Create `utils/submission_review.py`, `tests/test_submission_review.py`; modify `commands/application.py`, `bot.py`, `.env_sample`, `deploy/dev.env.sample`, `docs/dev-entry-gate.md`.

- [ ] Record the application before attempting role assignment in both paths.
- [ ] Keep submission successful when role assignment fails, with a staff-visible warning.
- [ ] Publish review cards without buttons until recording and the role attempt finish.
- [ ] Document the default-off flag and dev test expectations.
- [ ] Run unit and syntax checks; inspect the diff for unintended production behavior.

### Task 3: Deploy to dev and verify

- [ ] Set the flag in `/srv/rentron-dev/.env` only.
- [ ] Commit and push `local`; open and merge a PR to `TheMilitaryHub/rentron` `dev` after checks pass.
- [ ] Confirm the automatic dev deployment is healthy and production remains on its current image.
