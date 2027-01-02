#!/usr/bin/env sh
# Run the backend test suite on Linux, as CI does, from any machine with Docker.
#
# Native Windows has no libmagic, so the file-upload tests cannot pass there. This runs pytest in a
# python:3.14-slim container with libmagic1, against the PostgreSQL you already use for tests.
#
#   POSTGRES_PASSWORD=... sh backend/scripts/test-in-docker.sh [pytest arguments]
#
# Settings (environment): POSTGRES_PASSWORD (required), DB_HOST (default host.docker.internal),
# DB_PORT (5433), POSTGRES_DB (grc), POSTGRES_USER (grc). uv's downloads are kept in the Docker
# volume trioptix-test-uv, so later runs start in seconds.
set -eu

: "${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD to the test database password}"
here=$(cd "$(dirname "$0")/.." && pwd)

# MSYS_NO_PATHCONV stops Git Bash rewriting the container paths below into Windows paths.
MSYS_NO_PATHCONV=1 exec docker run --rm -t \
  --add-host=host.docker.internal:host-gateway \
  -v "$here:/src:ro" \
  -v trioptix-test-uv:/root/.cache/uv \
  -e DJANGO_DEBUG=False -e DJANGO_SECRET_KEY=local-test-only \
  -e DB_HOST="${DB_HOST:-host.docker.internal}" -e DB_PORT="${DB_PORT:-5433}" \
  -e POSTGRES_DB="${POSTGRES_DB:-grc}" -e POSTGRES_USER="${POSTGRES_USER:-grc}" \
  -e POSTGRES_PASSWORD \
  -e UV_PROJECT_ENVIRONMENT=/opt/venv -e UV_LINK_MODE=copy -e PYTHONDONTWRITEBYTECODE=1 \
  python:3.14-slim sh -ec '
    apt-get update -qq && apt-get install -y -qq --no-install-recommends libmagic1 >/dev/null
    pip install -q uv==0.14.0
    # The source is mounted read-only; work on a copy so nothing is written back to it.
    mkdir /work && tar -C /src --exclude=./.venv --exclude=./db/jobs -cf - . | tar -C /work -xf - && cd /work
    uv sync --locked --no-install-project -q
    exec /opt/venv/bin/python -m pytest -p no:cacheprovider "$@"
  ' sh "$@"
