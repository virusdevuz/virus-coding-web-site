"""Local development settings. The base settings already honor .env."""
from .base import *  # noqa: F401,F403

DEBUG = True
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", EMAIL_BACKEND)  # noqa: F405
