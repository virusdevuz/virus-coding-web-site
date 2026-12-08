from __future__ import annotations

from django.conf import settings
from django.templatetags.static import static

SITE_NAME = "Virus-Coding"
SITE_SLOGAN = "Code • Build • Innovate"


def email_branding(base_url: str | None = None) -> dict:
    """Shared absolute branding values for HTML and text emails."""
    base = (base_url or getattr(settings, "SITE_URL", "") or "").rstrip("/")
    logo_path = static("images/logo-email.png")
    return {
        "site_url": base,
        "logo_url": f"{base}{logo_path}" if base else logo_path,
        "site_name": SITE_NAME,
        "slogan": SITE_SLOGAN,
    }
