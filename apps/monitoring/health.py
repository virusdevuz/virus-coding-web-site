"""Strict database and service health checks.

Design goals:
* never block HTTP requests behind a slow network check held under a lock;
* fail closed: if either mandatory database is unavailable, every dynamic page
  returns HTTP 503;
* auto-recover on the next successful check;
* never expose credentials or raw connection strings.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

from django.conf import settings
from django.db import connections
from django.db.utils import DatabaseError, OperationalError

logger = logging.getLogger("apps.monitoring.health")

_LOCK = threading.RLock()
_SNAPSHOT: dict = {
    "monotonic": 0.0,
    "checked_at": None,
    "databases": {"default": "unknown", "auth": "unknown"},
    "required_ok": False,
    "error_codes": {},
    "checking": False,
}
_LAST_STATE: bool | None = None

DB_LABELS = {"default": "main", "auth": "auth"}


def _check_alias(alias: str) -> tuple[bool, str | None]:
    connection = connections[alias]
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True, None
    except (DatabaseError, OperationalError, OSError, Exception) as exc:  # noqa: BLE001
        code = getattr(exc, "code", None) or type(exc).__name__
        # Never log or return connection strings, passwords, or SQL statements.
        logger.error("Database health check failed for %s: %s", alias, type(exc).__name__)
        return False, str(code)[:80]
    finally:
        # Background health threads do not have a Django request lifecycle.
        # Always return the pooled connection, otherwise ten checks exhaust
        # the pool and every subsequent request fails with PoolTimeout.
        # Tests use a single transactional connection; closing it mid-test
        # would break the surrounding TestCase transaction.
        if not getattr(settings, "RUNNING_TESTS", False) and not connection.in_atomic_block:
            try:
                connection.close()
            except Exception:  # noqa: BLE001
                pass


def _run_checks() -> dict:
    global _LAST_STATE
    statuses: dict[str, str] = {}
    errors: dict[str, str] = {}
    try:
        for alias in ("default", "auth"):
            ok, error_code = _check_alias(alias)
            statuses[alias] = "up" if ok else "down"
            if error_code:
                errors[alias] = error_code
        required_ok = all(status == "up" for status in statuses.values())
        state = {
            "monotonic": time.monotonic(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "databases": statuses,
            "required_ok": required_ok,
            "error_codes": errors,
            "checking": False,
        }
        with _LOCK:
            _SNAPSHOT.clear()
            _SNAPSHOT.update(state)
            if _LAST_STATE is not None and _LAST_STATE != required_ok:
                if required_ok:
                    logger.warning("Databases recovered. Strict mode restored.")
                else:
                    logger.error("One or more required databases are unavailable; maintenance mode.")
            _LAST_STATE = required_ok
        return dict(state)
    finally:
        with _LOCK:
            _SNAPSHOT["checking"] = False


def check_databases(force: bool = False) -> dict:
    """Return the current sanitized snapshot without serializing concurrent checks."""
    interval = max(1, int(getattr(settings, "DATABASE_HEALTH_CHECK_INTERVAL", 10)))
    now = time.monotonic()
    with _LOCK:
        if not force and _SNAPSHOT["monotonic"] and now - _SNAPSHOT["monotonic"] < interval:
            return dict(_SNAPSHOT)
        if _SNAPSHOT.get("checking"):
            return dict(_SNAPSHOT)
        _SNAPSHOT["checking"] = True
    return _run_checks()


def cached_snapshot() -> dict:
    """Return the last snapshot and refresh it without blocking the request.

    A stale snapshot is refreshed in a daemon thread. Requests read the last
    known state immediately, so a cold cloud database check can never freeze a
    page load.
    """
    interval = max(1, int(getattr(settings, "DATABASE_HEALTH_CHECK_INTERVAL", 10)))
    now = time.monotonic()
    with _LOCK:
        if _SNAPSHOT["monotonic"] and now - _SNAPSHOT["monotonic"] < interval:
            return dict(_SNAPSHOT)
        if _SNAPSHOT.get("checking"):
            return dict(_SNAPSHOT)
        _SNAPSHOT["checking"] = True
    threading.Thread(target=_run_checks, name="db-health-refresh", daemon=True).start()
    return dict(_SNAPSHOT)


def fresh_snapshot() -> dict:
    return check_databases(force=True)


def check_redis() -> str:
    try:
        import redis

        client = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2)
        return "up" if client.ping() else "down"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis health check failed: %s", type(exc).__name__)
        return "down"


def public_health(force: bool = True) -> dict:
    snapshot = fresh_snapshot() if force else cached_snapshot()
    return {
        "service": "Virus-Coding",
        "status": "operational" if snapshot["required_ok"] else "unavailable",
        "checked_at": snapshot["checked_at"],
        "databases": {
            DB_LABELS[alias]: ("up" if state == "up" else "down")
            for alias, state in snapshot["databases"].items()
        },
        "redis": check_redis(),
    }
