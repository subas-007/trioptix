#!/bin/sh
# P2-1: restore a backup made by scripts/backup.sh into this stack. It REPLACES the database and
# the evidence files.
#
#   scripts/restore.sh DIR [--yes]        (make restore BACKUP=DIR)
#
# 1. Checks the checksums, and that this code knows every migration in the backup (a backup from a
#    newer version is refused; one from an older version is migrated forward on start). An
#    encrypted backup (db.dump.enc, attachments.tar.gz.enc) needs BACKUP_PASSPHRASE or
#    BACKUP_PASSPHRASE_FILE, and is decrypted in full once as a check, so a wrong passphrase or a
#    changed file is refused here too.
# 2. Stops the app services, restores the database into an empty one, and the files.
# 3. Starts the stack, which runs any newer migrations.
set -eu
# Git Bash on Windows would rewrite in-container paths such as /app/db; keep them as written.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose}
DIR=${1:?usage: scripts/restore.sh DIR [--yes]}
if [ -f "$DIR/db.dump.enc" ] && [ -f "$DIR/attachments.tar.gz.enc" ]; then
  ENCRYPTED=yes DB="$DIR/db.dump.enc" FILES="$DIR/attachments.tar.gz.enc"
elif [ -f "$DIR/db.dump" ] && [ -f "$DIR/attachments.tar.gz" ]; then
  ENCRYPTED=no DB="$DIR/db.dump" FILES="$DIR/attachments.tar.gz"
else
  ENCRYPTED=none
fi
[ -f "$DIR/manifest.json" ] && [ "$ENCRYPTED" != none ] || {
  echo "$DIR is not a backup: it needs db.dump, attachments.tar.gz (or both .enc) and manifest.json." >&2
  exit 1
}
if [ -n "${BACKUP_PASSPHRASE_FILE:-}" ]; then
  BACKUP_PASSPHRASE=$(cat "$BACKUP_PASSPHRASE_FILE")
fi
export BACKUP_PASSPHRASE="${BACKUP_PASSPHRASE:-}"
if [ "$ENCRYPTED" = yes ] && [ -z "$BACKUP_PASSPHRASE" ]; then
  echo "This backup is encrypted: set BACKUP_PASSPHRASE or BACKUP_PASSPHRASE_FILE." >&2
  exit 1
fi

crypt() { $COMPOSE run --rm --no-deps -T -e BACKUP_PASSPHRASE backend python manage.py backup_crypt "$@"; }
# The backup file as it was written, decrypted on the way when it is encrypted.
plain() { if [ "$ENCRYPTED" = yes ]; then crypt decrypt <"$1"; else cat "$1"; fi; }
# plain FILE | consumer, failing if either side fails (POSIX sh has no pipefail).
feed() {
  file=$1
  shift
  flag=$(mktemp)
  rm -f "$flag"
  { plain "$file" || : >"$flag"; } | "$@"
  if [ -e "$flag" ]; then
    rm -f "$flag"
    echo "Could not read $file." >&2
    exit 1
  fi
}

if command -v sha256sum >/dev/null 2>&1; then SHA="sha256sum"; else SHA="shasum -a 256"; fi
(cd "$DIR" && $SHA -c --quiet SHA256SUMS) || { echo "The backup is damaged: a checksum does not match." >&2; exit 1; }
$COMPOSE run --rm --no-deps -T backend python manage.py backup_check - <"$DIR/manifest.json"
if [ "$ENCRYPTED" = yes ]; then
  echo "Checking the passphrase and both encrypted files"
  crypt check <"$DB" || exit 1
  crypt check <"$FILES" || exit 1
fi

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
feed "$DB" $COMPOSE exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error'
echo "Restoring the files"
feed "$FILES" $COMPOSE run --rm --no-deps -T --entrypoint sh backend -c \
  'find /app/db/attachments -mindepth 1 -delete && tar xzf - -C /app/db/attachments'
echo "Starting the stack (newer migrations run now)"
$COMPOSE up -d --wait
echo "Restored $DIR"
