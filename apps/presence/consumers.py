from __future__ import annotations

import asyncio
import json
import logging
import time
from urllib.parse import parse_qs

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .services import (
    connect as connect_presence,
    disconnect as disconnect_presence,
    guest_presence_id,
    heartbeat as heartbeat_presence,
    normalize_guest_id,
    snapshot as presence_snapshot,
    user_presence_id,
)

logger = logging.getLogger("apps.presence.consumers")
ADMIN_GROUP = "presence_admin"


async def notify_admin_presence() -> None:
    try:
        from channels.layers import get_channel_layer

        layer = get_channel_layer()
        if layer:
            await layer.group_send(ADMIN_GROUP, {"type": "presence.changed"})
    except Exception as exc:  # noqa: BLE001
        logger.debug("Presence admin broadcast skipped: %s", type(exc).__name__)


@database_sync_to_async
def _registered_metadata(user_id):
    try:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        user = (
            User.objects.using("auth")
            .select_related("profile")
            .filter(pk=user_id, is_active=True)
            .first()
        )
        if not user:
            return None
        return {
            "username": user.username,
            "display_name": user.display_name,
            "avatar": user.avatar_url,
            "initials": user.initials,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("Presence user lookup failed: %s", type(exc).__name__)
        return None


def _guest_id_from_scope(scope) -> str:
    query = parse_qs((scope.get("query_string") or b"").decode("utf-8", "replace"))
    raw = (query.get("guest_id") or [""])[0]
    if raw:
        return normalize_guest_id(raw)
    session = scope.get("session")
    session_key = getattr(session, "session_key", None)
    if session_key:
        return normalize_guest_id(session_key)
    return normalize_guest_id(None)


class PresenceConsumer(AsyncJsonWebsocketConsumer):
    """One lightweight WebSocket per browser tab, deduplicated by presence id."""

    async def connect(self):
        self.presence_id = ""
        self.presence_kind = "guest"
        self.presence_metadata = {}
        self._presence_registered = False
        self._last_heartbeat = 0.0
        user = self.scope.get("user")
        if user and user.is_authenticated:
            metadata = await _registered_metadata(user.pk)
            if not metadata:
                await self.close(code=4401)
                return
            self.presence_kind = "user"
            self.presence_id = user_presence_id(user.pk)
        else:
            guest_id = _guest_id_from_scope(self.scope)
            self.presence_kind = "guest"
            self.presence_id = guest_presence_id(guest_id)
            metadata = {"short_id": guest_id[-4:]}
        try:
            normalized = await sync_to_async(
                connect_presence, thread_sensitive=False
            )(
                self.presence_id,
                self.presence_kind,
                metadata,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence connect failed: %s", type(exc).__name__)
            await self.close(code=1013)
            return
        if not normalized:
            await self.close(code=4401)
            return
        self.presence_metadata = normalized
        self._presence_registered = True
        await self.accept()
        await self.send_json({"event": "presence_ready"})
        await notify_admin_presence()

    async def disconnect(self, close_code):
        if not getattr(self, "_presence_registered", False) or not getattr(self, "presence_id", ""):
            return
        try:
            removed = await sync_to_async(
                disconnect_presence, thread_sensitive=False
            )(self.presence_id)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Presence disconnect skipped: %s", type(exc).__name__)
            return
        if removed:
            await notify_admin_presence()

    async def receive_json(self, content, **kwargs):
        if content.get("type") != "heartbeat":
            return
        now = time.monotonic()
        if now - self._last_heartbeat < 5:
            await self.send_json({"event": "pong"})
            return
        self._last_heartbeat = now
        try:
            normalized = await sync_to_async(
                heartbeat_presence, thread_sensitive=False
            )(
                self.presence_id,
                self.presence_kind,
                self.presence_metadata,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence heartbeat failed: %s", type(exc).__name__)
            await self.close(code=1013)
            return
        if not normalized:
            await self.close(code=4402)
            return
        self.presence_metadata = normalized
        await self.send_json({"event": "pong"})


class AdminPresenceConsumer(AsyncJsonWebsocketConsumer):
    """Staff-only WebSocket that pushes the online list to the control panel."""

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated or not getattr(user, "control_panel_access", False):
            await self.close(code=4403)
            return
        self.group_name = ADMIN_GROUP
        self._last_payload = ""
        self._periodic_task = None
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self._send_snapshot(force=True)
        self._periodic_task = asyncio.create_task(self._periodic())

    async def disconnect(self, close_code):
        if getattr(self, "group_name", None):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        task = getattr(self, "_periodic_task", None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "refresh":
            await self._send_snapshot(force=True)

    async def presence_changed(self, event):
        await self._send_snapshot(force=True)

    async def _send_snapshot(self, force: bool = False):
        try:
            data = await sync_to_async(
                presence_snapshot, thread_sensitive=False
            )()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Presence snapshot failed: %s", type(exc).__name__)
            return
        payload = json.dumps(data, ensure_ascii=False, sort_keys=True)
        if not force and payload == self._last_payload:
            return
        self._last_payload = payload
        await self.send_json({"event": "presence", "data": data})

    async def _periodic(self):
        try:
            while True:
                await asyncio.sleep(5)
                await self._send_snapshot()
        except asyncio.CancelledError:
            return
