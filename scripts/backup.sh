#!/bin/sh
# P2-1: back up a running Trioptix stack: the database, the evidence files and a manifest.
#
#   scripts/backup.sh [DIR]        (make backup)
#
# Writes DIR (default backups/<UTC time>) with db.dump (pg_dump custom format), attachments.tar.gz,
# manifest.json (version and every applied migration) and SHA256SUMS. The stack stays up: the dump
# is a consistent snapshot, and the files are copied after it, so every file the database names is
# there. COMPOSE overrides the compose command (default: docker compose, from the repository root).
# A backup holds every record and file in clear: keep it as safe as the server itself.
set -eu
# Git Bash on Windows would rewrite in-container paths such as /app/db; keep them as written.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
OUT=${1:-backups/$(date -u +%Y%m%dT%H%M%SZ)}
umask 077
mkdir -p "$OUT"

echo "Backing up to $OUT"
$COMPOSE exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner' >"$OUT/db.dump"
$COMPOSE exec -T backend tar czf - -C /app/db/attachments . >"$OUT/attachments.tar.gz"
$COMPOSE exec -T backend python manage.py backup_info >"$OUT/manifest.json"

if command -v sha256sum >/dev/null 2>&1; then SHA="sha256sum"; else SHA="shasum -a 256"; fi
(cd "$OUT" && $SHA db.dump attachments.tar.gz manifest.json >SHA256SUMS)
echo "Done: $(du -sh "$OUT" | cut -f1) in $OUT"
