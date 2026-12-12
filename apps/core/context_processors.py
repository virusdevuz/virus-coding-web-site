from __future__ import annotations

from django.conf import settings
from django.templatetags.static import static
from django.utils import translation

from . import seo
from .announcements import for_request as announcements_for_request
from .reports import SITE_REPORT_UUID


def _safe_announcements(request):
    try:
        return announcements_for_request(request)
    except Exception:  # noqa: BLE001
        return []


def site_context(request):
    """Shared template context. Every external lookup is defensive."""
    from apps.notifications.services import unread_count

    site = None
    try:
        from django.core.cache import cache

        from .models import SiteSettings

        site = cache.get("site-settings")
        if site is None:
            site = SiteSettings.load()
            cache.set("site-settings", site, 60)
    except Exception:  # noqa: BLE001
        try:
            from .models import SiteSettings

            site = SiteSettings.load()
        except Exception:  # noqa: BLE001
            site = None

    profile = None
    user_xp = None
    unread_notifications = 0
    theme = request.COOKIES.get("theme", "dark")
    if getattr(request, "user", None) and request.user.is_authenticated:
        try:
            profile = request.user.profile
            theme = profile.theme
        except Exception:  # noqa: BLE001
            profile = None
        user_xp = getattr(request, "_site_user_xp", None)
        if user_xp is None:
            try:
                from apps.gamification.models import UserXP

                user_xp = UserXP.objects.select_related("rank").filter(user_uuid=request.user.uuid).first()
            except Exception:  # noqa: BLE001
                user_xp = None
        unread_notifications = unread_count(request.user.uuid)

    current_language = translation.get_language() or settings.LANGUAGE_CODE
    alternates = []
    for language_code, _language_name in settings.LANGUAGES:
        params = request.GET.copy()
        params["lang"] = language_code
        alternates.append((language_code, f"{seo.absolute_url(request.path)}?{params.urlencode()}"))
    default_params = request.GET.copy()
    default_params.pop("lang", None)
    default_url = seo.absolute_url(request.path)
    if default_params:
        default_url = f"{default_url}?{default_params.urlencode()}"
    alternates.append(("x-default", default_url))
    if user_xp and getattr(user_xp, "rank", None):
        from apps.translations.content import apply_translations

        apply_translations(user_xp.rank, ["name"], current_language)
    detected_language = getattr(request, "detected_language", None)
    language_suggestion = None
    if detected_language and not getattr(request.user, "is_authenticated", False):
        language_suggestion = {
            "code": detected_language,
            "name": dict(settings.LANGUAGES).get(detected_language, detected_language),
            "current_name": dict(settings.LANGUAGES).get(current_language, current_language),
        }
    return {
        "site_settings": site,
        "current_profile": profile,
        "user_xp": user_xp,
        "unread_notifications": unread_notifications,
        "google_oauth_enabled": settings.GOOGLE_OAUTH_ENABLED,
        "google_site_verification": settings.GOOGLE_SITE_VERIFICATION,
        "seo_base_url": seo.base_url(),
        "seo_canonical": seo.canonical_from_request(request),
        "seo_og_image": seo.absolute_url(static("images/logo.png")),
        "seo_robots": seo.seo_robots_for_path(request.path),
        "seo_title": f"{site.site_name if site else 'Virus-Coding'} — Dasturlashni amalda o‘rganing",
        "seo_description": (
            site.meta_description if site and site.meta_description else
            "Virus-Coding — O‘zbekistonda Python, JavaScript, SQL va web dasturlashni amaliy testlar, coding vazifalar va sertifikatlar bilan o‘rganish platformasi."
        ),
        "seo_site_name": site.site_name if site else "Virus-Coding",
        "seo_locale": {"uz": "uz_UZ", "en": "en_US", "ru": "ru_RU"}.get(current_language, "uz_UZ"),
        "seo_alternates": alternates,
        "seo_json_ld": seo.default_json_ld(),
        "site_report_uuid": SITE_REPORT_UUID,
        "active_announcements": _safe_announcements(request),
        "available_languages": settings.LANGUAGES,
        "current_language": current_language,
        "language_suggestion": language_suggestion,
        "user_theme": theme,
        "csp_nonce": getattr(request, "csp_nonce", ""),
        "asset_version": settings.ASSET_VERSION,
    }
