"""Redis cache backend with a process-local fallback when Redis is unavailable."""
from __future__ import annotations

from django.core.cache.backends.base import DEFAULT_TIMEOUT
from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache


class RedisFallbackCache(RedisCache):
    """Keep public pages working if Redis temporarily goes down.

    Redis remains the primary shared cache. When a cache operation raises a
    connection/runtime error, the same operation is served from a small
    process-local ``LocMemCache`` instead of bubbling the failure into views.
    Shared state such as presence/chat still requires Redis; only cache reads
    and writes degrade gracefully.
    """

    def __init__(self, server, params):
        super().__init__(server, params)
        self._fallback = LocMemCache(
            "redis-fallback",
            {
                "TIMEOUT": params.get("TIMEOUT", 300),
                "KEY_PREFIX": params.get("KEY_PREFIX", ""),
                "VERSION": params.get("VERSION", 1),
                "OPTIONS": {"MAX_ENTRIES": 10000, "CULL_FREQUENCY": 3},
            },
        )

    def add(self, key, value, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().add(key, value, timeout, version)
        except Exception:  # noqa: BLE001
            return self._fallback.add(key, value, timeout, version)

    def get(self, key, default=None, version=None):
        try:
            return super().get(key, default, version)
        except Exception:  # noqa: BLE001
            return self._fallback.get(key, default, version)

    def set(self, key, value, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().set(key, value, timeout, version)
        except Exception:  # noqa: BLE001
            return self._fallback.set(key, value, timeout, version)

    def touch(self, key, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().touch(key, timeout, version)
        except Exception:  # noqa: BLE001
            return self._fallback.touch(key, timeout, version)

    def delete(self, key, version=None):
        try:
            return super().delete(key, version)
        except Exception:  # noqa: BLE001
            return self._fallback.delete(key, version)

    def get_many(self, keys, version=None):
        try:
            return super().get_many(keys, version)
        except Exception:  # noqa: BLE001
            return self._fallback.get_many(keys, version)

    def set_many(self, data, timeout=DEFAULT_TIMEOUT, version=None):
        try:
            return super().set_many(data, timeout, version)
        except Exception:  # noqa: BLE001
            return self._fallback.set_many(data, timeout, version)

    def delete_many(self, keys, version=None):
        try:
            return super().delete_many(keys, version)
        except Exception:  # noqa: BLE001
            return self._fallback.delete_many(keys, version)

    def clear(self):
        try:
            super().clear()
        except Exception:  # noqa: BLE001
            pass
        return self._fallback.clear()

    def has_key(self, key, version=None):
        try:
            return super().has_key(key, version)
        except Exception:  # noqa: BLE001
            return self._fallback.has_key(key, version)

    def incr(self, key, delta=1, version=None):
        try:
            return super().incr(key, delta, version)
        except Exception:  # noqa: BLE001
            return self._fallback.incr(key, delta, version)

    def decr(self, key, delta=1, version=None):
        try:
            return super().decr(key, delta, version)
        except Exception:  # noqa: BLE001
            return self._fallback.decr(key, delta, version)

    def incr_version(self, key, delta=1, version=None):
        try:
            return super().incr_version(key, delta, version)
        except Exception:  # noqa: BLE001
            return self._fallback.incr_version(key, delta, version)

    def decr_version(self, key, delta=1, version=None):
        try:
            return super().decr_version(key, delta, version)
        except Exception:  # noqa: BLE001
            return self._fallback.decr_version(key, delta, version)

    def close(self, **kwargs):
        try:
            super().close(**kwargs)
        except Exception:  # noqa: BLE001
            pass
