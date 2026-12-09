# Set up a separate Rentron development server

The production JSON export is an inventory, not a restorable backup. Use `deploy/bootstrap_dev_server.py` to create a small test layout with fresh Discord IDs. The existing `/restore` command is not suitable for this: it copies production permission values and does not translate old role IDs in channel overwrites.

## 1. Create the Discord resources

1. In Discord, create a new server named **TMH Development**. Keep it invite-only. Turn on Developer Mode and copy its server ID.
2. In the [Discord Developer Portal](https://discord.com/developers/applications), create a **separate application** named **Rentron Dev** and add a bot. Save its token privately; do not paste it in chat or GitHub.
3. On that application's Bot page, enable **Presence**, **Server Members**, and **Message Content** privileged intents. The current bot requests all three when connecting. The development app must use its own token and application ID.
   Keep **Public Bot** off if the portal allows it, so only the app owner or team can invite it.
4. Invite the dev bot only to the dev server with `bot` and `applications.commands` scopes. For initial setup in this isolated server, grant Administrator permission. The invite URL is `https://discord.com/oauth2/authorize?client_id=DEV_APPLICATION_ID&permissions=8&scope=bot%20applications.commands` with the real dev application ID substituted.

## 2. Prepare isolated VM files

Use `/srv/rentron-dev` on maynard-doc-vm, separate from `/srv/rentron`. The tokenless directories, Compose file, bootstrap script, and source export have already been staged there. To recreate the directories later:

```sh
install -d -m 700 /srv/rentron-dev
install -d -m 700 -o 10001 -g 10001 /srv/rentron-dev/state /srv/rentron-dev/bootstrap
```

The private export is staged at `/srv/rentron-dev/input/source-export.json` with owner `10001:10001` and mode `600`. Edit `/srv/rentron-dev/.env` and enter only the **dev** bot token and its user ID (`DEV_BOT_USER_ID`, the same numeric application ID shown in the Developer Portal). Leave the guild and resource ID placeholders at zero until the bootstrap completes.

## 3. Review the dry run

Replace `DEV_SERVER_ID` with the new server ID:

```sh
docker run --rm --env-file /srv/rentron-dev/.env \
  --mount type=bind,src=/srv/rentron-dev/input/source-export.json,dst=/input/export.json,readonly \
  --mount type=bind,src=/srv/rentron-dev/bootstrap_dev_server.py,dst=/bootstrap.py,readonly \
  --entrypoint python ghcr.io/themilitaryhub/rentron:latest \
  /bootstrap.py /input/export.json --guild-id DEV_SERVER_ID
```

This only reads Discord. It lists the missing resources it would create. The script refuses the production guild ID and production bot identity.

## 4. Apply to the dev server

After reviewing the dry run, run the same command with an output mount and explicit apply:

```sh
docker run --rm --env-file /srv/rentron-dev/.env \
  --mount type=bind,src=/srv/rentron-dev/input/source-export.json,dst=/input/export.json,readonly \
  --mount type=bind,src=/srv/rentron-dev/bootstrap_dev_server.py,dst=/bootstrap.py,readonly \
  --mount type=bind,src=/srv/rentron-dev/bootstrap,dst=/output \
  --entrypoint python ghcr.io/themilitaryhub/rentron:latest \
  /bootstrap.py /input/export.json --guild-id DEV_SERVER_ID --apply --output-dir /output
```

The script creates ten zero-permission test roles and five category/channel resources. It does not copy production tickets, member overwrites, messages, administrator roles, onboarding, or AutoMod rules. It writes `dev-id-map.json` and `dev-ids.env` under `/srv/rentron-dev/bootstrap`. Rerunning reuses matching resources; duplicate names stop the operation.

Copy the values from `dev-ids.env` into the corresponding keys in `/srv/rentron-dev/.env` without creating duplicate keys. Assign yourself the new **Staff** role. Use test accounts and dummy application data only.

## 5. Start the separate container

After the dev `.env` has the new IDs, keep its token and storage separate from production:

```sh
docker compose --env-file /srv/rentron-dev/.env -f /srv/rentron-dev/compose.yaml config --quiet
docker compose --env-file /srv/rentron-dev/.env -f /srv/rentron-dev/compose.yaml pull
docker compose --env-file /srv/rentron-dev/.env -f /srv/rentron-dev/compose.yaml up -d
docker compose --env-file /srv/rentron-dev/.env -f /srv/rentron-dev/compose.yaml ps
```

The separate Compose project is `rentron-dev`; its state lives at `/srv/rentron-dev/state`. Before opening the Discord gateway, its entrypoint verifies that the token belongs to the pinned dev bot and that the bot belongs **only** to the configured dev guild. It uses a manually selected image for now. A later dev-branch pipeline can build and deploy a distinct development image automatically.

## Verify the application flow

Invite a test account. Confirm the bot DMs its verification step, the application lands in `#discord-applications`, staff can open a private ticket, and approval assigns the new **Verified** and branch roles. Do not submit real identity or service documents in the development server.
