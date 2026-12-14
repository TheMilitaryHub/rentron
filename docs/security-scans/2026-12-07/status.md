# Status of the December 7, 2026 Codex security scan

The scan files in this folder are the original results; this note tracks what was done.
The scan ran before Phase 0 (v0.2.1), so line numbers in `report.md` refer to older code.

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | Role manager can publish a higher role for self-assignment | high | **Fixed in Phase 2** (`utils/permissions.role_grant_problem` at configuration in `/rolemenu`, `/reactrole`, `/roles add`; `self_assign_problem` at assignment and in `/roles post`). |
| 2 | Member can export private-channel attachment links (`/attach_search`) | high | **Fixed in Phase 2** (`channel_access_problem` on the searched and log channels). |
| 3 | Duplicate role name grants staff-only bot actions | medium | **Fixed.** v0.2.1 moved `/restart_bot`, `/blackbird`, `/say` and ticket close to role IDs; Phase 2 moved Ember/Medic tickets to `EMBER_ROLE_ID`/`MEDIC_ROLE_ID` (name match only while unset, with a warning). Remaining name uses are not authorization: keyword-alert pings and the XP exclusion. |
| 4 | Message manager can post as bot in another channel (`/say`) | medium | **Fixed in Phase 2** (target channel checks; mentions limited to the member's own rights). |

Tests: `tests/test_target_permissions.py`.
