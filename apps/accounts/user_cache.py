from __future__ import annotations

from django.core.cache import cache

CACHE_PREFIX = "auth-user"
CACHE_TTL = 1800


def user_cache_key(user_id) -> str:
    return f"{CACHE_PREFIX}:{user_id}"


def get_cached_user(user_id):
    if not user_id:
        return None
    try:
        return cache.get(user_cache_key(user_id))
    except Exception:  # noqa: BLE001
        return None


def set_cached_user(user) -> None:
    if not user or not getattr(user, "pk", None):
        return
    try:
        cache.set(user_cache_key(user.pk), user, CACHE_TTL)
    except Exception:  # noqa: BLE001
        pass


def invalidate_user_cache(user_id) -> None:
    if not user_id:
        return
    try:
        cache.delete(user_cache_key(user_id))
    except Exception:  # noqa: BLE001
        pass
