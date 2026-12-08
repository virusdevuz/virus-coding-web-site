from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel


class QuestionPost(TimeStampedUUIDModel):
    class Category(models.TextChoices):
        FRONTEND = "frontend", _("Frontend")
        BACKEND = "backend", _("Backend")
        DATABASE = "database", _("Database")
        DEVOPS = "devops", _("DevOps")
        CAREER = "career", _("Career")
        OTHER = "other", _("Other")

    author_uuid = models.UUIDField(db_index=True)
    author_username = models.CharField(max_length=150)
    title = models.CharField(max_length=250)
    slug = models.SlugField(max_length=280, unique=True)
    body = models.TextField(help_text="Markdown content")
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER, db_index=True)
    tags = models.JSONField(default=list, blank=True)
    view_count = models.PositiveIntegerField(default=0)
    vote_count = models.IntegerField(default=0)
    answer_count = models.PositiveIntegerField(default=0)
    is_solved = models.BooleanField(default=False, db_index=True)
    is_pinned = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)
    accepted_answer = models.ForeignKey(
        "QuestionAnswer", on_delete=models.SET_NULL, null=True, blank=True, related_name="accepted_for"
    )

    class Meta:
        ordering = ["-is_pinned", "-created_at"]
        indexes = [
            models.Index(fields=["category", "is_solved", "-created_at"]),
            models.Index(fields=["author_uuid", "-created_at"]),
        ]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:240] or "savol"
            slug = base
            counter = 2
            while QuestionPost.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)


class QuestionAnswer(TimeStampedUUIDModel):
    question = models.ForeignKey(QuestionPost, on_delete=models.CASCADE, related_name="answers")
    author_uuid = models.UUIDField(db_index=True)
    author_username = models.CharField(max_length=150)
    body = models.TextField(help_text="Markdown content")
    vote_count = models.IntegerField(default=0)
    is_accepted = models.BooleanField(default=False)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-is_accepted", "-vote_count", "created_at"]
        indexes = [models.Index(fields=["question", "-vote_count"])]

    def __str__(self) -> str:
        return f"Answer by {self.author_username}"


class Vote(models.Model):
    class TargetType(models.TextChoices):
        QUESTION = "question", _("Question")
        ANSWER = "answer", _("Answer")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_uuid = models.UUIDField(db_index=True)
    target_type = models.CharField(max_length=10, choices=TargetType.choices)
    target_uuid = models.UUIDField(db_index=True)
    value = models.SmallIntegerField(choices=[(1, "Up"), (-1, "Down")])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_uuid", "target_type", "target_uuid"], name="uniq_user_vote_target"
            )
        ]
        indexes = [models.Index(fields=["target_type", "target_uuid"])]
