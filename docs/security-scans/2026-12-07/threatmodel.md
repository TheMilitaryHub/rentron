# Threat Model

Rentron is a Discord bot for onboarding, tickets, moderation, roles, music, and integrations (README.md:10-39). Discord messages and interactions enter `commands/`; `bot.py` also serves a loopback-bound control API (bot.py:90,994-996). The container runs as a nonroot user (Dockerfile:18-21).

## Assets

- Bot and integration credentials loaded from environment (bot.py:79-100; .env_sample:1,62,77-89)
- Member applications, ticket content, and attachment links (commands/application.py:213-223; commands/general.py:434-443)
- Guild roles, moderation authority, and local host authority (commands/role_menu.py:342; commands/ssh.py:59-72)

## Trust Boundaries

- Discord users to command guards and component checks (commands/application.py:1313-1332; commands/osint.py:14-18)
- Bot authority to target channel history and role changes (commands/general.py:412; commands/role_menu.py:342)
- HTTP clients to bearer-token-protected control routes (bot.py:150-155,963-965)

## Attacker Capabilities

- Ordinary members can invoke available commands and interact with public views.
- Users with Manage Roles or Manage Messages can reach additional bot operations but may have a lower role hierarchy or narrower channel access than the bot.
- No internet exposure of the loopback control API is assumed.

## Security Objectives

- Command authorization must apply to the selected target resource and the actor's own authority.
- Only intended staff IDs or permissions may grant staff bot actions.
- Secrets must remain outside committed source and unauthenticated responses.

## Assumptions

- No SECURITY.md was found.
- Runtime Discord and deployment permissions were not reproduced.

---

## Saved Model Context

- Source: scan
- Scan: 64eb8f05-2b8c-42c2-9506-358a510b6523
- Target: rentron
- Snapshot: codex-security-snapshot/v1:sha256:00e7328196983a5ce6209382d8856cfe211b3e238f7e1ecd7b72e76462a4a9c0
- Result status: completed
- Model origin: not recorded
- Model scope: not recorded
- Scan scope: .
- Scan scope description: Offline current-source review of Discord authorization, control API, deployment configuration, and embedded credentials.
