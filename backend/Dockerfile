# Trioptix API image. Non-root, read-only rootfs friendly (Spec §8.10).
FROM python:3.14-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
RUN apt-get update && apt-get install -y --no-install-recommends libmagic1 curl \
    && rm -rf /var/lib/apt/lists/* \
    # P3-1: the app runs from uv's environment; the base image's own pip is never used.
    && python -m pip uninstall -y -q pip && rm -rf /usr/local/lib/python3.*/ensurepip
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# P3-1: no download cache left in the image (169 MB, and old build tools a scanner flags).
RUN uv sync --locked --no-dev --no-install-project --no-cache
COPY . .
ARG BUILD_VERSION=0.1.0 BUILD_COMMIT=unknown
ENV BUILD_VERSION=$BUILD_VERSION BUILD_COMMIT=$BUILD_COMMIT DJANGO_DEBUG=False
RUN DJANGO_SECRET_KEY=build-only-collectstatic python manage.py collectstatic --noinput \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/db/attachments /app/db/jobs && chown -R app:app /app/db
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=6 CMD curl -fsS http://127.0.0.1:8000/api/health/ || exit 1
CMD ["sh", "/app/startup.sh"]
