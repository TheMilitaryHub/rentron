# Server configuration export design

## Intent

Give TMH administrators a fresh JSON inventory of Discord server settings from the running Rentron bot, so they can understand and preserve the current configuration during the handoff.

## Approaches

- **Existing `/snapshot` command:** Already saves roles, channels, and overwrites, but omits onboarding, welcome screen, automoderation, and other guild settings.
- **One-time container script:** Can fetch a broad inventory immediately, but is harder for administrators to repeat without shell access.
- **Permanent `/server_export` command (chosen):** Lets a server administrator repeat the inventory in Discord and receive a private JSON attachment. It requires a small bot change and deployment.

## Behavior

- Allow only members with Discord Administrator permission to run `/server_export` in a guild.
- Read current guild settings, roles, channels and permission overwrites, onboarding, welcome screen, and automoderation rules using the bot's existing Discord access.
- Include an export timestamp, guild ID, and a per-section result. An unavailable section records its HTTP status or a short error category without failing the whole export.
- Return one UTF-8 JSON file as an ephemeral Discord attachment to the invoking administrator. Do not write a copy to a public channel or GitHub.
- Exclude messages, member lists, application records, invites, webhook URLs, and tokens. The command makes read-only API calls.
- Redact invite and webhook URLs if they appear inside otherwise exportable text such as channel topics or onboarding prompts.
- If the inventory exceeds Discord's attachment size limit, tell the administrator privately instead of attempting an upload.

## Constraints and risks

- Private channel names, role configuration, permission overwrites, and automoderation keywords can be sensitive. The attachment is ephemeral, but the recipient can download and redistribute it.
- Discord API permission limits may prevent some sections from being read; the export must make this visible.
- The JSON is an inventory, not a complete restorable Discord backup. The existing `/snapshot` and `/restore` behavior remains separate.

## Builder choices

- Use the existing `discord.py` and HTTP dependencies; add no package.
- Keep the export logic in a focused module and register the slash command with the bot's existing extension loader.
- Test permission gating, successful sections, and partial failure behavior before deployment.
