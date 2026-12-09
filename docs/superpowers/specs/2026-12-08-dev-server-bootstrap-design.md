# Development server bootstrap design

## Intent

Create a small, isolated TMH development Discord server from the production configuration inventory so Rentron's join, application, review, ticket, and role paths can be tested without touching production.

## Approaches

- **Run the existing `/restore`:** Recreates many production roles with their permission bits, misses several channel types, and does not map old role/member IDs. Rejected as unsafe and incomplete for a new server.
- **Discord server template:** Quickly clones much of the 109-role, 146-channel production structure, including private areas and possibly test-irrelevant settings. Rejected for the small test layout.
- **Focused bootstrap script (chosen):** Uses the exported JSON as a source of approved role and channel names, creates only application-testing fixtures, and records all new IDs for the dev bot configuration.

## Behavior

- Require a new Discord server and a separate Developer Portal application/bot. Read the dev bot token from `DISCORD_BOT_TOKEN` in a private environment, never from a command-line argument or the export.
- Pin the dev bot user ID in its environment. Before opening the gateway, verify the token belongs to that bot and the bot belongs only to the configured dev server.
- Refuse the source guild ID (`663035397416419351`) and the production bot identity (`1435414302730489896`) before any writes.
- Default to a dry-run plan. Apply only with an explicit `--apply` and target guild ID. Make reruns idempotent by discovering matching roles and channels in the target, and stop on ambiguous name matches.
- Create only Staff, Pending Application, Verified, Army, Navy, Air Force, Marines, Coast Guard, Space Force, and Family roles. Do not copy production role permissions; grant only the minimal permissions needed for the test layout.
- Reused fixture roles must be unmanaged, have zero guild permissions, and sit below the dev bot. Reused channels must have the expected parent and exact private-channel overwrites.
- Create a public start/check-in channel, a Verified-only test channel, a private application review channel, a private ticket log channel, and a private ticket category. The bot will create individual tickets later during tests. No production ticket channels or member-specific overwrites are copied.
- Record a source-to-dev ID map and a ready-to-fill `.env` ID fragment in a local output directory outside Git. Do not include the token.
- Use a separate Compose project, environment file, and persistent storage for the dev bot. The bootstrap script prepares Discord resources; launching the dev bot follows after IDs and dev token are configured.

## Constraints and risks

- A Discord server owner must create the dev server and dev application and authorize the dev bot. Bot APIs cannot safely recreate the entire server experience from this export.
- The bootstrap requires the dev bot to have Administrator in the isolated dev server, and its role must sit above roles it assigns. Private test channels explicitly allow that dev bot user.
- The exported JSON is private and must stay outside GitHub. It contains channel configuration and AutoMod rules, although the script only selects a small whitelist.
- Production-specific hard-coded IDs and optional integrations must be disabled or isolated in the dev environment before the bot starts.

## Builder choices

- Implement the bootstrap as a stdlib Python CLI with Discord API GET/POST calls and tests using a fake HTTP layer.
- Generate the dry-run plan and output artifacts before requesting any real Discord writes. The user can review the exact targets before `--apply`.
