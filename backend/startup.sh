#!/bin/sh
# Migrate, optional one-time admin bootstrap (FR-AUTH-08), then gunicorn.
set -eu
python manage.py migrate --noinput
# P2-2: on a server, log what is set up for a laptop (warnings only; the stack still starts).
if [ "${DJANGO_DEBUG:-False}" != "True" ]; then python manage.py check --deploy || true; fi
python manage.py bootstrap_admin
# Threads let one slow request (an assistant answer) wait without holding up other pages. Idle
# connections stay open longer than the two clients keep them (the frontend's Node: 4 s; Caddy: 2 min),
# so neither reuses one the server has just closed.
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-3}" \
  --threads "${GUNICORN_THREADS:-4}" --timeout "${GUNICORN_TIMEOUT:-300}" \
  --keep-alive "${GUNICORN_KEEPALIVE:-150}" \
  --worker-tmp-dir /tmp --no-control-socket --access-logfile - --forwarded-allow-ips="*"
