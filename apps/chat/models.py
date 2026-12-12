from __future__ import annotations

import uuid
from pathlib import Path

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.accounts.storage import private_document_storage
from apps.core.models import TimeStampedUUIDModel


def chat_attachment_path(instance, filename):
    suffix = Path(filename or "file").suffix.lower()[:10]
    day = timezone.now().strftime("%Y/%m")
    return f"chat/{day}/{uuid.uuid4().hex}{suffix}"


class ChatRoom(TimeStampedUUIDModel):
    class Kind(models.TextChoices):
        CHANNEL = "channel", _("Public channel")
        PRIVATE = "private", _("Private conversation")

    slug = models.SlugField(max_length=180, unique=True)
    name = models.CharField(max_length=180)
    description = models.CharField(max_length=400, blank=True)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.CHANNEL, db_index=True)
    category = models.CharField(max_length=60, blank=True, db_index=True)
    is_active = models.BooleanField(default=True)
    is_read_only = models.BooleanField(default=False)
    created_by_uuid = models.UUIDField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["order", "name"]
        indexes = [models.Index(fields=["kind", "is_active", "order"])]

    def __str__(self) -> str:
        return self.name


class ChatMembership(TimeStampedUUIDModel):
    class Role(models.TextChoices):
        MEMBER = "member", _("Member")
        MODERATOR = "moderator", _("Moderator")

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="memberships")
    user_uuid = models.UUIDField(db_index=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    last_read_at = models.DateTimeField(default=timezone.now)
    muted_until = models.DateTimeField(null=True, blank=True)
    mute_reason = models.CharField(max_length=300, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["room", "user_uuid"], name="uniq_chat_membership")
        ]
        indexes = [models.Index(fields=["user_uuid", "room"])]

    def __str__(self) -> str:
        return f"{self.user_uuid} in {self.room.name}"


class Message(TimeStampedUUIDModel):
    class Type(models.TextChoices):
        TEXT = "text", _("Text")
        CODE = "code", _("Code")
        SYSTEM = "system", _("System")

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    sender_uuid = models.UUIDField(null=True, blank=True, db_index=True)
    sender_username = models.CharField(max_length=150, blank=True)
    message_type = models.CharField(max_length=10, choices=Type.choices, default=Type.TEXT)
    code_language = models.CharField(max_length=30, blank=True)
    content = models.TextField(max_length=4000)
    mentions = models.JSONField(default=list, blank=True)
    reply_to = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="replies")
    edited_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    is_flagged = models.BooleanField(default=False)
    flag_reason = models.CharField(max_length=180, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["room", "-created_at"]),
            models.Index(fields=["sender_uuid", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.sender_username}: {self.content[:50]}"

    @property
    def is_visible(self) -> bool:
        return not self.is_deleted


class MessageReaction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="reactions")
    user_uuid = models.UUIDField(db_index=True)
    emoji = models.CharField(max_length=16)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["message", "user_uuid", "emoji"], name="uniq_message_reaction")
        ]


class MessageReadReceipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="read_receipts")
    user_uuid = models.UUIDField(db_index=True)
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["message", "user_uuid"], name="uniq_message_read_receipt")
        ]


class MessageAttachment(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(storage=private_document_storage, upload_to=chat_attachment_path)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.original_name


class MessageRequest(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        ACCEPTED = "accepted", _("Accepted")
        REJECTED = "rejected", _("Rejected")
        BLOCKED = "blocked", _("Blocked")

    from_user_uuid = models.UUIDField(db_index=True)
    to_user_uuid = models.UUIDField(db_index=True)
    message = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["from_user_uuid", "to_user_uuid", "status"],
                name="uniq_pending_message_request",
            )
        ]
        indexes = [models.Index(fields=["to_user_uuid", "status"])]


class BlockedUser(TimeStampedUUIDModel):
    blocker_uuid = models.UUIDField(db_index=True)
    blocked_uuid = models.UUIDField(db_index=True)
    reason = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["blocker_uuid", "blocked_uuid"], name="uniq_blocked_user")
        ]
        indexes = [models.Index(fields=["blocker_uuid", "blocked_uuid"])]
