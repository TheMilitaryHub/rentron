# Security Review: rentron

## Scope

Offline current-source review of Discord authorization, control API, deployment configuration, and embedded credentials.

- Scan mode: repository
- Target kind: directory\_snapshot
- Target ID: target\_sha256\_375abccb953e4c57f8cc13f1b7e19d12cb5a1fb1ba0acfcafa7126e5703cf3db
- Snapshot digest: codex-security-snapshot/v1:sha256:00e7328196983a5ce6209382d8856cfe211b3e238f7e1ecd7b72e76462a4a9c0
- Included paths: .
- Excluded paths: none
- Artifacts reviewed: bot.py, commands/general.py, commands/say.py, commands/role\_menu.py, commands/role\_panels.py, commands/application.py, commands/resource\_submit.py, commands/ssh.py, commands/osint.py, commands/moderation.py, commands/tickets.py, commands/scheduler.py, Dockerfile, deploy/compose.yaml, .env\_sample, README.md, .github/workflows/ci.yml, docs/deployment.md

Limitations and exclusions:
- No independent baseline reviewer.
- Deployment ACLs and Discord option acceptance not reproduced.

### Scan Summary

| Field | Value |
| --- | --- |
| Scan outcome | completed |
| Reportable findings | 4 |
| Severity mix | high: 2, medium: 2 |
| Confidence mix | high: 4 |
| Validation mode | static source trace |

Canonical artifacts: `scan-manifest.json` and `findings.json`. This report is a deterministic projection of those files.

## Threat Model

Rentron is a Discord bot for onboarding, tickets, moderation, roles, music, and integrations (README.md:10-39). Discord messages and interactions enter `commands/`; `bot.py` also serves a loopback-bound control API (bot.py:90,994-996). The container runs as a nonroot user (Dockerfile:18-21).

### Assets

- Bot and integration credentials loaded from environment (bot.py:79-100; .env\_sample:1,62,77-89)
- Member applications, ticket content, and attachment links (commands/application.py:213-223; commands/general.py:434-443)
- Guild roles, moderation authority, and local host authority (commands/role\_menu.py:342; commands/ssh.py:59-72)

### Trust Boundaries

- Discord users to command guards and component checks (commands/application.py:1313-1332; commands/osint.py:14-18)
- Bot authority to target channel history and role changes (commands/general.py:412; commands/role\_menu.py:342)
- HTTP clients to bearer-token-protected control routes (bot.py:150-155,963-965)

### Attacker Capabilities

- Ordinary members can invoke available commands and interact with public views.
- Users with Manage Roles or Manage Messages can reach additional bot operations but may have a lower role hierarchy or narrower channel access than the bot.
- No internet exposure of the loopback control API is assumed.

### Security Objectives

- Command authorization must apply to the selected target resource and the actor's own authority.
- Only intended staff IDs or permissions may grant staff bot actions.
- Secrets must remain outside committed source and unauthenticated responses.

### Assumptions

- No SECURITY.md was found.
- Runtime Discord and deployment permissions were not reproduced.

## Findings

| Finding | Severity | Confidence | Detailed write-up |
| --- | --- | --- | --- |
| [Role manager can publish a higher role for self-assignment](#finding-1) | high | high | inline below |
| [Member can export private-channel attachment links](#finding-2) | high | high | inline below |
| [Duplicate role name grants staff-only bot actions](#finding-3) | medium | high | inline below |
| [Message manager can post as bot in another channel](#finding-4) | medium | high | inline below |

### Confidence Scale

| Label | Meaning |
| --- | --- |
| high | Direct evidence supports the finding with no material unresolved blocker. |
| medium | Evidence supports a plausible issue, but material runtime or reachability proof remains. |
| low | Evidence is incomplete and the item is retained only for explicit follow-up. |

<a id="finding-1"></a>

### [1] Role manager can publish a higher role for self-assignment

| Field | Value |
| --- | --- |
| Severity | high |
| Confidence | high |
| Confidence rationale | Validated by tracing the command guard and the bot operation in current source; affected deployment configuration was not reproduced. |
| Category | authorization |
| CWE | CWE-863 |
| Affected lines | commands/role\_menu.py:60, commands/role\_menu.py:342, commands/role\_panels.py:781, commands/role\_panels.py:504 |

#### Summary

A Manage Roles member can configure a self-service menu or panel with a role above their own highest role but below the bot; a later click grants that role using the bot's authority.

#### Root Cause

A Manage Roles member can configure a self-service menu or panel with a role above their own highest role but below the bot; a later click grants that role using the bot's authority.

**choice** — `commands/role_menu.py:60`

The menu builder accepts selected roles without checking the configuring user's hierarchy.

```python
self.builder.selected_role_ids = [role.id for role in self.values]
```

**assign** — `commands/role_menu.py:342`

A menu user receives the configured role through bot authority.

```python
await member.add_roles(*to_add, reason="Role menu selection")
```

**panelcheck** — `commands/role_panels.py:781`

The panel compares only the bot's highest role, not the configuring user's.

```python
if role >= me.top_role:
```

**panelassign** — `commands/role_panels.py:504`

The panel likewise grants the selected role.

```python
await member.add_roles(role, reason="Role panel")
```

#### Validation

A Manage Roles member can configure a self-service menu or panel with a role above their own highest role but below the bot; a later click grants that role using the bot's authority.

Validation method: static source trace

Limitations:
- No runtime Discord or deployment reproduction.

#### Dataflow

A Manage Roles member can configure a self-service menu or panel with a role above their own highest role but below the bot; a later click grants that role using the bot's authority.

#### Reachability

A Manage Roles member can configure a self-service menu or panel with a role above their own highest role but below the bot; a later click grants that role using the bot's authority.

#### Severity

**High** — The scan assigned high severity; no separate canonical severity rationale was recorded.

Additional runtime or deployment evidence could raise or lower this severity.

#### Remediation

Reject roles at or above the configuring member's top role when creating menus or panels, and limit self-assignable roles to an explicit allowlist.

<a id="finding-2"></a>

### [2] Member can export private-channel attachment links

| Field | Value |
| --- | --- |
| Severity | high |
| Confidence | high |
| Confidence rationale | Validated by tracing the command guard and the bot operation in current source; affected deployment configuration was not reproduced. |
| Category | authorization |
| CWE | CWE-862, CWE-200 |
| Affected lines | commands/general.py:377, commands/general.py:412, commands/general.py:442 |

#### Summary

The `/attach_search` permission decorator applies to the invoking channel, but the bot reads a separately selected channel and exports attachment URLs without checking the member's permissions there.

#### Root Cause

The `/attach_search` permission decorator applies to the invoking channel, but the bot reads a separately selected channel and exports attachment URLs without checking the member's permissions there.

**guard** — `commands/general.py:377`

This checks interaction permissions, not the selected target channel.

```python
@app_commands.checks.has_permissions(view_channel=True, read_message_history=True)
```

**read** — `commands/general.py:412`

The bot reads target history using its own authority.

```python
async for msg in channel.history(limit=int(limit), oldest_first=False, after=cutoff_after):
```

**url** — `commands/general.py:442`

The CSV includes attachment URLs from target history.

```python
"url": a.url,
```

#### Validation

The `/attach_search` permission decorator applies to the invoking channel, but the bot reads a separately selected channel and exports attachment URLs without checking the member's permissions there.

Validation method: static source trace

Limitations:
- No runtime Discord or deployment reproduction.

#### Dataflow

The `/attach_search` permission decorator applies to the invoking channel, but the bot reads a separately selected channel and exports attachment URLs without checking the member's permissions there.

#### Reachability

The `/attach_search` permission decorator applies to the invoking channel, but the bot reads a separately selected channel and exports attachment URLs without checking the member's permissions there.

#### Severity

**High** — The scan assigned high severity; no separate canonical severity rationale was recorded.

Additional runtime or deployment evidence could raise or lower this severity.

#### Remediation

Check `channel.permissions_for(interaction.user)` for View Channel and Read Message History before calling `history()`; also authorize any selected output channel.

<a id="finding-3"></a>

### [3] Duplicate role name grants staff-only bot actions

| Field | Value |
| --- | --- |
| Severity | medium |
| Confidence | high |
| Confidence rationale | Validated by tracing the command guard and the bot operation in current source; affected deployment configuration was not reproduced. |
| Category | authorization |
| CWE | CWE-863 |
| Affected lines | commands/moderation.py:350, commands/osint.py:14, commands/say.py:13, commands/tickets.py:292 |

#### Summary

Several commands treat mutable role names such as `Staff` as authorization; a user able to create and assign a duplicate-named role can invoke staff-only bot actions.

#### Root Cause

Several commands treat mutable role names such as `Staff` as authorization; a user able to create and assign a duplicate-named role can invoke staff-only bot actions.

**restart** — `commands/moderation.py:350`

The restart guard compares nonunique names.

```python
if not any(role.name in ("Admin", "S6 Professional", "Staff") for role in interaction.user.roles):
```

**osint** — `commands/osint.py:14`

The OSINT guard uses the same mutable names.

```python
if not any(role.name in ("Staff", "S6 Professional") for role in interaction.user.roles):
```

**botpost** — `commands/say.py:13`

A duplicate Staff role grants bot messaging.

```python
return getattr(u.guild_permissions, "manage_messages", False) or any(r.name == "Staff" for r in getattr(u, "roles", []))
```

#### Validation

Several commands treat mutable role names such as `Staff` as authorization; a user able to create and assign a duplicate-named role can invoke staff-only bot actions.

Validation method: static source trace

Limitations:
- No runtime Discord or deployment reproduction.

#### Dataflow

Several commands treat mutable role names such as `Staff` as authorization; a user able to create and assign a duplicate-named role can invoke staff-only bot actions.

#### Reachability

Several commands treat mutable role names such as `Staff` as authorization; a user able to create and assign a duplicate-named role can invoke staff-only bot actions.

#### Severity

**Medium** — The scan assigned medium severity; no separate canonical severity rationale was recorded.

Additional runtime or deployment evidence could raise or lower this severity.

#### Remediation

Use configured role IDs or explicit permission checks through a shared staff authorization helper.

<a id="finding-4"></a>

### [4] Message manager can post as bot in another channel

| Field | Value |
| --- | --- |
| Severity | medium |
| Confidence | high |
| Confidence rationale | Validated by tracing the command guard and the bot operation in current source; affected deployment configuration was not reproduced. |
| Category | authorization |
| CWE | CWE-862 |
| Affected lines | commands/say.py:13, commands/say.py:31, commands/say.py:68 |

#### Summary

`/say` authorizes guild Manage Messages or a `Staff` role name and sends caller content as the bot to a chosen channel without checking whether the caller can view or send there.

#### Root Cause

`/say` authorizes guild Manage Messages or a `Staff` role name and sends caller content as the bot to a chosen channel without checking whether the caller can view or send there.

**sayguard** — `commands/say.py:13`

The guard is unrelated to access in the destination channel.

```python
return getattr(u.guild_permissions, "manage_messages", False) or any(r.name == "Staff" for r in getattr(u, "roles", []))
```

**saytarget** — `commands/say.py:31`

The caller selects the destination.

```python
channel: discord.TextChannel,
```

**saysink** — `commands/say.py:68`

The bot posts with its own channel authority.

```python
sent = await channel.send(content=text or "", files=files or None, reference=ref, allowed_mentions=am)
```

#### Validation

`/say` authorizes guild Manage Messages or a `Staff` role name and sends caller content as the bot to a chosen channel without checking whether the caller can view or send there.

Validation method: static source trace

Limitations:
- No runtime Discord or deployment reproduction.

#### Dataflow

`/say` authorizes guild Manage Messages or a `Staff` role name and sends caller content as the bot to a chosen channel without checking whether the caller can view or send there.

#### Reachability

`/say` authorizes guild Manage Messages or a `Staff` role name and sends caller content as the bot to a chosen channel without checking whether the caller can view or send there.

#### Severity

**Medium** — The scan assigned medium severity; no separate canonical severity rationale was recorded.

Additional runtime or deployment evidence could raise or lower this severity.

#### Remediation

Check the caller's View Channel and Send Messages permissions for the target immediately before sending.
