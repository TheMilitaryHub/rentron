# Rentron production auto deploy and status alerts

Production deployment follows the successful `Rentron CI` run for a push to `main`. The deploy workflow also retains a manual dispatch path. It runs on a dedicated runner on `maynard-doc-vm`, validates that the selected SHA is still the current `main` head, pulls the matching GHCR image, validates the host configuration, backs up local state, recreates only the Rentron Compose service, and waits for a healthy container. No production deploy runs for pull requests or `dev` pushes.

One Discord channel webhook receives two distinct alerts. The bot sends a startup alert after Discord command sync and the loopback control API are ready. The workflow sends a deploy alert only after the new container is healthy. Both include the image SHA; neither contains credentials, member data, or mentions. A missing webhook URL blocks automated deployment before the container is stopped. A failed startup alert does not crash the bot. The webhook URL remains in root-owned `/srv/rentron/.env` and is never committed or printed.

The repository is public, so the runner must be dedicated to Rentron and restricted to the production workflow on `main` using an organization runner group where available. Before registration, protect `main` and `dev` with required PR checks and no force pushes. The existing TVP runner and Compose project remain separate.

Rollout requires a human to create the Discord webhook and save its URL on the VM, and to register the dedicated runner with a short-lived GitHub token. The workflow code, bot alert code, tests, and host prerequisites can be prepared without either secret.
