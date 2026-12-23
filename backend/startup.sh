#!/bin/sh
# Migrate, optional one-time admin bootstrap (FR-AUTH-08), then gunicorn.
set -eu
python manage.py migrate --noinput
python manage.py bootstrap_admin
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-3}" \
  --worker-tmp-dir /tmp --no-control-socket --access-logfile - --forwarded-allow-ips="*"
