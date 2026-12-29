"""Trioptix settings. Everything environment-driven (Spec §15.2)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from config.env import env_bool, env_int, env_list, env_str, resolve_secret_key
from config.logging import build_logging

BASE_DIR = Path(__file__).resolve().parent.parent

PRODUCT_NAME = "Trioptix"  # single constant (Spec §2.4, OQ-01)
VERSION = env_str("BUILD_VERSION", "0.1.0-dev")
BUILD_COMMIT = env_str("BUILD_COMMIT", "unknown")

DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = resolve_secret_key(DEBUG)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1,backend")
APP_URL = env_str("APP_URL", "https://localhost:8443")
CSRF_TRUSTED_ORIGINS = [APP_URL]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "knox",
    "django_filters",
    "drf_spectacular",
    "auditlog",
    "django_structlog",
    "iam",
    "core",
    "global_settings",
    "library",
    "customization",
    "secops",
    "integrations",
    "vendors",
    "questionnaires",
    "resilience",
    "ebios",
    "reporting",
    "assistant",
    "huey.contrib.djhuey",
    "notifications",
    "governance",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "auditlog.middleware.AuditlogMiddleware",
    "core.monitoring.RequestIdMiddleware",
    "django_structlog.middlewares.RequestMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = True

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_str("POSTGRES_DB", "grc"),
        "USER": env_str("POSTGRES_USER", "grc"),
        "PASSWORD": env_str("POSTGRES_PASSWORD", ""),
        "HOST": env_str("DB_HOST", "localhost"),
        "PORT": env_str("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ADR-0003: login throttle counters shared by all gunicorn workers.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_table"}}

AUTH_USER_MODEL = "iam.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
# English only: French was dropped on the owner's decision (2026-12-24).
LANGUAGES = [("en", "English")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Security headers (Spec §8.8) -------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# P2-2: Caddy redirects HTTP to HTTPS in front of the API (an in-app redirect would break the
# containers' own health checks), and HSTS preloading is the operator's choice, not ours.
SILENCED_SYSTEM_CHECKS = ["security.W008", "security.W021"]
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# --- DRF / auth --------------------------------------------------------------
AUTH_TOKEN_TTL = env_int("AUTH_TOKEN_TTL", 3600)
AUTH_TOKEN_AUTO_REFRESH_TTL = env_int("AUTH_TOKEN_AUTO_REFRESH_TTL", 36000)
REST_KNOX = {
    "TOKEN_TTL": timedelta(seconds=AUTH_TOKEN_TTL),
    "AUTO_REFRESH": True,
    "AUTO_REFRESH_MAX_TTL": timedelta(seconds=AUTH_TOKEN_AUTO_REFRESH_TTL),
    "MIN_REFRESH_INTERVAL": 60,
    "AUTH_HEADER_PREFIX": "Token",
}
KNOX_TOKEN_MODEL = "knox.AuthToken"
PAT_MAX_DAYS = 365
LOGIN_MAX_FAILURES = 5
# P5 (pen test): failures from one client over all accounts (password spraying), and against one
# account from all clients (guesses shared out over many addresses), in the same window.
LOGIN_MAX_FAILURES_PER_CLIENT = env_int("LOGIN_MAX_FAILURES_PER_CLIENT", 30)
LOGIN_MAX_FAILURES_PER_ACCOUNT = env_int("LOGIN_MAX_FAILURES_PER_ACCOUNT", 20)
LOGIN_FAILURE_WINDOW_SECONDS = 15 * 60
# R2-2: password reset links (single-use, one hour) and invitations (seven days).
PASSWORD_RESET_TIMEOUT = 60 * 60
PASSWORD_RESET_MAX_REQUESTS = 5
PASSWORD_RESET_WINDOW_SECONDS = 60 * 60
INVITATION_DAYS = 7

_RENDERERS: list[str] = ["rest_framework.renderers.JSONRenderer"]
if DEBUG:
    _RENDERERS.append("rest_framework.renderers.BrowsableAPIRenderer")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["iam.authentication.TrioptixTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.DefaultPagination",
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_RENDERER_CLASSES": _RENDERERS,
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "core.exceptions.exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": f"{PRODUCT_NAME} API",
    "DESCRIPTION": "Self-hosted GRC platform API. Authenticate with `Authorization: Token <token>`.",
    "VERSION": VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    # P5 (pen test): the full map of the API is for signed-in users and integrations, not visitors.
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAuthenticated"],
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "AssignmentStatusEnum": "core.models.RequirementAssignment.Status",
        "VulnerabilityStatusEnum": "core.models.Vulnerability.Status",
        "AssessmentStatusEnum": "core.models.ComplianceAssessment.Status",
        "AssessmentReviewStateEnum": "core.models.ComplianceAssessmentReview.State",
        "VendorCategoryEnum": "vendors.models.Vendor.Category",
        "ControlCategoryEnum": "library.models.ReferenceControl.Category",
        "IncidentSeverityEnum": "governance.models.Incident.Severity",
        "SeverityEnum": "core.models.Vulnerability.Severity",
        "StudyStatusEnum": "ebios.models.EbiosStudy.Status",
        "EbiosLevelEnum": "ebios.models.Level",
    },
}

# --- Bootstrap / demo ---------------------------------------------------------
ADMIN_EMAIL = env_str("ADMIN_EMAIL")
ADMIN_PASSWORD = env_str("ADMIN_PASSWORD")
DEMO_DATA_ENABLED = env_bool("DEMO_DATA_ENABLED", False)
DEMO_PASSWORD = env_str("DEMO_PASSWORD")
# ADR-0006: lets E2E tests move the clock. Never set in production images.
E2E_CLOCK_ENABLED = env_bool("E2E_CLOCK_ENABLED", False)

# --- Evidence files (Spec §6.6, LG-16) -------------------------------------------
ATTACHMENT_MAX_SIZE_MB = env_int("ATTACHMENT_MAX_SIZE_MB", 25)
# R2-6: the evidence zip export's limit, and public request-link calls per client per hour.
EVIDENCE_ZIP_MAX_MB = env_int("EVIDENCE_ZIP_MAX_MB", 500)
EVIDENCE_REQUEST_CALLS_PER_HOUR = env_int("EVIDENCE_REQUEST_CALLS_PER_HOUR", 60)
# R3-2: questionnaire and audit share links, per client address and link.
SHARED_LINK_CALLS_PER_HOUR = env_int("SHARED_LINK_CALLS_PER_HOUR", 300)
# Private storage: outside STATIC_ROOT and never routed by Caddy or Django URLs.
ATTACHMENT_ROOT = Path(env_str("ATTACHMENT_ROOT", str(BASE_DIR / "db" / "attachments")))

# --- API integration hub (release 2, request 4) ----------------------------------
# Key for the stored connection secrets (Fernet, urlsafe base64 of 32 bytes). Empty: derived from
# DJANGO_SECRET_KEY, so changing that key makes saved secrets unreadable (re-enter them).
INTEGRATIONS_KEY = env_str("INTEGRATIONS_KEY")
# Off: connections may not reach loopback, link-local, private or reserved addresses (SSRF guard).
INTEGRATIONS_ALLOW_PRIVATE_NETWORKS = env_bool("INTEGRATIONS_ALLOW_PRIVATE_NETWORKS", False)
INTEGRATIONS_TIMEOUT_SECONDS = env_int("INTEGRATIONS_TIMEOUT_SECONDS", 10)
INTEGRATIONS_MAX_RESPONSE_KB = env_int("INTEGRATIONS_MAX_RESPONSE_KB", 2048)

# --- Logging -------------------------------------------------------------------
# P2-3: the bearer token for /api/health/metrics/ (Prometheus); empty turns the endpoint off.
METRICS_TOKEN = env_str("METRICS_TOKEN")
LOGGING = build_logging(env_str("LOG_LEVEL", "INFO").upper(), env_str("LOG_FORMAT", "plain").lower())
DJANGO_STRUCTLOG_CELERY_ENABLED = False

# --- Background jobs, email, notifications, webhooks (R2-1, Spec §10) ----------------------------
# Huey on SQLite: a file on a volume shared by the backend (enqueues) and the worker (runs).
JOBS_ROOT = Path(env_str("JOBS_ROOT", str(BASE_DIR / "db" / "jobs")))
# SqliteHuey opens its file when djhuey is imported, before any AppConfig.ready().
try:
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
except OSError:  # read-only image without the volume: the worker and backend mount it
    pass
HUEY = {
    "huey_class": "huey.SqliteHuey",
    "name": "trioptix",
    "filename": str(JOBS_ROOT / "huey.sqlite3"),
    # True runs tasks in the request (tests, a stack without the worker).
    "immediate": env_bool("HUEY_IMMEDIATE", False),
    "utc": True,
    "consumer": {"workers": env_int("HUEY_WORKERS", 2), "worker_type": "thread"},
}
# Mail is off while EMAIL_HOST is empty; in-app notifications work either way. The env names are
# the Spec's (§10, §15.2); Django 6.1 reads them through MAILERS (the EMAIL_* settings are deprecated).
MAIL_ENABLED = bool(env_str("EMAIL_HOST"))
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": env_str("EMAIL_HOST") or "localhost",
            "port": env_int("EMAIL_PORT", 1025),
            "username": env_str("EMAIL_HOST_USER"),
            "password": env_str("EMAIL_HOST_PASSWORD"),
            "use_tls": env_bool("EMAIL_USE_TLS", False),
            "timeout": env_int("EMAIL_TIMEOUT", 10),
        },
    }
}
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "grc@localhost")
# Webhook deliveries: attempts in all, and the first wait before a retry (doubled each time).
WEBHOOK_ATTEMPTS = env_int("WEBHOOK_ATTEMPTS", 4)
WEBHOOK_RETRY_SECONDS = env_int("WEBHOOK_RETRY_SECONDS", 30)
# R3-7: Kafka. Set the servers to publish every webhook event to the topic as well.
KAFKA_BOOTSTRAP_SERVERS = env_str("KAFKA_BOOTSTRAP_SERVERS")
KAFKA_TOPIC = env_str("KAFKA_TOPIC", "trioptix.events")
KAFKA_SECURITY_PROTOCOL = env_str("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT")
KAFKA_SASL_MECHANISM = env_str("KAFKA_SASL_MECHANISM")
KAFKA_USERNAME = env_str("KAFKA_USERNAME")
KAFKA_PASSWORD = env_str("KAFKA_PASSWORD")
KAFKA_TIMEOUT_SECONDS = env_int("KAFKA_TIMEOUT_SECONDS", 10)
