from __future__ import annotations

from django.conf import settings
from django.utils import translation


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
        "available_languages": settings.LANGUAGES,
        "current_language": current_language,
        "language_suggestion": language_suggestion,
        "user_theme": theme,
        "csp_nonce": getattr(request, "csp_nonce", ""),
        "asset_version": settings.ASSET_VERSION,
    }
