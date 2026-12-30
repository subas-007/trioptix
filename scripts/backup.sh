#!/bin/sh
# P2-1: back up a running Trioptix stack: the database, the evidence files and a manifest.
#
#   scripts/backup.sh [DIR]        (make backup)
#
# Writes DIR (default backups/<UTC time>) with db.dump (pg_dump custom format), attachments.tar.gz,
# manifest.json (version and every applied migration) and SHA256SUMS. The stack stays up: the dump
# is a consistent snapshot, and the files are copied after it, so every file the database names is
# there. COMPOSE overrides the compose command (default: docker compose, from the repository root).
#
# Encryption: with BACKUP_PASSPHRASE (or BACKUP_PASSPHRASE_FILE, a file holding it) set, the dump
# and the files are written as db.dump.enc and attachments.tar.gz.enc instead, encrypted in the
# backend container (AES-256-GCM, key from the passphrase by scrypt; core/backup_crypto.py). Nothing
# unencrypted touches the disk. The manifest stays readable: it holds only the version and the
# migrations. Without the passphrase the backup cannot be restored: keep it apart from the backup.
# Without encryption a backup holds every record and file in clear: keep it as safe as the server.
set -eu
# Git Bash on Windows would rewrite in-container paths such as /app/db; keep them as written.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
OUT=${1:-backups/$(date -u +%Y%m%dT%H%M%SZ)}
if [ -n "${BACKUP_PASSPHRASE_FILE:-}" ]; then
  BACKUP_PASSPHRASE=$(cat "$BACKUP_PASSPHRASE_FILE")
fi
export BACKUP_PASSPHRASE="${BACKUP_PASSPHRASE:-}"
umask 077
mkdir -p "$OUT"

dump() { $COMPOSE exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner'; }
files() { $COMPOSE exec -T backend tar czf - -C /app/db/attachments .; }
crypt() { $COMPOSE exec -T -e BACKUP_PASSPHRASE backend python manage.py backup_crypt "$@"; }
# Producer | encrypt > file, failing if either side fails (POSIX sh has no pipefail).
sealed() {
  out=$1
  shift
  rm -f "$OUT/.failed"
  { "$@" || : >"$OUT/.failed"; } | crypt encrypt >"$out"
  if [ -e "$OUT/.failed" ]; then
    rm -f "$OUT/.failed" "$out"
    echo "Backup failed while writing $out." >&2
    exit 1
  fi
}

if [ -n "$BACKUP_PASSPHRASE" ]; then
  echo "Backing up to $OUT (encrypted)"
  crypt encrypt </dev/null >/dev/null # a passphrase too short is refused before anything is read
  sealed "$OUT/db.dump.enc" dump
  sealed "$OUT/attachments.tar.gz.enc" files
  PARTS="db.dump.enc attachments.tar.gz.enc"
else
  echo "Backing up to $OUT (not encrypted: set BACKUP_PASSPHRASE to encrypt)"
  dump >"$OUT/db.dump"
  files >"$OUT/attachments.tar.gz"
  PARTS="db.dump attachments.tar.gz"
fi
$COMPOSE exec -T backend python manage.py backup_info >"$OUT/manifest.json"

if command -v sha256sum >/dev/null 2>&1; then SHA="sha256sum"; else SHA="shasum -a 256"; fi
# shellcheck disable=SC2086 # PARTS is a list of file names without spaces
(cd "$OUT" && $SHA $PARTS manifest.json >SHA256SUMS)
echo "Done: $(du -sh "$OUT" | cut -f1) in $OUT"
