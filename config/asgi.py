from __future__ import annotations

import asyncio
import os
import time

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

django_asgi_app = get_asgi_application()

from channels.auth import AuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402

from apps.chat.routing import websocket_urlpatterns  # noqa: E402
from apps.presence.routing import websocket_urlpatterns as presence_ws  # noqa: E402

websocket_urlpatterns = websocket_urlpatterns + presence_ws


async def _keepalive_loop():
    from apps.core.cache_warm import warm_public_caches
    from apps.monitoring.health import check_redis, fresh_snapshot

    # Caches persist in Redis across restarts. The first background refresh
    # runs after 40 minutes, not at startup, so a restart does not flood the
    # remote database while people are opening pages.
    last_warm = time.monotonic()
    while True:
        try:
            await asyncio.to_thread(fresh_snapshot)
            await asyncio.to_thread(check_redis)
        except Exception:
            pass
        if time.monotonic() - last_warm >= 2400:
            def _warm_thread():
                from django.db import connections

                try:
                    warm_public_caches()
                finally:
                    connections.close_all()

            try:
                await asyncio.to_thread(_warm_thread)
            except Exception:
                pass
            last_warm = time.monotonic()
        await asyncio.sleep(45)


async def lifespan(scope, receive, send):
    """Start a low-volume DB keepalive and support clean ASGI shutdown.

    The pooled psycopg connections are shared with request threads. The health
    function itself serializes only the network portion of each check.
    """
    await receive()
    try:
        from apps.presence.services import reset_presence_state

        await asyncio.to_thread(reset_presence_state)
    except Exception:
        # Presence TTL still clears stale keys even if Redis is unavailable.
        pass
    task = asyncio.create_task(_keepalive_loop())
    await send({"type": "lifespan.startup.complete"})
    while True:
        message = await receive()
        if message["type"] == "lifespan.shutdown":
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await send({"type": "lifespan.shutdown.complete"})
            return


application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(
            AuthMiddlewareStack(URLRouter(websocket_urlpatterns))
        ),
        "lifespan": lifespan,
    }
)
