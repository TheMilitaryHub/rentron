# Dev branch deployment on maynard-doc-fed

## Goal

Keep the separate `Rennybot_Dev` instance on `tmh_dev` current with reviewed changes merged to `dev`. Production remains on maynard-doc-vm and deploys only from `main`.

## Design

- Extend the existing CI workflow so a successful `dev` push publishes `ghcr.io/themilitaryhub/rentron:dev-sha-<full-commit>`. Keep the existing `main` image tags and production deployment unchanged. Pull request builds do not publish.
- Add `deploy-dev.yml` on the default branch. It runs only after a successful `Rentron CI` push run whose head branch is `dev` in this repository. A separate `rentron-development` runner group restricted to this repository and workflow routes it to maynard-doc-fed; this group has already been created by the server owner.
- Use a dedicated runner account and service on maynard-doc-fed with the `rentron-dev` label. Its Docker access is limited operationally by the runner group's selected workflow and protected branches. It does not reuse the Ganteva runner.
- The release script checks the host name and that the target SHA is still the current `dev` tip, pulls the exact dev image, validates the private dev token against application `1580067978396049500` and sole guild `1580067605975269486` pinned in code before replacing the container, verifies Compose and core IDs, then backs up the local state and recreates only the `rentron-dev` service. It waits for the existing health check. On failure it restores the previous image and Compose file and retains the state backup.
- Keep `/srv/rentron-dev/.env` and `/srv/rentron-dev/state` on maynard-doc-fed. The dev token is never stored in GitHub Actions secrets, logs, or the repository. The GHCR package stays private; the restricted deployment job uses its short-lived `GITHUB_TOKEN` with `packages: read` to pull images. The workflow does not run production code or use production token, files, or runner.

## Manual controls and verification

- A `workflow_dispatch` preflight or deploy mode can target only the current `dev` SHA. The production workflow remains separate.
- Verify the runner group restrictions and runner identity before registration. Test one `dev` promotion and confirm that the dev container uses the new exact image, is healthy, and logs in only to `tmh_dev`; confirm the production image is unchanged.
