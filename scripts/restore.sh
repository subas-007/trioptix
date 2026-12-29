#!/bin/sh
# P2-1: restore a backup made by scripts/backup.sh into this stack. It REPLACES the database and
# the evidence files.
#
#   scripts/restore.sh DIR [--yes]        (make restore BACKUP=DIR)
#
# 1. Checks the checksums, and that this code knows every migration in the backup (a backup from a
#    newer version is refused; one from an older version is migrated forward on start).
# 2. Stops the app services, restores the database into an empty one, and the files.
# 3. Starts the stack, which runs any newer migrations.
set -eu
# Git Bash on Windows would rewrite in-container paths such as /app/db; keep them as written.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
DIR=${1:?usage: scripts/restore.sh DIR [--yes]}
[ -f "$DIR/manifest.json" ] && [ -f "$DIR/db.dump" ] && [ -f "$DIR/attachments.tar.gz" ] || {
  echo "$DIR is not a backup: it needs db.dump, attachments.tar.gz and manifest.json." >&2
  exit 1
}

if command -v sha256sum >/dev/null 2>&1; then SHA="sha256sum"; else SHA="shasum -a 256"; fi
(cd "$DIR" && $SHA -c --quiet SHA256SUMS) || { echo "The backup is damaged: a checksum does not match." >&2; exit 1; }
$COMPOSE run --rm --no-deps -T backend python manage.py backup_check - <"$DIR/manifest.json"

if [ "${2:-}" != "--yes" ]; then
  printf 'This replaces the database and the evidence files of this stack. Type restore to go on: '
  read -r answer
  [ "$answer" = restore ] || { echo "Stopped; nothing changed."; exit 1; }
fi

echo "Stopping the app"
$COMPOSE stop caddy frontend huey backend
$COMPOSE up -d --wait postgres
echo "Restoring the database"
$COMPOSE exec -T postgres sh -c \
  'dropdb -U "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
$COMPOSE exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' \
  <"$DIR/db.dump"
echo "Restoring the files"
$COMPOSE run --rm --no-deps -T --entrypoint sh backend -c \
  'find /app/db/attachments -mindepth 1 -delete && tar xzf - -C /app/db/attachments' <"$DIR/attachments.tar.gz"
echo "Starting the stack (newer migrations run now)"
$COMPOSE up -d --wait
echo "Restored $DIR"
