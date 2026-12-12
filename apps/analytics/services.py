from __future__ import annotations

import hashlib
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from .models import AnalyticsEvent


def _session_hash(session_key: str | None) -> str:
    if not session_key:
        return ""
    return hashlib.sha256(f"analytics:{session_key}".encode("utf-8")).hexdigest()[:48]


def track_event(request, kind: str, *, path: str | None = None, metadata: dict | None = None):
    """Persist a bounded event without storing IP/user-agent/raw search text."""
    if kind not in dict(AnalyticsEvent.Kind.choices):
        return None
    session = getattr(request, "session", None)
    session_key = getattr(session, "session_key", None)
    try:
        if session and not session_key:
            session.save()
            session_key = session.session_key
    except Exception:  # noqa: BLE001
        session_key = None
    user = getattr(request, "user", None)
    payload = {}
    for key, value in (metadata or {}).items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            payload[str(key)[:40]] = value if not isinstance(value, str) else value[:160]
    return AnalyticsEvent.objects.create(
        user_uuid=getattr(user, "uuid", None) if getattr(user, "is_authenticated", False) else None,
        session_hash=_session_hash(session_key),
        kind=kind,
        path=(path if path is not None else getattr(request, "path", ""))[:500],
        metadata=payload,
    )


def pwa_summary(days: int = 30) -> dict:
    since = timezone.now() - timedelta(days=days)
    rows = (
        AnalyticsEvent.objects.filter(created_at__gte=since, kind__startswith="pwa_")
        .values("kind")
        .annotate(total=Count("id"))
    )
    counts = {row["kind"]: row["total"] for row in rows}
    prompt = counts.get(AnalyticsEvent.Kind.PWA_PROMPT, 0)
    installed = counts.get(AnalyticsEvent.Kind.PWA_INSTALLED, 0)
    return {
        "prompt": prompt,
        "installed": installed,
        "dismissed": counts.get(AnalyticsEvent.Kind.PWA_DISMISSED, 0),
        "conversion": round(installed * 100 / prompt) if prompt else 0,
    }


def event_summary(days: int = 30) -> dict:
    since = timezone.now() - timedelta(days=days)
    events = AnalyticsEvent.objects.filter(created_at__gte=since)
    searches = events.filter(kind=AnalyticsEvent.Kind.SEARCH)
    return {
        "total_events": events.count(),
        "searches": searches.count(),
        "zero_result_searches": searches.filter(metadata__results=0).count(),
        "pwa": pwa_summary(days),
    }
