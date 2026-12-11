from __future__ import annotations

import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone as datetime_timezone
from threading import RLock

from django.conf import settings

logger = logging.getLogger("apps.presence")

PRESENCE_TTL_SECONDS = 30
PRESENCE_META_TTL_SECONDS = 45
PRESENCE_REVOKE_TTL_SECONDS = 120
PRESENCE_LIST_LIMIT = 50
ACTIVE_KEY = "presence:active"
META_PREFIX = "presence:meta:"
TABS_PREFIX = "presence:tabs:"
REVOKED_PREFIX = "presence:revoked:"
UNIQUE_PREFIX = "presence:unique:"
PEAK_PREFIX = "presence:peak:"
RESET_LOCK_KEY = "presence:reset-lock"
DAILY_STATS_TTL_SECONDS = 172800
GUEST_ID_RE = re.compile(r"^[a-f0-9]{16,64}$")
AVATAR_RE = re.compile(r"^(https?://|/)[^\s\"'<>]{1,490}$")


def _day(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=datetime_timezone.utc).strftime("%Y-%m-%d")


def _clock(now: float | None = None) -> float:
    return time.time() if now is None else now


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=datetime_timezone.utc).isoformat()


def _text(value, limit: int = 120) -> str:
    return " ".join(str(value or "").split())[:limit]


def _avatar(value) -> str:
    value = str(value or "").strip()
    return value if AVATAR_RE.match(value) else ""


def _initials(name: str, fallback: str = "?") -> str:
    parts = [part for part in _text(name, 80).split() if part]
    if parts:
        return "".join(part[0].upper() for part in parts[:2])
    return _text(fallback, 2).upper() or "?"


def normalize_guest_id(value: str | None) -> str:
    candidate = (value or "").strip().lower()
    if GUEST_ID_RE.fullmatch(candidate):
        return candidate
    return uuid.uuid4().hex


def user_presence_id(user_uuid) -> str:
    return f"user:{user_uuid}"


def guest_presence_id(guest_id: str) -> str:
    return f"guest:{guest_id}"


def _metadata(kind: str, data: dict, now: float) -> dict:
    kind = "user" if kind == "user" else "guest"
    username = _text(data.get("username"), 80)
    display_name = _text(data.get("display_name"), 100)
    avatar = _avatar(data.get("avatar"))
    short_id = _text(data.get("short_id"), 12)
    if kind == "guest":
        username = ""
        display_name = ""
        initials = "M"
    else:
        display_name = display_name or username or "User"
        initials = _text(data.get("initials"), 3) or _initials(display_name, username)
    return {
        "kind": kind,
        "username": username,
        "display_name": display_name,
        "avatar": avatar,
        "short_id": short_id,
        "initials": initials,
        "online_since": _text(data.get("online_since"), 40) or _iso(now),
    }


def _snapshot_from_entries(
    entries: list[tuple[str, dict, float]],
    now: float,
    *,
    unique_today: int = 0,
    peak_today: int = 0,
    available: bool = True,
) -> dict:
    participants = []
    for presence_id, meta, last_seen in entries:
        if not isinstance(meta, dict):
            continue
        kind = "user" if meta.get("kind") == "user" else "guest"
        participants.append(
            {
                "id": presence_id,
                "kind": kind,
                "username": _text(meta.get("username"), 80),
                "display_name": _text(meta.get("display_name"), 100),
                "avatar": _avatar(meta.get("avatar")),
                "short_id": _text(meta.get("short_id"), 12),
                "initials": _text(meta.get("initials"), 3) or "?",
                "online_since": _text(meta.get("online_since"), 40),
                "last_seen": _iso(last_seen),
            }
        )
    participants.sort(
        key=lambda item: (
            0 if item["kind"] == "user" else 1,
            (item["display_name"] or item["username"]).lower(),
        )
    )
    registered = sum(1 for item in participants if item["kind"] == "user")
    return {
        "available": available,
        "total": len(participants),
        "registered": registered,
        "guests": len(participants) - registered,
        "unique_today": unique_today,
        "peak_today": peak_today,
        "users": participants[:PRESENCE_LIST_LIMIT],
        "updated_at": _iso(now),
    }


def empty_snapshot(available: bool = True, now: float | None = None) -> dict:
    return {
        "available": available,
        "total": 0 if available else None,
        "registered": 0 if available else None,
        "guests": 0 if available else None,
        "unique_today": 0 if available else None,
        "peak_today": 0 if available else None,
        "users": [],
        "updated_at": _iso(_clock(now)),
    }


def unavailable_snapshot(now: float | None = None) -> dict:
    return empty_snapshot(available=False, now=now)


class _MemoryBackend:
    """Process-local presence store used by tests and explicit memory mode."""

    def __init__(self) -> None:
        self._entries: dict[str, dict] = {}
        self._revoked: dict[str, float] = {}
        self._unique: dict[str, set[str]] = {}
        self._peak: dict[str, int] = {}
        self._lock = RLock()

    def _is_revoked(self, presence_id: str, now: float) -> bool:
        expiry = self._revoked.get(presence_id)
        if expiry and expiry > now:
            return True
        if expiry:
            self._revoked.pop(presence_id, None)
        return False

    def connect(self, presence_id: str, kind: str, meta: dict, now: float | None = None):
        now = _clock(now)
        with self._lock:
            if self._is_revoked(presence_id, now):
                return None
            meta = _metadata(kind, meta, now)
            entry = self._entries.get(presence_id)
            if entry:
                entry["tabs"] += 1
                entry["expires"] = now + PRESENCE_TTL_SECONDS
                entry["meta"] = meta
            else:
                self._entries[presence_id] = {
                    "tabs": 1,
                    "expires": now + PRESENCE_TTL_SECONDS,
                    "meta": meta,
                }
            day = _day(now)
            self._unique.setdefault(day, set()).add(presence_id)
            self._peak[day] = max(self._peak.get(day, 0), len(self._entries))
            return dict(meta)

    def heartbeat(self, presence_id: str, kind: str, meta: dict, now: float | None = None):
        now = _clock(now)
        with self._lock:
            if self._is_revoked(presence_id, now):
                return None
            entry = self._entries.get(presence_id)
            if entry:
                entry["expires"] = now + PRESENCE_TTL_SECONDS
                if entry["tabs"] < 1:
                    entry["tabs"] = 1
                return dict(entry["meta"])
            meta = _metadata(kind, meta, now)
            self._entries[presence_id] = {
                "tabs": 1,
                "expires": now + PRESENCE_TTL_SECONDS,
                "meta": meta,
            }
            day = _day(now)
            self._unique.setdefault(day, set()).add(presence_id)
            self._peak[day] = max(self._peak.get(day, 0), len(self._entries))
            return dict(meta)

    def disconnect(self, presence_id: str, now: float | None = None) -> bool:
        now = _clock(now)
        with self._lock:
            entry = self._entries.get(presence_id)
            if not entry:
                return False
            entry["tabs"] -= 1
            if entry["tabs"] > 0:
                return False
            self._entries.pop(presence_id, None)
            return True

    def forget(self, presence_id: str, now: float | None = None) -> bool:
        now = _clock(now)
        with self._lock:
            removed = self._entries.pop(presence_id, None) is not None
            self._revoked[presence_id] = now + PRESENCE_REVOKE_TTL_SECONDS
            return removed

    def snapshot(self, now: float | None = None) -> dict:
        now = _clock(now)
        with self._lock:
            expired = [
                presence_id
                for presence_id, entry in self._entries.items()
                if entry["expires"] <= now
            ]
            for presence_id in expired:
                self._entries.pop(presence_id, None)
            day = _day(now)
            self._unique.setdefault(day, set()).update(self._entries.keys())
            self._peak[day] = max(self._peak.get(day, 0), len(self._entries))
            entries = [
                (
                    presence_id,
                    dict(entry["meta"]),
                    entry["expires"] - PRESENCE_TTL_SECONDS,
                )
                for presence_id, entry in self._entries.items()
            ]
            unique_today = len(self._unique.get(day, set()))
            peak_today = self._peak.get(day, 0)
        return _snapshot_from_entries(
            entries,
            now,
            unique_today=unique_today,
            peak_today=peak_today,
        )

    def reset(self, clear_daily: bool = True) -> bool:
        with self._lock:
            self._entries.clear()
            self._revoked.clear()
            if clear_daily:
                self._unique.clear()
                self._peak.clear()
        return True


class _RedisBackend:
    """Redis-backed presence store shared by all ASGI workers."""

    def __init__(self) -> None:
        self._client = None
        self._lock = RLock()

    @property
    def client(self):
        if self._client is None:
            with self._lock:
                if self._client is None:
                    import redis

                    self._client = redis.Redis.from_url(
                        settings.REDIS_URL,
                        decode_responses=True,
                        socket_timeout=2,
                        socket_connect_timeout=2,
                    )
        return self._client

    @staticmethod
    def _meta_key(presence_id: str) -> str:
        return f"{META_PREFIX}{presence_id}"

    @staticmethod
    def _tabs_key(presence_id: str) -> str:
        return f"{TABS_PREFIX}{presence_id}"

    @staticmethod
    def _revoked_key(presence_id: str) -> str:
        return f"{REVOKED_PREFIX}{presence_id}"

    @staticmethod
    def _unique_key(day: str) -> str:
        return f"{UNIQUE_PREFIX}{day}"

    @staticmethod
    def _peak_key(day: str) -> str:
        return f"{PEAK_PREFIX}{day}"

    def _mark_daily(self, presence_id: str, day: str) -> None:
        pipe = self.client.pipeline()
        pipe.sadd(self._unique_key(day), presence_id)
        pipe.expire(self._unique_key(day), DAILY_STATS_TTL_SECONDS)
        pipe.execute()
        try:
            current = int(self.client.zcard(ACTIVE_KEY))
            peak = int(self.client.get(self._peak_key(day)) or 0)
            if current > peak:
                self.client.set(
                    self._peak_key(day),
                    current,
                    ex=DAILY_STATS_TTL_SECONDS,
                )
        except Exception:  # noqa: BLE001
            pass

    def _is_revoked(self, presence_id: str) -> bool:
        try:
            return bool(self.client.exists(self._revoked_key(presence_id)))
        except Exception:  # noqa: BLE001
            return False

    def connect(self, presence_id: str, kind: str, meta: dict, now: float | None = None):
        now = _clock(now)
        if self._is_revoked(presence_id):
            return None
        meta = _metadata(kind, meta, now)
        day = _day(now)
        try:
            pipe = self.client.pipeline()
            pipe.incr(self._tabs_key(presence_id))
            pipe.expire(self._tabs_key(presence_id), PRESENCE_META_TTL_SECONDS)
            pipe.zadd(ACTIVE_KEY, {presence_id: now + PRESENCE_TTL_SECONDS})
            pipe.setex(
                self._meta_key(presence_id),
                PRESENCE_META_TTL_SECONDS,
                json.dumps(meta, ensure_ascii=False),
            )
            pipe.execute()
            self._mark_daily(presence_id, day)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence connect failed: %s", type(exc).__name__)
            return None
        return dict(meta)

    def heartbeat(self, presence_id: str, kind: str, meta: dict, now: float | None = None):
        now = _clock(now)
        if self._is_revoked(presence_id):
            return None
        meta = _metadata(kind, meta, now)
        day = _day(now)
        try:
            pipe = self.client.pipeline()
            pipe.zadd(ACTIVE_KEY, {presence_id: now + PRESENCE_TTL_SECONDS})
            pipe.expire(self._meta_key(presence_id), PRESENCE_META_TTL_SECONDS)
            pipe.expire(self._tabs_key(presence_id), PRESENCE_META_TTL_SECONDS)
            pipe.set(
                self._tabs_key(presence_id),
                1,
                ex=PRESENCE_META_TTL_SECONDS,
                nx=True,
            )
            pipe.set(
                self._meta_key(presence_id),
                json.dumps(meta, ensure_ascii=False),
                ex=PRESENCE_META_TTL_SECONDS,
                nx=True,
            )
            pipe.sadd(self._unique_key(day), presence_id)
            pipe.expire(self._unique_key(day), DAILY_STATS_TTL_SECONDS)
            pipe.execute()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence heartbeat failed: %s", type(exc).__name__)
            return None
        return dict(meta)

    def disconnect(self, presence_id: str, now: float | None = None) -> bool:
        script = """
        local count = redis.call('DECR', KEYS[1])
        if count <= 0 then
            redis.call('DEL', KEYS[1])
            redis.call('ZREM', KEYS[2], ARGV[1])
            redis.call('DEL', KEYS[3])
            return 1
        end
        redis.call('PEXPIRE', KEYS[1], ARGV[2])
        return 0
        """
        try:
            result = self.client.eval(
                script,
                3,
                self._tabs_key(presence_id),
                ACTIVE_KEY,
                self._meta_key(presence_id),
                presence_id,
                PRESENCE_META_TTL_SECONDS * 1000,
            )
            return bool(result)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence disconnect failed: %s", type(exc).__name__)
            return False

    def forget(self, presence_id: str, now: float | None = None) -> bool:
        try:
            pipe = self.client.pipeline()
            pipe.zrem(ACTIVE_KEY, presence_id)
            pipe.delete(self._meta_key(presence_id), self._tabs_key(presence_id))
            pipe.set(
                self._revoked_key(presence_id),
                "1",
                ex=PRESENCE_REVOKE_TTL_SECONDS,
            )
            result = pipe.execute()
            return bool(result[0])
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence forget failed: %s", type(exc).__name__)
            return False

    def snapshot(self, now: float | None = None) -> dict:
        now = _clock(now)
        day = _day(now)
        try:
            expired = self.client.zrangebyscore(
                ACTIVE_KEY, "-inf", now, start=0, num=1000
            )
            if expired:
                pipe = self.client.pipeline()
                pipe.zrem(ACTIVE_KEY, *expired)
                pipe.delete(*(self._meta_key(pid) for pid in expired))
                pipe.delete(*(self._tabs_key(pid) for pid in expired))
                pipe.execute()
            members = self.client.zrangebyscore(
                ACTIVE_KEY, now, "+inf", withscores=True
            )
            unique_today = int(self.client.scard(self._unique_key(day)))
            peak_today = int(self.client.get(self._peak_key(day)) or 0)
            if not members:
                return _snapshot_from_entries(
                    [],
                    now,
                    unique_today=unique_today,
                    peak_today=peak_today,
                )
            presence_ids = [presence_id for presence_id, _score in members]
            metas = self.client.mget(
                *(self._meta_key(pid) for pid in presence_ids)
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence snapshot failed: %s", type(exc).__name__)
            return unavailable_snapshot(now)
        entries: list[tuple[str, dict, float]] = []
        missing: list[str] = []
        for (presence_id, score), raw in zip(members, metas):
            if not raw:
                missing.append(presence_id)
                continue
            try:
                meta = json.loads(raw)
            except (TypeError, ValueError):
                missing.append(presence_id)
                continue
            if isinstance(meta, dict):
                entries.append(
                    (presence_id, meta, float(score) - PRESENCE_TTL_SECONDS)
                )
            else:
                missing.append(presence_id)
        if missing:
            try:
                self.client.zrem(ACTIVE_KEY, *missing)
            except Exception:  # noqa: BLE001
                pass
        return _snapshot_from_entries(
            entries,
            now,
            unique_today=unique_today,
            peak_today=peak_today,
        )

    def reset(self, clear_daily: bool = True) -> bool:
        token = uuid.uuid4().hex
        try:
            if not self.client.set(RESET_LOCK_KEY, token, nx=True, ex=10):
                return False
            patterns = [
                ACTIVE_KEY,
                f"{META_PREFIX}*",
                f"{TABS_PREFIX}*",
                f"{REVOKED_PREFIX}*",
            ]
            if clear_daily:
                patterns.extend([f"{UNIQUE_PREFIX}*", f"{PEAK_PREFIX}*"])
            try:
                for pattern in patterns:
                    cursor = 0
                    while True:
                        cursor, keys = self.client.scan(
                            cursor=cursor, match=pattern, count=500
                        )
                        keys = [key for key in keys if key != RESET_LOCK_KEY]
                        if keys:
                            self.client.unlink(*keys)
                        if cursor == 0:
                            break
                return True
            finally:
                self.client.delete(RESET_LOCK_KEY)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence reset failed: %s", type(exc).__name__)
            return False


_backend = None
_backend_lock = RLock()


def get_backend():
    global _backend
    if _backend is not None:
        configured = str(getattr(settings, "PRESENCE_BACKEND", "auto")).lower()
        cache_backend = (
            settings.CACHES.get("default", {}).get("BACKEND", "") or ""
        ).lower()
        if configured == "memory" and not isinstance(_backend, _MemoryBackend):
            _backend = _MemoryBackend()
        elif "locmem" in cache_backend and not isinstance(_backend, _MemoryBackend):
            _backend = _MemoryBackend()
        return _backend
    with _backend_lock:
        if _backend is not None:
            return _backend
        configured = str(getattr(settings, "PRESENCE_BACKEND", "auto")).lower()
        cache_backend = (
            settings.CACHES.get("default", {}).get("BACKEND", "") or ""
        ).lower()
        use_memory = configured == "memory" or (
            configured == "auto" and "locmem" in cache_backend
        )
        _backend = _MemoryBackend() if use_memory else _RedisBackend()
    return _backend


def connect(presence_id: str, kind: str, metadata: dict, now: float | None = None):
    return get_backend().connect(presence_id, kind, metadata, now)


def heartbeat(presence_id: str, kind: str, metadata: dict, now: float | None = None):
    return get_backend().heartbeat(presence_id, kind, metadata, now)


def disconnect(presence_id: str, now: float | None = None) -> bool:
    return get_backend().disconnect(presence_id, now)


def snapshot(now: float | None = None) -> dict:
    return get_backend().snapshot(now)


def forget(presence_id: str, now: float | None = None) -> bool:
    return get_backend().forget(presence_id, now)


def forget_user(user_uuid) -> bool:
    return forget(user_presence_id(user_uuid))


def reset_presence_state(clear_daily: bool = True) -> bool:
    return get_backend().reset(clear_daily=clear_daily)
