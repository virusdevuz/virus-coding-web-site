from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class TimeStampedUUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SiteSettings(models.Model):
    singleton_id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    site_name = models.CharField(max_length=80, default="Virus-Coding")
    slogan = models.CharField(max_length=160, default="Code • Build • Innovate")
    hero_title = models.CharField(max_length=240, default="Kelajakni kod bilan qur.")
    hero_subtitle = models.TextField(
        default="Frontend, backend va full stack yo‘nalishlarida amaliy loyihalar bilan o‘rganing."
    )
    support_email = models.EmailField(default="virusdev.uz@gmail.com")
    owner_name = models.CharField(max_length=120, default="VirusDev")
    owner_email = models.EmailField(default="virusdev.uz@gmail.com")
    owner_phone = models.CharField(max_length=40, default="+998 (50) 716-47-41")
    owner_github = models.URLField(default="https://github.com/virusdevuz")
    owner_website = models.URLField(default="https://virusdev.uz/")
    maintenance_enabled = models.BooleanField(default=False)
    maintenance_starts_at = models.DateTimeField(null=True, blank=True)
    maintenance_ends_at = models.DateTimeField(null=True, blank=True)
    maintenance_message = models.TextField(default="Tizim rejalashtirilgan texnik xizmatda.")
    registration_open = models.BooleanField(default=True)
    chat_enabled = models.BooleanField(default=True)
    qa_enabled = models.BooleanField(default=True)
    games_enabled = models.BooleanField(default=True)
    certificates_enabled = models.BooleanField(default=True)
    social_links = models.JSONField(default=dict, blank=True)
    meta_description = models.CharField(
        max_length=300,
        default="Virus-Coding — zamonaviy dasturlash ta’lim platformasi. Code, build, innovate.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("site settings")
        verbose_name_plural = _("site settings")

    def save(self, *args, **kwargs):
        self.singleton_id = 1
        super().save(*args, **kwargs)

    @property
    def maintenance_active(self) -> bool:
        if not self.maintenance_enabled:
            return False
        from django.utils import timezone

        now = timezone.now()
        if self.maintenance_starts_at and now < self.maintenance_starts_at:
            return False
        if self.maintenance_ends_at and now >= self.maintenance_ends_at:
            return False
        return True

    @property
    def maintenance_status(self) -> str:
        if not self.maintenance_enabled:
            return "off"
        from django.utils import timezone

        now = timezone.now()
        if self.maintenance_starts_at and now < self.maintenance_starts_at:
            return "scheduled"
        if self.maintenance_ends_at and now >= self.maintenance_ends_at:
            return "expired"
        return "active"

    @classmethod
    def load(cls) -> "SiteSettings":
        obj, _ = cls.objects.get_or_create(singleton_id=1)
        return obj

    def __str__(self) -> str:
        return self.site_name


class FAQ(TimeStampedUUIDModel):
    question = models.CharField(max_length=300)
    answer = models.TextField()
    category = models.CharField(max_length=80, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "question"]

    def __str__(self) -> str:
        return self.question


class ContactMessage(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        NEW = "new", _("New")
        IN_PROGRESS = "in_progress", _("In progress")
        RESOLVED = "resolved", _("Resolved")
        SPAM = "spam", _("Spam")

    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField(max_length=5000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    handled_by_uuid = models.UUIDField(null=True, blank=True)
    internal_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.subject} — {self.email}"


class Report(TimeStampedUUIDModel):
    class TargetType(models.TextChoices):
        MESSAGE = "message", _("Message")
        USER = "user", _("User")
        QUESTION = "question", _("Question")
        ANSWER = "answer", _("Answer")
        OTHER = "other", _("Other")

    class Reason(models.TextChoices):
        SPAM = "spam", _("Spam")
        HARASSMENT = "harassment", _("Harassment")
        HATE = "hate", _("Hate speech")
        SCAM = "scam", _("Scam or phishing")
        ADULT = "adult", _("Adult content")
        PRIVATE_INFO = "private_info", _("Personal information")
        OTHER = "other", _("Other")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        REVIEWED = "reviewed", _("Reviewed")
        RESOLVED = "resolved", _("Resolved")
        DISMISSED = "dismissed", _("Dismissed")

    reporter_uuid = models.UUIDField(db_index=True)
    reporter_username = models.CharField(max_length=150)
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_uuid = models.UUIDField(db_index=True)
    reason = models.CharField(max_length=30, choices=Reason.choices)
    details = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by_uuid = models.UUIDField(null=True, blank=True)
    resolution_note = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self) -> str:
        return f"{self.reason} → {self.target_type}:{self.target_uuid}"


class AuditLog(TimeStampedUUIDModel):
    class Action(models.TextChoices):
        LOGIN = "login", _("Login")
        LOGOUT = "logout", _("Logout")
        CREATE = "create", _("Create")
        UPDATE = "update", _("Update")
        DELETE = "delete", _("Delete")
        MODERATE = "moderate", _("Moderate")
        XP_ADJUST = "xp_adjust", _("XP adjustment")
        SECURITY = "security", _("Security")
        SYSTEM = "system", _("System")

    actor_uuid = models.UUIDField(null=True, blank=True, db_index=True)
    actor_username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=30, choices=Action.choices, db_index=True)
    target_type = models.CharField(max_length=80, blank=True)
    target_uuid = models.CharField(max_length=80, blank=True)
    description = models.CharField(max_length=500, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["action", "created_at"])]

    def __str__(self) -> str:
        return f"{self.action} by {self.actor_username or 'system'}"


class PlatformCounter(models.Model):
    """Database-maintained aggregate counters for fast, honest statistics."""
    key = models.CharField(max_length=80, primary_key=True)
    value = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def increment(cls, key: str, amount: int = 1):
        obj, _ = cls.objects.select_for_update().get_or_create(key=key)
        obj.value = models.F("value") + amount
        obj.save(update_fields=["value", "updated_at"])
        return obj
