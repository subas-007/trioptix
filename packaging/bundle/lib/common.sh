# Shared by install.sh and trioptix (POSIX sh). Sourced from the package's root folder.
# shellcheck shell=sh

# Git Bash on Windows would rewrite in-container paths such as /app/db.
export MSYS_NO_PATHCONV=1

VERSION=$(cat VERSION 2>/dev/null || echo unknown)
COMPOSE=${COMPOSE:-docker compose}
export COMPOSE

say() { printf '%s\n' "$*"; }
warn() { printf 'Warning: %s\n' "$*" >&2; }
die() {
  printf 'Error: %s\n' "$*" >&2
  exit 1
}

need_docker() {
  command -v docker >/dev/null 2>&1 || die "Docker is not installed. Install Docker Engine (Linux) or Docker Desktop (Windows, macOS): https://docs.docker.com/get-docker/"
  docker info >/dev/null 2>&1 || die "Docker is installed but not running, or this user may not use it. Start Docker (on Linux, add yourself to the docker group or use sudo)."
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is missing (the 'docker compose' command). It comes with Docker Desktop; on Linux install the docker-compose-plugin package."
}

# A random string of letters and digits.
rnd() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }

# A Fernet key: 32 random bytes, URL-safe base64.
fernet_key() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '\n'; }

# env_get KEY: the value of KEY in .env (empty if absent).
env_get() { sed -n "s/^$1=//p" .env 2>/dev/null | tail -n 1; }

# env_set KEY VALUE: replace KEY's line in .env, or add it at the end.
env_set() {
  tmp=.env.tmp.$$
  awk -v k="$1" -v v="$2" '
    BEGIN { done = 0 }
    index($0, k "=") == 1 { print k "=" v; done = 1; next }
    { print }
    END { if (!done) print k "=" v }
  ' .env >"$tmp" && cat "$tmp" >.env && rm -f "$tmp"
}

# Add to .env every setting of .env.example it does not have yet (after an upgrade).
env_merge() {
  added=""
  while IFS= read -r line; do
    case $line in '' | '#'*) continue ;; esac
    key=${line%%=*}
    if ! grep -q "^$key=" .env; then
      printf '%s\n' "$line" >>.env
      added="$added $key"
    fi
  done <.env.example
  [ -z "$added" ] || say "New settings added to .env with their defaults:$added"
}

load_images() {
  for f in images/*.tar.gz; do
    [ -e "$f" ] || continue
    say "Loading $(basename "$f" .tar.gz)..."
    docker load -q -i "$f" >/dev/null || die "Could not load $f. Is the file complete? Check it with: sha256sum -c SHA256SUMS"
  done
  for img in trioptix-backend trioptix-frontend; do
    docker image inspect "$img:$VERSION" >/dev/null 2>&1 || die "The image $img:$VERSION is missing: this package looks incomplete."
  done
}

app_url() { env_get APP_URL; }

stack_up() {
  say "Starting Trioptix (the first start takes a minute: the database is created)..."
  $COMPOSE up -d --wait --wait-timeout 300 || {
    warn "Trioptix did not become healthy. The last log lines:"
    $COMPOSE logs --tail=30 backend caddy >&2 || true
    die "Start failed. Fix what the log says, then run ./trioptix start."
  }
}

# Prints True or False.
users_exist() {
  $COMPOSE exec -T backend python manage.py shell -c "from iam.models import User; print(User.objects.exists())" 2>/dev/null | tail -n 1
}

# create_admin EMAIL PASSWORD: the first administrator, while no user exists.
create_admin() {
  ADMIN_EMAIL=$1 ADMIN_PASSWORD=$2 $COMPOSE exec -T -e ADMIN_EMAIL -e ADMIN_PASSWORD backend \
    python manage.py bootstrap_admin
}
