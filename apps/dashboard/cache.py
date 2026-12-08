from __future__ import annotations

from django.conf import settings
from django.core.cache import cache

CACHE_PREFIX = "dashboard-context"


def dashboard_cache_key(user_uuid, language_code: str) -> str:
    return f"{CACHE_PREFIX}:{user_uuid}:{language_code}"


def invalidate_dashboard_cache(user_uuid) -> None:
    if not user_uuid:
        return
    try:
        cache.delete_many(
            [
                dashboard_cache_key(user_uuid, code)
                for code, _label in settings.LANGUAGES
            ]
        )
    except Exception:  # noqa: BLE001
        pass
