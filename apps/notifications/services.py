from __future__ import annotations

import logging
import uuid

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from .models import Notification

logger = logging.getLogger("apps.notifications")


def notification_group(user_uuid) -> str:
    return f"notifications_{user_uuid}"


def create_notification(
    user_uuid,
    kind: str,
    title: str,
    body: str = "",
    url: str = "",
    metadata: dict | None = None,
) -> Notification | None:
    """Persist a notification and best-effort push it over WebSocket.

    The database record is authoritative. A channel layer failure never causes
    the originating learning action to fail.
    """
    if not user_uuid:
        return None
    try:
        valid_kinds = {choice for choice, _label in Notification.Kind.choices}
        kind = kind if kind in valid_kinds else Notification.Kind.ANNOUNCEMENT
        notification = Notification.objects.create(
            recipient_uuid=user_uuid,
            kind=kind,
            title=title[:200],
            body=body[:600],
            url=url[:500],
            metadata=metadata or {},
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Notification persistence failed: %s", type(exc).__name__)
        return None
    try:
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                notification_group(user_uuid),
                {
                    "type": "notification.message",
                    "payload": {
                        "id": str(notification.id),
                        "kind": notification.kind,
                        "title": notification.title,
                        "body": notification.body,
                        "url": notification.url,
                        "created_at": notification.created_at.isoformat(),
                        "is_read": False,
                    },
                },
            )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Notification websocket push skipped: %s", type(exc).__name__)
    return notification


def mark_all_read(user_uuid) -> int:
    from django.utils import timezone

    return Notification.objects.filter(recipient_uuid=user_uuid, is_read=False).update(
        is_read=True, read_at=timezone.now()
    )


def unread_count(user_uuid) -> int:
    if not user_uuid:
        return 0
    try:
        return Notification.objects.filter(recipient_uuid=user_uuid, is_read=False).count()
    except Exception:  # noqa: BLE001
        return 0
