from __future__ import annotations

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel


class Notification(TimeStampedUUIDModel):
    class Kind(models.TextChoices):
        MESSAGE = "message", _("New message")
        QUIZ = "quiz", _("Quiz result")
        CODING = "coding", _("Coding result")
        RANK = "rank", _("Rank upgrade")
        ACHIEVEMENT = "achievement", _("Achievement")
        COURSE = "course", _("New course")
        CERTIFICATE = "certificate", _("Certificate")
        ANSWER = "answer", _("Question answered")
        ANNOUNCEMENT = "announcement", _("Announcement")
        SECURITY = "security", _("Security alert")

    recipient_uuid = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=30, choices=Kind.choices, db_index=True)
    title = models.CharField(max_length=200)
    body = models.CharField(max_length=600, blank=True)
    url = models.CharField(max_length=500, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient_uuid", "is_read", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.kind}: {self.title}"

    def mark_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at", "updated_at"])
