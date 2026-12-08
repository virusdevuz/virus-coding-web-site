from __future__ import annotations

import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone

from apps.monitoring.health import cached_snapshot

from .models import Message
from .services import (
    ChatError,
    can_access_room,
    mark_read,
    message_payload,
    room_for_slug,
    send_message,
    toggle_reaction,
)

logger = logging.getLogger("apps.chat.consumers")
User = get_user_model()


@database_sync_to_async
def _resolve_user(scope):
    try:
        user = scope.get("user")
        if not user or not user.is_authenticated:
            return None
        return User.objects.using("auth").get(pk=user.pk)
    except Exception:  # noqa: BLE001
        return None


@database_sync_to_async
def _resolve_room(slug, user):
    room = room_for_slug(slug)
    if not room or not can_access_room(user, room):
        return None
    return room


@database_sync_to_async
def _db_health_ok():
    try:
        return bool(cached_snapshot()["required_ok"])
    except Exception:  # noqa: BLE001
        return False


@database_sync_to_async
def _send_db(user, room, content, message_type, code_language, reply_to_id):
    reply_to = None
    if reply_to_id:
        reply_to = Message.objects.filter(pk=reply_to_id, room=room).first()
    message = send_message(
        user,
        room,
        content,
        reply_to=reply_to,
        message_type=message_type,
        code_language=code_language,
    )
    return message_payload(message, viewer_uuid=None)


@database_sync_to_async
def _react_db(user, message_id, emoji):
    message = Message.objects.filter(pk=message_id).first()
    if not message:
        raise ChatError("Xabar topilmadi.")
    if not can_access_room(user, message.room):
        raise ChatError("Ruxsat yo‘q.")
    return message.room_id, toggle_reaction(user, message, emoji)


@database_sync_to_async
def _mark_read_db(user, room):
    mark_read(user, room)


@database_sync_to_async
def _set_online(user_uuid):
    try:
        cache.set(f"online:{user_uuid}", timezone.now().isoformat(), timeout=90)
    except Exception:  # noqa: BLE001
        pass


@database_sync_to_async
def _clear_online(user_uuid):
    try:
        cache.delete(f"online:{user_uuid}")
    except Exception:  # noqa: BLE001
        pass


class ChatConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.user = await _resolve_user(self.scope)
        if not self.user:
            await self.close(code=4401)
            return
        self.room = await _resolve_room(self.scope["url_route"]["kwargs"]["room_slug"], self.user)
        if not self.room:
            await self.close(code=4403)
            return
        self.group_name = f"chat_{self.room.pk}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await _set_online(self.user.uuid)
        await self.send_json(
            {
                "event": "connected",
                "user": str(self.user.uuid),
                "room": str(self.room.pk),
            }
        )

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if getattr(self, "user", None):
            await _clear_online(self.user.uuid)

    async def receive_json(self, content, **kwargs):
        if not await _db_health_ok():
            await self.send_json(
                {"event": "error", "code": "database_unavailable", "message": "Ma’lumotlar bazasi vaqtincha mavjud emas."}
            )
            await self.close(code=1013)
            return
        event_type = content.get("type")
        try:
            if event_type == "typing":
                await self.channel_layer.group_send(
                    self.group_name,
                    {
                        "type": "chat.typing",
                        "user_id": str(self.user.uuid),
                        "username": self.user.username,
                        "is_typing": bool(content.get("is_typing")),
                    },
                )
                return
            if event_type == "message":
                text = str(content.get("content", ""))
                message_type = content.get("message_type", "text")
                if message_type not in {"text", "code"}:
                    message_type = "text"
                payload = await _send_db(
                    self.user,
                    self.room,
                    text,
                    message_type,
                    str(content.get("code_language", ""))[:30],
                    content.get("reply_to"),
                )
                await self.channel_layer.group_send(
                    self.group_name, {"type": "chat.message", "payload": payload}
                )
                return
            if event_type == "reaction":
                room_id, reaction = await _react_db(self.user, content.get("message_id"), content.get("emoji"))
                await self.channel_layer.group_send(
                    self.group_name,
                    {
                        "type": "chat.reaction",
                        "message_id": str(content.get("message_id")),
                        "reactions": reaction["reactions"],
                        "user_id": str(self.user.uuid),
                    },
                )
                return
            if event_type == "read":
                await _mark_read_db(self.user, self.room)
                await self.channel_layer.group_send(
                    self.group_name,
                    {
                        "type": "chat.read",
                        "user_id": str(self.user.uuid),
                        "message_id": content.get("message_id"),
                    },
                )
                return
            await self.send_json({"event": "error", "message": "Noma’lum event."})
        except ChatError as exc:
            await self.send_json({"event": "error", "message": str(exc)})
        except Exception as exc:  # noqa: BLE001
            logger.exception("Chat consumer error: %s", type(exc).__name__)
            await self.send_json({"event": "error", "message": "Xabar yuborilmadi."})

    async def chat_message(self, event):
        await self.send_json({"event": "message", **event["payload"]})

    async def chat_typing(self, event):
        if event["user_id"] == str(self.user.uuid):
            return
        await self.send_json({"event": "typing", **event})

    async def chat_reaction(self, event):
        await self.send_json({"event": "reaction", **event})

    async def chat_read(self, event):
        await self.send_json({"event": "read", **event})

    async def chat_message_updated(self, event):
        await self.send_json({"event": "message_updated", **event})

    async def chat_message_deleted(self, event):
        await self.send_json({"event": "message_deleted", **event})


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.user = await _resolve_user(self.scope)
        if not self.user:
            await self.close(code=4401)
            return
        self.group_name = f"notifications_{self.user.uuid}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send_json({"event": "connected"})

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def notification_message(self, event):
        await self.send_json({"event": "notification", **event["payload"]})
