#!/usr/bin/env bash
# Nightly off-host backup of one Rentron environment into a restic repository.
#
#   backup-rentron.sh [CONFIG]      (default /etc/rentron-backup.conf)
#
# CONFIG is a root-only shell file setting:
#   RENTRON_ROOT                 /srv/rentron or /srv/rentron-dev
#   RENTRON_BACKUP_TAG           restic tag: rentron or rentron-dev
#   RESTIC_ENV_FILE              file exporting RESTIC_REPOSITORY and RESTIC_PASSWORD
#   RENTRON_KEEP_LOCAL_ARCHIVES  deploy archives to keep in $RENTRON_ROOT/backups (default 10)
#   RENTRON_BACKUP_PUSH_URL      optional Uptime Kuma push URL, called on success and failure
#
# The bot keeps running: state_snapshot.py copies /state with SQLite's online
# backup API into a staging folder, which restic backs up together with the
# environment's .env and compose.yaml. Retention matches the host's other jobs.
set -euo pipefail
umask 077

config=${1:-/etc/rentron-backup.conf}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
[[ -r "$config" ]] || { echo "Backup config $config is missing"; exit 1; }
# shellcheck source=/dev/null
source "$config"
: "${RENTRON_ROOT:?}" "${RENTRON_BACKUP_TAG:?}" "${RESTIC_ENV_FILE:?}"
keep_local=${RENTRON_KEEP_LOCAL_ARCHIVES:-10}
[[ "$keep_local" =~ ^[1-9][0-9]*$ ]] || { echo 'RENTRON_KEEP_LOCAL_ARCHIVES must be a positive number'; exit 1; }
[[ "$RENTRON_BACKUP_TAG" =~ ^[a-z0-9-]+$ ]] || { echo 'RENTRON_BACKUP_TAG must be lowercase letters, digits or dashes'; exit 1; }

push() {
  # Never echo the URL: its token is a credential.
  [[ -n "${RENTRON_BACKUP_PUSH_URL:-}" ]] || return 0
  curl -fsS -m 10 -o /dev/null -G "$RENTRON_BACKUP_PUSH_URL" \
    --data-urlencode "status=$1" --data-urlencode "msg=$2" \
    || echo 'Uptime Kuma push failed (backup result unaffected)'
}

staging=${RENTRON_BACKUP_STAGING:-/var/tmp}/rentron-backup-$RENTRON_BACKUP_TAG
cleanup() { rm -rf -- "$staging"; }

exec 9>"${RENTRON_BACKUP_LOCK_DIR:-/run}/rentron-backup-$RENTRON_BACKUP_TAG.lock"
flock -n 9 || { echo 'Another Rentron backup is running'; exit 1; }

# Report from an EXIT trap, not only ERR: some failures (such as `source` of a
# missing file) make bash exit without running the ERR trap.
completed=false
failed_line=unknown
trap 'failed_line=$LINENO' ERR
on_exit() {
  local status=$?
  if [[ "$completed" != true ]]; then
    echo "[$(date)] Rentron backup ($RENTRON_BACKUP_TAG) FAILED near line $failed_line (exit $status)"
    push down "backup failed near line $failed_line (exit $status)"
  fi
  cleanup
}
trap on_exit EXIT

echo "[$(date)] Starting Rentron backup ($RENTRON_BACKUP_TAG)"
# shellcheck source=/dev/null
source "$RESTIC_ENV_FILE"
# Fails, without creating anything, if the NAS share is not mounted.
restic cat config >/dev/null

cleanup
mkdir -m 0700 "$staging"
python3 "$here/state_snapshot.py" snapshot "$RENTRON_ROOT/state" "$staging/state"
install -m 0600 "$RENTRON_ROOT/.env" "$staging/env"
install -m 0600 "$RENTRON_ROOT/compose.yaml" "$staging/compose.yaml"

restic backup --tag "$RENTRON_BACKUP_TAG" "$staging"
restic forget --tag "$RENTRON_BACKUP_TAG" --keep-daily 14 --keep-weekly 8 --keep-monthly 6 --prune

# Deploy archives (state-<UTC stamp>.tgz) sort by name; keep the newest.
mapfile -t old < <(find "$RENTRON_ROOT/backups" -maxdepth 1 -type f -name 'state-*.tgz' -printf '%f\n' | sort -r | tail -n +"$((keep_local + 1))")
for name in "${old[@]}"; do rm -f -- "$RENTRON_ROOT/backups/$name"; done
echo "Local deploy archives: removed ${#old[@]}, kept up to $keep_local"

completed=true
push up "OK"
echo "[$(date)] Rentron backup ($RENTRON_BACKUP_TAG) complete"
