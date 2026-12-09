from __future__ import annotations

import os

from .base import *  # noqa: F401,F403

DEBUG = False
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^health/"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

# Production secrets may never be the local placeholder.
if SECRET_KEY in {
    "unsafe-local-only-change-me",
    "replace-with-a-long-random-value",
    "django-insecure-local",
}:
    raise RuntimeError("DJANGO_SECRET_KEY must be set to a production-grade random value.")

if ALLOWED_HOSTS == ["*"]:
    raise RuntimeError("ALLOWED_HOSTS must be explicit in production; '*' is forbidden.")

if CODE_EXECUTION_MODE == "local":
    # The executor itself also refuses local execution when DEBUG is off.
    CODE_EXECUTION_MODE = os.getenv("CODE_EXECUTION_MODE", "judge0")

# Production should fail loudly if the code execution sandbox is not configured
# only when code submissions are enabled. The editor returns a controlled 503
# if Judge0 is unavailable rather than executing untrusted code on this server.
