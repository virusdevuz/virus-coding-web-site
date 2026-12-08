from __future__ import annotations

import logging

from django.conf import settings
from django.http import JsonResponse
from django.template.loader import get_template

from .health import cached_snapshot

logger = logging.getLogger("apps.monitoring")
_EXEMPT_PREFIXES = ("/health/", "/static/", "/media/", "/favicon.ico")


class DatabaseHealthMiddleware:
    """Fail closed with HTTP 503 when either mandatory database is down."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(_EXEMPT_PREFIXES):
            return self.get_response(request)
        if not getattr(settings, "STRICT_DATABASE_MODE", True):
            return self.get_response(request)

        snapshot = cached_snapshot()
        if not snapshot["required_ok"]:
            return self._maintenance_response(request)
        return self.get_response(request)

    @staticmethod
    def _maintenance_response(request):
        from django.http import HttpResponse
        from django.utils import translation
        from django.utils.translation import gettext

        wants_json = (
            request.path.startswith(("/api/", "/ws/"))
            or "application/json" in request.headers.get("Accept", "")
            or request.headers.get("x-requested-with") == "XMLHttpRequest"
        )
        # Health middleware runs before LocaleMiddleware so outage requests never
        # touch the DB-backed session table. Read the language cookie directly.
        language = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, settings.LANGUAGE_CODE)
        if language not in dict(settings.LANGUAGES):
            language = settings.LANGUAGE_CODE
        with translation.override(language):
            if wants_json:
                response = JsonResponse(
                    {
                        "detail": gettext(
                            "Virus-Coding vaqtincha texnik xizmatda. Ma'lumotlar bazasi aloqasi tiklanmoqda."
                        ),
                        "status": 503,
                    },
                    status=503,
                )
            else:
                # Deliberately render without request/context processors: while
                # the databases are down no template context may touch the DB.
                template = get_template("errors/503.html")
                response = HttpResponse(
                    template.render({"current_language": language}),
                    status=503,
                )
        response["Retry-After"] = str(max(5, int(getattr(settings, "DATABASE_HEALTH_CHECK_INTERVAL", 10))))
        response["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response
