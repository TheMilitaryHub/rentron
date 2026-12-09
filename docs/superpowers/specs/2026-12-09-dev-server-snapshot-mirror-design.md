# Mirror the production server structure into tmh_dev

## Intent

Use the private production export from 2026-12-09 to make `tmh_dev` a useful rehearsal server for Rentron. The dev bot and host remain separate from production. A repeatable migration should give dev fresh Discord IDs while retaining production's role hierarchy, channel layout, and role-based access rules.

## Scope and safety

- Source: the locally ignored production snapshot, staged privately at `/srv/rentron-dev/input/source-export.json`. The snapshot never enters Git, Actions logs, or chat.
- Target: only guild `1580067605975269486`, authenticated as dev application `1580067978396049500`. Refuse to run if either identity differs. Dry-run is the default; apply requires an explicit flag.
- Recreate non-managed roles, including `@everyone` permissions, role colors, flags where writable, and relative order. Map the production `Rennybot` role to the managed `Rennybot_Dev` role. Preserve the dev bot role above assignable roles. Managed roles for unrelated integrations are omitted.
- Recreate production categories and non-personal channels, preserving type, name, parent, position, supported settings (topic, slowmode, NSFW, voice/forum settings), and role-based permission overwrites with new role IDs. The existing dev application review and ticket-log channels are matched by name and reused so their bot configuration IDs remain valid. Existing dev-only resources may remain.
- Omit production members, messages, files, role memberships, invites, integrations, webhooks, and every member-specific overwrite. Omit existing ticket channels and identifiable one-person channels, even when their names appear in the export. Their categories remain. General channels such as `rules` and `news` can be copied after dropping their member-specific overwrites, provided the resulting role-based visibility is no wider than the source's baseline for ordinary members. The dry-run will list skipped channels and unresolved overwrites before applying.
- Copy writable guild defaults and channel references where possible. Onboarding is disabled in the source and remains disabled. Welcome screen and four AutoMod rules are copied only if the dev guild has their required Discord features; unsupported settings are reported for manual setup rather than silently treated as complete.

## Migration sequence

1. Validate snapshot schema, source guild ID, target guild and bot IDs, role/channel limits, channel types, every reference, and dev bot hierarchy. Fetch current dev roles/channels/settings. Make a private target backup before writes.
2. Generate a readable dry-run summary and a source-to-dev ID map. Detect same-name/type collisions; stop on ambiguity instead of creating duplicates. Report all skipped personal resources and unsupported fields.
3. On explicit apply, reconcile roles first, then categories, then child channels. Remap `@everyone`, managed dev bot role, role overwrites, parent IDs, guild channel references, welcome-screen references, and AutoMod exemptions and alert-channel action targets. Set positions after creation.
4. Re-fetch the target and compare the intended result with actual Discord state. Persist the private ID map and a migration report on the dev host. A second run should create no duplicates and should report drift before changing existing dev resources.
5. Verify Rentron's application review, ticket creation, and role-assignment flow in dev. Any setting Discord will not accept is recorded with the exact manual step needed.

## Constraints and tradeoffs

The snapshot contains 109 roles, 146 channels, 27 member-specific overwrites across 18 channels, and four AutoMod rules. It includes transient personal channels and no message history. Role icons are hashes in the export, not image data; they cannot be recreated from the snapshot alone. Guild boost assets and feature entitlements cannot be cloned. Discord may reject announcement, forum, stage, community, welcome-screen, or AutoMod settings on a dev guild without the corresponding server features. The migration must not weaken private channel visibility if an overwrite cannot be remapped: skip that channel and report it. Discord IDs cannot be carried across guilds. This is a structural test copy, not a backup restore of user data.

## Approaches considered

- **Full structural copy (chosen):** closer rehearsal of production permissions and layout, with many additional dev channels and careful ID mapping.
- **Application workflow only:** smaller and faster, but would not meet the requested production-like roles and permissions.

## Builder decisions

Use a standalone Python CLI under `deploy/` with the existing standard-library Discord REST client pattern. Keep the migration off the production deployment path. The dry-run report is safe to share only after removing names and any private configuration values.

## Dev entry correction found during testing

The bot's join handler sends a captcha DM but does not grant or remove channel access. Discord's original dev `#general` and `General` voice channels had no `@everyone` deny, and several mirrored channels were also visible to a zero-role member. The dev gate now keeps only `#start-here` visible before approval, with an Apply button. The mirror overlays a View Channel deny on every source-public channel so future replays preserve that gate, and restores Verified visibility unless the source explicitly denies it. This is a dev-specific exception to the source permissions.
