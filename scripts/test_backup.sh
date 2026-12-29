#!/bin/sh
# P2-1 exit gate: back up, wipe, restore, and find the same data. Runs on its own stack
# (project triobackup: the database and the API only), never on the one on :8443. Also checks
# that a damaged backup and one from a newer version are refused before anything changes.
set -eu
# Git Bash on Windows would rewrite in-container paths such as /app/db; keep them as written.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Run make env first: the stack reads .env." >&2; exit 1; }
export COMPOSE="docker compose -p triobackup -f docker-compose.yml -f scripts/test_backup.compose.yml"
export COMPOSE_BAKE=false
WORK=$(mktemp -d)
trap '$COMPOSE down -v >/dev/null 2>&1; rm -rf "$WORK"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

counts() {
  # The query goes in on stdin: inside sh -c '...' its own quotes would be lost.
  $COMPOSE exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -At -F" "' <<'SQL'
select table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from public.%I',
  table_name), false, true, '')))[1]::text
from information_schema.tables where table_schema = 'public' and table_type = 'BASE TABLE'
order by 1;
SQL
}
files() { $COMPOSE exec -T backend sh -c 'cd /app/db/attachments && find . -type f -exec sha256sum {} + | sort -k2'; }
login() {
  $COMPOSE exec -T backend curl -fsS -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
    -d '{"email": "backup-admin@backup.test", "password": "Backup-Admin-Pass-2026"}' \
    http://127.0.0.1:8000/api/iam/login/
}

echo "1. A stack with demo data and a file"
$COMPOSE down -v >/dev/null 2>&1 || true
$COMPOSE up -d --build --wait >/dev/null
$COMPOSE exec -T backend python manage.py seed_demo --reset >/dev/null
$COMPOSE exec -T backend sh -c 'mkdir -p /app/db/attachments/check && head -c 4096 /dev/urandom > /app/db/attachments/check/f.bin'
counts >"$WORK/before.counts"
files >"$WORK/before.files"
[ "$(grep -c . "$WORK/before.files")" -ge 1 ] || fail "no file to back up"
grep -q '^core_appliedcontrol [1-9]' "$WORK/before.counts" || fail "the demo data did not load"

echo "2. Back up"
sh scripts/backup.sh "$WORK/b" >/dev/null

echo "3. A damaged backup and a newer one are refused, and nothing changes"
cp -r "$WORK/b" "$WORK/damaged"
printf 'x' >>"$WORK/damaged/db.dump"
sh scripts/restore.sh "$WORK/damaged" --yes >"$WORK/damaged.log" 2>&1 && fail "a damaged backup was restored"
grep -q "checksum" "$WORK/damaged.log" || fail "no checksum message: $(cat "$WORK/damaged.log")"
cp -r "$WORK/b" "$WORK/newer"
$COMPOSE exec -T backend python -c "
import json, sys
m = json.load(sys.stdin); m['migrations']['core'].append('9999_from_the_future'); print(json.dumps(m))
" <"$WORK/b/manifest.json" >"$WORK/newer/manifest.json"
(cd "$WORK/newer" && sha256sum db.dump attachments.tar.gz manifest.json >SHA256SUMS)
sh scripts/restore.sh "$WORK/newer" --yes >"$WORK/newer.log" 2>&1 && fail "a newer backup was restored"
grep -q "newer version" "$WORK/newer.log" || fail "no version message: $(cat "$WORK/newer.log")"
[ "$(login)" = 200 ] || fail "the stack stopped working after a refused restore"

echo "4. Wipe the database and the files, then restore"
$COMPOSE down -v >/dev/null
$COMPOSE up -d --wait >/dev/null
counts >"$WORK/empty.counts"
cmp -s "$WORK/before.counts" "$WORK/empty.counts" && fail "the wipe left the data"
sh scripts/restore.sh "$WORK/b" --yes >/dev/null

echo "5. The same rows, the same files, and sign-in works"
counts >"$WORK/after.counts"
files >"$WORK/after.files"
diff "$WORK/before.counts" "$WORK/after.counts" >&2 || fail "row counts differ"
diff "$WORK/before.files" "$WORK/after.files" >&2 || fail "files differ"
[ "$(login)" = 200 ] || fail "sign-in failed after the restore"
echo "PASS: $(wc -l <"$WORK/after.counts" | tr -d ' ') tables and $(wc -l <"$WORK/after.files" | tr -d ' ') files match."
