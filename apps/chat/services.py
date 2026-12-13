from __future__ import annotations

import hashlib
import logging
import re

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.services import sanitize_plain_text
from apps.notifications.services import create_notification

from .models import (
    BlockedUser,
    ChatMembership,
    ChatRoom,
    Message,
    MessageAttachment,
    MessageReaction,
    MessageReadReceipt,
    MessageRequest,
)

logger = logging.getLogger("apps.chat")
User = get_user_model()

SUSPICIOUS_URL_RE = re.compile(
    r"(https?://(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|is\.gd|shorturl\.at|cutt\.ly)\S*|"
    r"https?://\d{1,3}(?:\.\d{1,3}){3}\S*|"
    r"(?:cash|gift|prize|telegram|whatsapp)[-_]?(?:bonus|giveaway|hack)\S*)",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?998[\s-]?)?"
    r"(?:90|91|93|94|95|97|98|99|88|33)[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)"
)
MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_.-]{3,150})")
ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024
ATTACHMENT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt", ".md", ".zip"}


class ChatError(Exception):
    pass


def ensure_global_rooms():
    rooms = [
        ("general", "General", "Hamjamiyat uchun umumiy suhbat", "general"),
        ("frontend", "Frontend", "HTML, CSS, JavaScript va zamonaviy frontend", "frontend"),
        ("backend", "Backend", "Python, Django, API va server arxitekturasi", "backend"),
        ("python", "Python", "Python tili bo‘yicha savol va maslahatlar", "language"),
        ("javascript", "JavaScript", "JavaScript, TypeScript va ekosistema", "language"),
        ("django", "Django", "Django, ORM, Channels va DRF", "framework"),
        ("q-and-a", "Savol-javob", "Tezkor savollar uchun kanal", "help"),
        ("help", "Yordam", "Platformadan foydalanish bo‘yicha yordam", "help"),
        ("announcements", "E’lonlar", "Virus-Coding rasmiy e’lonlari", "announcements"),
    ]
    created = []
    for order, (slug, name, description, category) in enumerate(rooms):
        room, _ = ChatRoom.objects.get_or_create(
            slug=slug,
            defaults={
                "name": name,
                "description": description,
                "category": category,
                "kind": ChatRoom.Kind.CHANNEL,
                "order": order,
                "is_read_only": slug == "announcements",
            },
        )
        created.append(room)
    return created


def room_for_slug(slug):
    return ChatRoom.objects.filter(slug=slug, is_active=True).first()


def can_access_room(user, room: ChatRoom) -> bool:
    if not room.is_active:
        return False
    if room.kind == ChatRoom.Kind.CHANNEL:
        return True
    return ChatMembership.objects.filter(room=room, user_uuid=user.uuid).exists()


def can_post(user, room: ChatRoom) -> tuple[bool, str]:
    if not room.is_active:
        return False, "Kanal faol emas."
    if room.is_read_only and not user.is_administrator:
        return False, "Bu kanalga faqat moderatorlar yoza oladi."
    if ChatMembership.objects.filter(
        room=room, user_uuid=user.uuid, muted_until__gt=timezone.now()
    ).exists():
        return False, "Siz ushbu suhbatda vaqtincha jimlantirilgansiz."
    if room.kind == ChatRoom.Kind.PRIVATE:
        membership = ChatMembership.objects.filter(room=room, user_uuid=user.uuid).first()
        if not membership:
            return False, "Bu suhbatga ruxsatingiz yo‘q."
        other_ids = list(
            ChatMembership.objects.filter(room=room).exclude(user_uuid=user.uuid).values_list("user_uuid", flat=True)
        )
        if other_ids and BlockedUser.objects.filter(
            Q(blocker_uuid=user.uuid, blocked_uuid__in=other_ids)
            | Q(blocked_uuid=user.uuid, blocker_uuid__in=other_ids)
        ).exists():
            return False, "Bu suhbatda bloklash mavjud."
    return True, ""


def _rate_limit(user_uuid):
    key = f"chat-rate:{user_uuid}"
    try:
        if cache.get(key) and int(cache.get(key)) >= 8:
            raise ChatError("Xabar yuborish juda tez. Bir oz sekinlashib turing.")
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=10)
            cache.expire(key, 10)
    except ChatError:
        raise
    except Exception:  # noqa: BLE001
        pass


def _spam_guard(user_uuid, room, content):
    digest = hashlib.sha256(f"{room.pk}:{content}".encode("utf-8")).hexdigest()
    key = f"chat-dup:{user_uuid}:{digest}"
    try:
        if cache.get(key):
            raise ChatError("Bir xil xabarni qayta yubormang.")
        cache.set(key, True, 25)
    except ChatError:
        raise
    except Exception:  # noqa: BLE001
        pass


def _flag_reason(content: str) -> str:
    if SUSPICIOUS_URL_RE.search(content):
        return "Suspicious link"
    if EMAIL_RE.search(content) or PHONE_RE.search(content):
        return "Possible personal information"
    return ""


def _mentions(content: str) -> list[str]:
    names = []
    for match in MENTION_RE.finditer(content):
        username = match.group(1)
        if username not in names:
            names.append(username)
        if len(names) >= 5:
            break
    return names


def send_message(user, room: ChatRoom, content: str, *, reply_to=None, message_type="text", code_language=""):
    content = sanitize_plain_text(content)
    if not content:
        raise ChatError("Xabar bo‘sh bo‘lishi mumkin emas.")
    if len(content) > 4000:
        raise ChatError("Xabar 4000 belgidan oshmasligi kerak.")
    allowed, reason = can_post(user, room)
    if not allowed:
        raise ChatError(reason)
    _rate_limit(user.uuid)
    _spam_guard(user.uuid, room, content)
    if reply_to and (not hasattr(reply_to, "room_id") or reply_to.room_id != room.pk):
        reply_to = None
    if message_type not in {Message.Type.TEXT, Message.Type.CODE}:
        message_type = Message.Type.TEXT
    mentioned = _mentions(content)
    message = Message.objects.create(
        room=room,
        sender_uuid=user.uuid,
        sender_username=user.username,
        content=content,
        message_type=message_type,
        code_language=code_language[:30] if message_type == Message.Type.CODE else "",
        reply_to=reply_to,
        mentions=mentioned,
        is_flagged=bool(_flag_reason(content)),
        flag_reason=_flag_reason(content),
    )
    ChatRoom.objects.filter(pk=room.pk).update(last_message_at=message.created_at)
    for username in mentioned:
        if username.lower() == user.username.lower():
            continue
        mentioned_user = User.objects.using("auth").filter(username__iexact=username, is_active=True).first()
        if not mentioned_user or not can_access_room(mentioned_user, room):
            continue
        try:
            create_notification(
                mentioned_user.uuid,
                "message",
                f"{user.username} sizni eslatdi",
                content[:180],
                f"/chat/room/{room.pk}/",
                {"room": str(room.pk), "message": str(message.pk)},
            )
        except Exception:  # noqa: BLE001
            logger.debug("Mention notification skipped")
    if room.kind == ChatRoom.Kind.CHANNEL:
        ChatMembership.objects.get_or_create(room=room, user_uuid=user.uuid)
    ChatMembership.objects.filter(room=room, user_uuid=user.uuid).update(last_read_at=timezone.now())
    if room.kind == ChatRoom.Kind.PRIVATE:
        for membership in ChatMembership.objects.filter(room=room).exclude(user_uuid=user.uuid):
            try:
                create_notification(
                    membership.user_uuid,
                    "message",
                    f"Yangi xabar: {user.username}",
                    content[:160],
                    f"/chat/room/{room.pk}/",
                    {"room": str(room.pk), "message": str(message.pk)},
                )
            except Exception:  # noqa: BLE001
                logger.debug("Private message notification skipped")
    return message


def send_attachment_message(user, room: ChatRoom, upload, *, content: str = "", reply_to=None):
    if not upload:
        raise ChatError("Fayl tanlanmagan.")
    name = (upload.name or "file")[:255]
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if suffix not in ATTACHMENT_EXTENSIONS:
        raise ChatError("Bu fayl turi qo‘llab-quvvatlanmaydi.")
    if upload.size <= 0 or upload.size > ATTACHMENT_MAX_BYTES:
        raise ChatError("Fayl hajmi 5 MB dan oshmasligi kerak.")
    text = sanitize_plain_text(content)[:4000] or f"📎 {name}"
    with transaction.atomic(using="default"):
        message = send_message(user, room, text, reply_to=reply_to)
        MessageAttachment.objects.create(
            message=message,
            file=upload,
            original_name=name,
            content_type=(getattr(upload, "content_type", "") or "")[:120],
            size=upload.size,
        )
    return message


def broadcast_room_event(room_uuid, event: dict):
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        layer = get_channel_layer()
        if layer:
            async_to_sync(layer.group_send)(f"chat_{room_uuid}", event)
    except Exception:  # noqa: BLE001
        logger.debug("Chat broadcast failed")



def message_payload(message: Message, viewer_uuid=None) -> dict:
    reactions = {}
    for reaction in message.reactions.all():
        reactions.setdefault(reaction.emoji, 0)
        reactions[reaction.emoji] += 1
    return {
        "id": str(message.pk),
        "room": str(message.room_id),
        "sender_uuid": str(message.sender_uuid) if message.sender_uuid else None,
        "sender_username": message.sender_username,
        "content": message.content,
        "message_type": message.message_type,
        "code_language": message.code_language,
        "mentions": message.mentions,
        "created_at": message.created_at.isoformat(),
        "edited": bool(message.edited_at),
        "reply_to": (
            {
                "id": str(message.reply_to_id),
                "username": message.reply_to.sender_username if message.reply_to else "",
                "content": message.reply_to.content[:160] if message.reply_to else "",
            }
            if message.reply_to_id
            else None
        ),
        "reactions": reactions,
        "attachments": [
            {
                "id": str(attachment.pk),
                "name": attachment.original_name,
                "size": attachment.size,
                "url": f"/chat/attachments/{attachment.pk}/",
            }
            for attachment in message.attachments.all()
        ],
        "is_deleted": message.is_deleted,
        "is_flagged": message.is_flagged,
        "is_mine": bool(viewer_uuid and message.sender_uuid == viewer_uuid),
    }


def edit_message(user, message: Message, new_content: str) -> Message:
    if not message.sender_uuid or message.sender_uuid != user.uuid:
        raise ChatError("Faqat o‘z xabaringizni tahrirlashingiz mumkin.")
    if message.is_deleted:
        raise ChatError("O‘chirilgan xabarni tahrirlab bo‘lmaydi.")
    content = sanitize_plain_text(new_content)
    if not content or len(content) > 4000:
        raise ChatError("Xabar matni noto‘g‘ri.")
    message.content = content
    message.edited_at = timezone.now()
    message.save(update_fields=["content", "edited_at", "updated_at"])
    return message


def delete_message(user, message: Message) -> Message:
    is_moderator = user.is_administrator
    if not is_moderator and (not message.sender_uuid or message.sender_uuid != user.uuid):
        raise ChatError("Bu xabarni o‘chirishga ruxsatingiz yo‘q.")
    message.attachments.all().delete()
    message.is_deleted = True
    message.deleted_at = timezone.now()
    message.content = "[deleted]"
    message.save(update_fields=["is_deleted", "deleted_at", "content", "updated_at"])
    return message


def toggle_reaction(user, message: Message, emoji: str) -> dict:
    allowed = {"👍", "❤️", "🔥", "😂", "😮", "🙏", "💡", "✅"}
    if emoji not in allowed:
        raise ChatError("Bu reaksiya qo‘llab-quvvatlanmaydi.")
    existing = MessageReaction.objects.filter(message=message, user_uuid=user.uuid, emoji=emoji).first()
    if existing:
        existing.delete()
        active = False
    else:
        MessageReaction.objects.create(message=message, user_uuid=user.uuid, emoji=emoji)
        active = True
    reactions = {}
    for reaction in message.reactions.all():
        reactions.setdefault(reaction.emoji, 0)
        reactions[reaction.emoji] += 1
    return {"active": active, "reactions": reactions}


def mark_read(user, room: ChatRoom):
    ChatMembership.objects.filter(room=room, user_uuid=user.uuid).update(last_read_at=timezone.now())
    message = Message.objects.filter(room=room).order_by("-created_at").first()
    if message:
        MessageReadReceipt.objects.get_or_create(message=message, user_uuid=user.uuid)


def send_message_request(from_user, to_uuid, message_text: str):
    if from_user.uuid == to_uuid:
        raise ChatError("O‘zingizga so‘rov yubora olmaysiz.")
    target = User.objects.using("auth").filter(pk=to_uuid, is_active=True).select_related("profile").first()
    if not target:
        raise ChatError("Foydalanuvchi topilmadi.")
    if BlockedUser.objects.filter(
        Q(blocker_uuid=from_user.uuid, blocked_uuid=to_uuid) | Q(blocker_uuid=to_uuid, blocked_uuid=from_user.uuid)
    ).exists():
        raise ChatError("Bu foydalanuvchi bilan aloqa mumkin emas.")
    from_profile = getattr(from_user, "profile", None)
    target_profile = getattr(target, "profile", None)
    if not target_profile or not target_profile.allow_private_messages:
        raise ChatError("Foydalanuvchi shaxsiy xabarlarni qabul qilmaydi.")
    if target_profile.is_minor or (from_profile and from_profile.is_minor):
        raise ChatError("Voyaga yetmagan foydalanuvchilar bilan yangi shaxsiy suhbat xavfsizlik uchun yopiq.")
    if MessageRequest.objects.filter(
        from_user_uuid=from_user.uuid, to_user_uuid=to_uuid, status=MessageRequest.Status.ACCEPTED
    ).exists():
        raise ChatError("Bu foydalanuvchi bilan suhbat allaqachon mavjud.")
    pending_count = MessageRequest.objects.filter(
        from_user_uuid=from_user.uuid, status=MessageRequest.Status.PENDING
    ).count()
    if pending_count >= 10:
        raise ChatError("Juda ko‘p kutilayotgan so‘rov. Avval javoblarni kuting.")
    request, created = MessageRequest.objects.get_or_create(
        from_user_uuid=from_user.uuid,
        to_user_uuid=to_uuid,
        status=MessageRequest.Status.PENDING,
        defaults={"message": sanitize_plain_text(message_text)[:500]},
    )
    if created:
        create_notification(
            to_uuid,
            "message",
            "Yangi shaxsiy xabar so‘rovi",
            f"{from_user.username} siz bilan bog‘lanmoqchi.",
            "/chat/requests/",
        )
    return request


def respond_message_request(user, request_uuid, accept: bool):
    from django.db import transaction

    with transaction.atomic(using="default"):
        try:
            request = MessageRequest.objects.select_for_update().get(pk=request_uuid)
        except MessageRequest.DoesNotExist:
            raise ChatError("So‘rov topilmadi.") from None
        if request.to_user_uuid != user.uuid:
            raise ChatError("Bu so‘rov sizga tegishli emas.")
        if request.status != MessageRequest.Status.PENDING:
            raise ChatError("So‘rov allaqachon javoblangan.")
        request.status = MessageRequest.Status.ACCEPTED if accept else MessageRequest.Status.REJECTED
        request.responded_at = timezone.now()
        request.save(update_fields=["status", "responded_at", "updated_at"])
        if not accept:
            create_notification(
                request.from_user_uuid,
                "message",
                "Xabar so‘rovi rad etildi",
                "Foydalanuvchi shaxsiy suhbat so‘rovini qabul qilmadi.",
                "/chat/",
            )
            return None, request
        room = get_or_create_private_room(request.from_user_uuid, user.uuid)
        create_notification(
            request.from_user_uuid,
            "message",
            "Xabar so‘rovi qabul qilindi",
            "Endi shaxsiy suhbatni boshlashingiz mumkin.",
            f"/chat/room/{room.pk}/",
        )
        return room, request


def get_or_create_private_room(user_a_uuid, user_b_uuid) -> ChatRoom:
    a, b = sorted([str(user_a_uuid), str(user_b_uuid)])
    slug = f"dm-{a}-{b}"[:170]
    room = ChatRoom.objects.filter(slug=slug).first()
    if room:
        return room
    users = User.objects.using("auth").filter(id__in=[user_a_uuid, user_b_uuid])
    names = {str(user.uuid): user.username for user in users}
    room = ChatRoom.objects.create(
        slug=slug,
        name=" ↔ ".join(filter(None, [names.get(a, "user"), names.get(b, "user")]))[:180],
        kind=ChatRoom.Kind.PRIVATE,
        is_active=True,
        created_by_uuid=user_a_uuid,
    )
    for uid in (a, b):
        ChatMembership.objects.get_or_create(room=room, user_uuid=uid)
    return room


def block_user(user, target_uuid):
    if user.uuid == target_uuid:
        raise ChatError("O‘zingizni bloklay olmaysiz.")
    BlockedUser.objects.get_or_create(blocker_uuid=user.uuid, blocked_uuid=target_uuid)
    MessageRequest.objects.filter(
        Q(from_user_uuid=user.uuid, to_user_uuid=target_uuid)
        | Q(from_user_uuid=target_uuid, to_user_uuid=user.uuid)
    ).filter(status=MessageRequest.Status.PENDING).update(status=MessageRequest.Status.BLOCKED)


def unblock_user(user, target_uuid):
    BlockedUser.objects.filter(blocker_uuid=user.uuid, blocked_uuid=target_uuid).delete()


def is_blocked(user_uuid, target_uuid) -> bool:
    return BlockedUser.objects.filter(
        Q(blocker_uuid=user_uuid, blocked_uuid=target_uuid) | Q(blocker_uuid=target_uuid, blocked_uuid=user_uuid)
    ).exists()
