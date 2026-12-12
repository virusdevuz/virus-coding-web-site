from __future__ import annotations

from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class VirusLocaleMiddleware(LocaleMiddleware):
    """Keep Uzbek as the initial language and surface browser language as a choice.

    Once the user chooses a language, the language cookie/profile takes over
    through the standard Django LocaleMiddleware behavior.
    """

    def process_request(self, request):
        supported = dict(settings.LANGUAGES)
        query_language = (request.GET.get("lang") or "").strip()
        if query_language in supported:
            translation.activate(query_language)
            request.LANGUAGE_CODE = query_language
            request.detected_language = None
            return

        cookie_language = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        if cookie_language in supported:
            request.detected_language = None
            return super().process_request(request)

        detected = translation.get_language_from_request(request, check_path=False)
        if detected not in supported:
            detected = None
        request.detected_language = detected if detected and detected != settings.LANGUAGE_CODE else None
        translation.activate(settings.LANGUAGE_CODE)
        request.LANGUAGE_CODE = settings.LANGUAGE_CODE
