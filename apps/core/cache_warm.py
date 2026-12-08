from __future__ import annotations

import logging

from django.conf import settings
from django.utils import translation

logger = logging.getLogger("apps.core.cache")


def warm_public_caches() -> None:
    """Refresh slow public page caches without blocking user requests.

    The app runs against remote cloud databases, so a cold page can spend
    several seconds in network round-trips. Rebuilding the cache in the ASGI
    keepalive thread keeps the serving copy warm while the old copy remains
    available to visitors.
    """
    from apps.core.views import _courses_payload, _home_payload
    from apps.games.views import _games_payload
    from apps.leaderboard.services import build_leaderboard

    for code, _label in settings.LANGUAGES:
        try:
            with translation.override(code):
                _home_payload(code, force=True)
                _games_payload("", code, force=True)
                _courses_payload(code, "", "", "", force=True)
                build_leaderboard("global", "all", limit=50, force=True)
                build_leaderboard("global", "all", limit=5, force=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Public cache warm failed for %s: %s", code, type(exc).__name__)
