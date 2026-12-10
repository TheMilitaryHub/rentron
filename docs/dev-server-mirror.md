# Mirror the production server structure into tmh_dev

The private server export is staged on `maynard-doc-fed` at `/srv/rentron-dev/input/source-export.json`. The mirror tool is `deploy/mirror_dev_server.py`; it targets only the dedicated dev guild and dev bot. It does not need a production token.

Run the tool inside the running dev container, where `DISCORD_BOT_TOKEN` is already set. Stage the script and snapshot privately with `docker cp`, then run without `--apply` for a read-only summary. An apply run writes a pre-change backup, an ID map, and a report under `/srv/rentron-dev/state/mirror`. These files contain private server configuration and must remain off GitHub.

```bash
sudo docker cp /srv/rentron-dev/tools/mirror_dev_server.py rentron-dev-rentron-1:/tmp/mirror_dev_server.py
sudo docker cp /srv/rentron-dev/input/source-export.json rentron-dev-rentron-1:/tmp/source-export.json
sudo docker exec -u 0 rentron-dev-rentron-1 python /tmp/mirror_dev_server.py --source /tmp/source-export.json --output-dir /state/mirror
sudo docker exec -u 0 rentron-dev-rentron-1 python /tmp/mirror_dev_server.py --source /tmp/source-export.json --output-dir /state/mirror --apply
```

The apply operation is resumable. It reuses roles and channels by unique name and refuses ambiguous matches. Discord may give many newly created roles the same numeric position. The guard checks that `Rennybot_Dev` is above every imported role before applying role permissions. The report's `order_deferred` field means Discord's tied positions prevented an exact production role ordering; it does not block role permissions or channel creation.

The mirror excludes live application tickets, personal archive chats, member-specific permission overwrites, messages, files, role memberships, webhooks, integrations, and unrelated managed roles. Role icon hashes and production boost features cannot be restored from the export. Review the report's `unavailable` entries for Community-dependent announcement/forum/stage channels, welcome screen, and AutoMod. Enable Community in the dev server through Discord's safety setup before rerunning if those settings are required.

After the run, check `discord-applications` and `ticket-logs` still have the IDs in `/srv/rentron-dev/bootstrap/dev-ids.env`; check `/botstats` and a test application with a staff account. A second dry run should report no structural changes except any documented Discord feature gaps.

## December 9 migration result

The source snapshot exported at `2026-12-09T01:29:59Z` has been applied to `tmh_dev`. The target now has 107 roles including `@everyone`, 141 channels including dev-only channels, and four AutoMod rules. The imported role order is strictly below `Rennybot_Dev` and matches the source's relative order. The application review and ticket-log IDs remained unchanged; the container stayed healthy. The latest apply's `postcheck.clean` is `true`.

Twelve personal or live ticket channels and nine member-specific overwrites were omitted. The production welcome screen was not copied: it points to `#check-in` and `#rules`, and `#rules` denies View Channel to `@everyone`; Discord rejected that welcome-screen configuration. The dev newcomer gate also hides `#check-in` until approval. To add a dev welcome screen, select public dev channels such as `#start-here` in Discord's UI. Do not change the copied private channel permissions solely to satisfy the welcome-screen requirement. See [tmh_dev newcomer gate](dev-entry-gate.md).

The production rules, community-updates, and safety-alert channel references did not persist in Discord after the Community wizard and permission changes. The mirror reports these three references as manual Community setup instead of repeatedly trying to apply them. Choose valid dev channels in Discord's Community settings if those references are needed for testing.
