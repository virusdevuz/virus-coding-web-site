"""Shared settings for Virus-Coding.

External credentials are loaded strictly from environment variables
(local `.env` in development, secret manager in production).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from celery.schedules import crontab
from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")
RUNNING_TESTS = "test" in sys.argv


def env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Required environment variable is missing: {name}")
    return value


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def database_config(url: str, *, application_name: str, test_name: str) -> dict:
    """Convert a PostgreSQL URL into a Django 6 database configuration."""
    parsed = urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RuntimeError(
            f"{application_name} must be a PostgreSQL-compatible URL; got scheme {parsed.scheme!r}."
        )
    query = parse_qs(parsed.query)
    options: dict[str, object] = {
        "application_name": application_name,
        "connect_timeout": 10,
        "sslmode": query.get("sslmode", ["require"])[0],
    }
    if "channel_binding" in query:
        options["channel_binding"] = query["channel_binding"][0]
    # Shared psycopg pool avoids one cold TLS/PostgreSQL connection per worker thread.
    # Test database lifecycle is safer without pooling.
    if not RUNNING_TESTS:
        options["pool"] = {
            "min_size": env_int("DB_POOL_MIN_SIZE", 1),
            "max_size": env_int("DB_POOL_MAX_SIZE", 10),
            "timeout": env_int("DB_POOL_TIMEOUT", 60),
            "max_idle": env_int("DB_POOL_MAX_IDLE", 300),
            "max_lifetime": env_int("DB_POOL_MAX_LIFETIME", 1800),
        }
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")) or "postgres",
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or 5432),
        "OPTIONS": options,
        # psycopg pooling requires CONN_MAX_AGE=0; the pool itself reuses
        # physical connections and keeps them warm between requests.
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": True,
        # TiDB Cloud's PostgreSQL wire endpoint and poolers may not support
        # PostgreSQL named/server-side cursors (pg_cursors).
        "DISABLE_SERVER_SIDE_CURSORS": True,
        "TEST": {"NAME": test_name},
    }


SECRET_KEY = env("DJANGO_SECRET_KEY", "unsafe-local-only-change-me")
DEBUG = env_bool("DEBUG", False)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
SITE_ID = 1

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "rest_framework",
    "django_htmx",
    "apps.accounts.apps.AccountsConfig",
    "apps.core.apps.CoreConfig",
    "apps.courses.apps.CoursesConfig",
    "apps.lessons.apps.LessonsConfig",
    "apps.quizzes.apps.QuizzesConfig",
    "apps.coding.apps.CodingConfig",
    "apps.games.apps.GamesConfig",
    "apps.gamification.apps.GamificationConfig",
    "apps.leaderboard.apps.LeaderboardConfig",
    "apps.community.apps.CommunityConfig",
    "apps.chat.apps.ChatConfig",
    "apps.notifications.apps.NotificationsConfig",
    "apps.certificates.apps.CertificatesConfig",
    "apps.dashboard.apps.DashboardConfig",
    "apps.control_panel.apps.ControlPanelConfig",
    "apps.translations.apps.TranslationsConfig",
    "apps.monitoring.apps.MonitoringConfig",
    "apps.analytics.apps.AnalyticsConfig",
    "apps.backups.apps.BackupsConfig",
    "apps.classrooms.apps.ClassroomsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "apps.monitoring.middleware.RequestMetricsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "apps.monitoring.middleware.DatabaseHealthMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "apps.core.locale_middleware.VirusLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.middleware.PreferredLanguageMiddleware",
    "apps.core.middleware.ManualMaintenanceMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "apps.core.middleware.LastSeenMiddleware",
    "apps.core.middleware.Pretty404Middleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "apps.core.context_processors.site_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# default = TiDB (main application data); auth = Neon (identity data).
DATABASES = {
    "default": database_config(
        env("TIDB_DATABASE_URL"),
        application_name="virus-coding-tidb",
        test_name="test_virus_coding_main",
    ),
    "auth": database_config(
        env("NEON_DATABASE_URL"),
        application_name="virus-coding-neon",
        test_name="test_virus_coding_auth",
    ),
}

DATABASE_ROUTERS = ["config.db_router.VirusDatabaseRouter"]

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "apps.accounts.backends.EmailOrUsernameBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "core:home"
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_HTTPONLY = False
LANGUAGE_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)
SECURE_REDIRECT_EXEMPT = [r"^health/"]
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000 if not DEBUG else 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "DENY"

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_ADAPTER = "apps.accounts.adapters.VirusAccountAdapter"
SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.VirusSocialAccountAdapter"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = False
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_QUERY_EMAIL = True
# Link an existing local account only when Google reports a verified email.
# Staff/administrator accounts are excluded in VirusSocialAccountAdapter.
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
# Login only needs identity data; do not retain Google access/refresh tokens.
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": os.getenv("GOOGLE_CLIENT_ID", ""),
            "secret": os.getenv("GOOGLE_CLIENT_SECRET", ""),
            "key": "",
        },
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"access_type": "online", "prompt": "select_account"},
        "OAUTH_PKCE_ENABLED": True,
        "VERIFIED_EMAIL": True,
    }
}
GOOGLE_TRANSLATE_API_KEY = os.getenv("GOOGLE_TRANSLATE_API_KEY", "")

GOOGLE_OAUTH_ENABLED = bool(
    os.getenv("GOOGLE_CLIENT_ID", "").strip()
    and os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

# Redis is the cache and channel layer. It is intentionally NOT a database fallback.
REDIS_URL = env("REDIS_URL", "redis://127.0.0.1:6379/0")
PRESENCE_BACKEND = env("PRESENCE_BACKEND", "auto")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "TIMEOUT": 300,
        "KEY_PREFIX": "virus_coding",
    }
}
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    }
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", "redis://127.0.0.1:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/2")
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "Asia/Tashkent"
CELERY_BEAT_SCHEDULE = {
    "refresh-health-snapshot": {
        "task": "apps.monitoring.tasks.persist_health_snapshot",
        "schedule": 60.0,
    },
    "purge-old-daily-activity": {
        "task": "apps.gamification.tasks.purge_old_activity",
        "schedule": crontab(hour=3, minute=20),
    },
    "purge-teacher-applications": {
        "task": "apps.accounts.tasks.purge_teacher_applications",
        "schedule": crontab(hour=3, minute=35),
    },
    "purge-old-analytics": {
        "task": "apps.analytics.tasks.purge_old_analytics",
        "schedule": crontab(hour=3, minute=50),
    },
}

BACKUP_SCHEDULE_ENABLED = env_bool("BACKUP_SCHEDULE_ENABLED", False)
if BACKUP_SCHEDULE_ENABLED:
    CELERY_BEAT_SCHEDULE["daily-platform-backup"] = {
        "task": "apps.backups.tasks.run_platform_backup",
        "schedule": crontab(hour=2, minute=30),
        "kwargs": {"kind": "daily"},
    }

EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Virus-Coding <noreply@localhost>")
EMAIL_TIMEOUT = 20

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media")))
BACKUP_ROOT = Path(env("BACKUP_ROOT", str(BASE_DIR / "backups")))
if not BACKUP_ROOT.is_absolute():
    BACKUP_ROOT = BASE_DIR / BACKUP_ROOT
BACKUP_ENCRYPTION_KEY = os.getenv("BACKUP_ENCRYPTION_KEY", "").strip()
BACKUP_DAILY_RETENTION = env_int("BACKUP_DAILY_RETENTION", 7)
BACKUP_WEEKLY_RETENTION = env_int("BACKUP_WEEKLY_RETENTION", 4)
BACKUP_MONTHLY_RETENTION = env_int("BACKUP_MONTHLY_RETENTION", 3)
BACKUP_MIN_FREE_BYTES = env_int("BACKUP_MIN_FREE_BYTES", 200 * 1024 * 1024)
PG_DUMP_BIN = os.getenv("PG_DUMP_BIN", "pg_dump")
HOST_METRICS_PATH = os.getenv("HOST_METRICS_PATH", "").strip()
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

TIME_ZONE = "Asia/Tashkent"
USE_TZ = True
USE_I18N = True
USE_L10N = True
LANGUAGE_CODE = "uz"
LANGUAGE_COOKIE_NAME = "virus_language"
LANGUAGE_COOKIE_AGE = 60 * 60 * 24 * 365

LANGUAGES = [
    ("uz", "O‘zbekcha"),
    ("en", "English"),
    ("ru", "Русский"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
FORMAT_MODULE_PATH = None

ASSET_VERSION = "2026.12.16.3"
SITE_NAME = "Virus-Coding"
SITE_SLOGAN = "Code • Build • Innovate"
SITE_URL = env("SITE_URL", "http://127.0.0.1:8000")
SEO_BASE_URL = env("SEO_BASE_URL", "https://coding.virusdev.uz").rstrip("/")
GOOGLE_SITE_VERIFICATION = os.getenv("GOOGLE_SITE_VERIFICATION", "").strip()
SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "support@virus-coding.uz")
STRICT_DATABASE_MODE = env_bool("STRICT_DATABASE_MODE", True)
DATABASE_HEALTH_CHECK_INTERVAL = env_int("DATABASE_HEALTH_CHECK_INTERVAL", 10)
MAINTENANCE_BYPASS_TOKEN = os.getenv("MAINTENANCE_BYPASS_TOKEN", "")

CODE_EXECUTION_MODE = env("CODE_EXECUTION_MODE", "local")
CODE_EXECUTION_API_URL = os.getenv("CODE_EXECUTION_API_URL", "")
CODE_EXECUTION_API_KEY = os.getenv("CODE_EXECUTION_API_KEY", "")
CODE_EXECUTION_TIMEOUT = env_int("CODE_EXECUTION_TIMEOUT", 5)
CODE_EXECUTION_MEMORY_MB = env_int("CODE_EXECUTION_MEMORY_MB", 128)
CODE_EXECUTION_MAX_OUTPUT = env_int("CODE_EXECUTION_MAX_OUTPUT", 20000)
CODE_EXECUTION_RATE_LIMIT = env_int("CODE_EXECUTION_RATE_LIMIT", 30)

AUTH_SECURITY = {
    "MAX_LOGIN_ATTEMPTS": 5,
    "LOGIN_WINDOW_SECONDS": 900,
    "VERIFICATION_TTL_SECONDS": 300,
    "VERIFICATION_RESEND_SECONDS": 60,
    "VERIFICATION_MAX_ATTEMPTS": 5,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "%(asctime)s %(levelname)s %(name)s %(process)d %(thread)d %(message)s"
        },
        "security": {"format": "%(asctime)s SECURITY %(levelname)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "application.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
        "security_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "security.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "security",
            "encoding": "utf-8",
        },
    },
    "loggers": {
        "django": {"handlers": ["console", "file"], "level": "INFO"},
        "django.security": {
            "handlers": ["security_file", "console"],
            "level": "WARNING",
            "propagate": False,
        },
        "apps": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
    },
}

CSP_SCRIPT_SRC = env_list(
    "CSP_SCRIPT_SRC",
    "'self' blob: https://cdn.jsdelivr.net https://unpkg.com 'unsafe-eval'",
)
CSP_STYLE_SRC = env_list(
    "CSP_STYLE_SRC", "'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net"
)
CSP_FONT_SRC = env_list("CSP_FONT_SRC", "'self' https://fonts.gstatic.com https://cdn.jsdelivr.net data:")
CSP_IMG_SRC = env_list("CSP_IMG_SRC", "'self' data: blob: https:")
CSP_CONNECT_SRC = env_list(
    "CSP_CONNECT_SRC", "'self' wss: ws: https://cdn.jsdelivr.net"
)
CSP_FRAME_SRC = env_list("CSP_FRAME_SRC", "'self'")
