from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _


class AnalyticsEvent(models.Model):
    """Small privacy-friendly event stream.

    No IP address, user-agent or raw search text is stored. Authenticated users
    are linked by UUID; anonymous sessions are represented by a salted hash.
    """

    class Kind(models.TextChoices):
        PWA_PROMPT = "pwa_prompt", _("PWA install prompt")
        PWA_INSTALLED = "pwa_installed", _("PWA installed")
        PWA_DISMISSED = "pwa_dismissed", _("PWA install dismissed")
        SEARCH = "search", _("Search")
        LESSON_VIEW = "lesson_view", _("Lesson view")
        QUIZ_COMPLETE = "quiz_complete", _("Quiz complete")
        COURSE_VIEW = "course_view", _("Course view")

    user_uuid = models.UUIDField(null=True, blank=True, db_index=True)
    session_hash = models.CharField(max_length=64, blank=True, db_index=True)
    kind = models.CharField(max_length=40, choices=Kind.choices, db_index=True)
    path = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["kind", "created_at"]),
            models.Index(fields=["created_at", "user_uuid"]),
        ]

    def __str__(self) -> str:
        return f"{self.kind} @ {self.created_at:%Y-%m-%d %H:%M}"
