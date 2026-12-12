from __future__ import annotations

import logging
import secrets

from django.conf import settings

from .seo import is_noindex_path

logger = logging.getLogger("apps.core.security")


def _join(values: list[str]) -> str:
    return " ".join(values)


class SecurityHeadersMiddleware:
    """CSP nonces and hardening headers applied to every response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.csp_nonce = secrets.token_urlsafe(18)
        response = self.get_response(request)
        nonce = f"'nonce-{request.csp_nonce}'"
        directives = {
            "default-src": "'self'",
            "base-uri": "'self'",
            "object-src": "'none'",
            "frame-ancestors": "'self'",
            "form-action": "'self' https://accounts.google.com",
            "script-src": _join([*settings.CSP_SCRIPT_SRC, nonce]),
            "style-src": _join(settings.CSP_STYLE_SRC),
            "font-src": _join(settings.CSP_FONT_SRC),
            "img-src": _join(settings.CSP_IMG_SRC),
            "connect-src": _join([*settings.CSP_CONNECT_SRC, nonce]),
            "frame-src": _join([*settings.CSP_FRAME_SRC, "blob:", "data:", "https://runner.virusdev.uz"]),
            "worker-src": "'self' blob: https://cdn.jsdelivr.net",
            "manifest-src": "'self'",
        }
        if not settings.DEBUG:
            directives["upgrade-insecure-requests"] = ""
        response.headers["Content-Security-Policy"] = "; ".join(
            f"{key} {value}".strip() for key, value in directives.items()
        ) + ";"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
        )
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not response.has_header("Referrer-Policy"):
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if response.status_code >= 400 or is_noindex_path(request.path):
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response


class ManualMaintenanceMiddleware:
    """Serve the scheduled maintenance page when an administrator enables it."""

    EXEMPT_PREFIXES = (
        "/health/",
        "/static/",
        "/media/",
        "/favicon.",
        "/robots.txt",
        "/sitemap.xml",
        "/service-worker.js",
        "/offline/",
        "/control-panel/",
        "/django-admin/",
        "/auth/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(self.EXEMPT_PREFIXES):
            return self.get_response(request)
        try:
            from django.core.cache import cache

            site = cache.get("site-settings")
            if site is None:
                from .models import SiteSettings

                site = SiteSettings.load()
                cache.set("site-settings", site, 30)
        except Exception:  # noqa: BLE001
            return self.get_response(request)
        if not site.maintenance_active:
            return self.get_response(request)
        user = getattr(request, "user", None)
        if user and user.is_authenticated and (
            user.is_staff or user.is_superuser or getattr(user, "is_administrator", False)
        ):
            return self.get_response(request)
        return self._maintenance_response(request, site)

    @staticmethod
    def _maintenance_response(request, site):
        from django.http import HttpResponse, JsonResponse
        from django.template.loader import get_template
        from django.utils import timezone, translation

        now = timezone.now()
        remaining = None
        if site.maintenance_ends_at:
            remaining = max(1, int((site.maintenance_ends_at - now).total_seconds()))
        refresh_seconds = max(15, min(60, remaining or 60))
        language = translation.get_language() or settings.LANGUAGE_CODE
        message = site.maintenance_message or "Tizim rejalashtirilgan texnik xizmatda."
        wants_json = (
            request.path.startswith(("/api/", "/ws/"))
            or "application/json" in request.headers.get("Accept", "")
            or request.headers.get("x-requested-with") == "XMLHttpRequest"
        )
        if wants_json:
            response = JsonResponse(
                {
                    "detail": message,
                    "status": 503,
                    "maintenance": True,
                    "starts_at": site.maintenance_starts_at.isoformat()
                    if site.maintenance_starts_at
                    else None,
                    "ends_at": site.maintenance_ends_at.isoformat()
                    if site.maintenance_ends_at
                    else None,
                },
                status=503,
            )
        else:
            template = get_template("errors/503_manual.html")
            response = HttpResponse(
                template.render(
                    {
                        "site": site,
                        "message": message,
                        "starts_at": site.maintenance_starts_at,
                        "ends_at": site.maintenance_ends_at,
                        "remaining_seconds": remaining,
                        "remaining_minutes": max(1, round(remaining / 60)) if remaining else None,
                        "refresh_seconds": refresh_seconds,
                        "current_language": language,
                    }
                ),
                status=503,
            )
        response["Retry-After"] = str(max(30, min(remaining or 60, 3600)))
        response["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response


class Pretty404Middleware:
    """Show the designed 404 page even while ``DEBUG=True`` is enabled.

    Django normally replaces ``handler404`` with its technical URLconf page in
    debug mode. This middleware only replaces that technical page (not
    intentional 404 responses such as missing certificates) and does nothing
    when ``DEBUG`` is off.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            settings.DEBUG
            and response.status_code == 404
            and response.get("Content-Type", "").startswith("text/html")
            and not request.path.startswith(("/static/", "/media/", "/favicon."))
        ):
            content = response.content or b""
            if b"URLconf defined" in content or b"Page not found" in content:
                from django.shortcuts import render

                return render(request, "errors/404.html", status=404)
        return response


class PreferredLanguageMiddleware:
    """Activate the signed-in user's saved language above browser detection."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.utils import translation

        user_language = getattr(getattr(request, "user", None), "language", None)
        if (
            getattr(request, "user", None)
            and request.user.is_authenticated
            and user_language in dict(settings.LANGUAGES)
            and not request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
            and not request.GET.get("lang")
        ):
            translation.activate(user_language)
            request.LANGUAGE_CODE = user_language
        response = self.get_response(request)
        if response.status_code == 200 and request.user.is_authenticated:
            if user_language and user_language in dict(settings.LANGUAGES):
                if not request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME):
                    response.set_cookie(
                        settings.LANGUAGE_COOKIE_NAME,
                        user_language,
                        max_age=settings.LANGUAGE_COOKIE_AGE,
                        samesite="Lax",
                        secure=settings.LANGUAGE_COOKIE_SECURE,
                    )
        return response


class LastSeenMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated and response.status_code < 400:
            try:
                from django.core.cache import cache
                from django.utils import timezone

                key = f"last-seen:{request.user.pk}"
                if not cache.get(key):
                    request.user.__class__.objects.using("auth").filter(pk=request.user.pk).update(
                        last_seen=timezone.now()
                    )
                    cache.set(key, True, 300)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Last seen update skipped: %s", type(exc).__name__)
        return response
