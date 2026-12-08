from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel
from apps.lessons.models import Lesson


class CodingTask(TimeStampedUUIDModel):
    class Difficulty(models.TextChoices):
        EASY = "easy", _("Easy")
        MEDIUM = "medium", _("Medium")
        HARD = "hard", _("Hard")

    class Language(models.TextChoices):
        PYTHON = "python", _("Python")
        JAVASCRIPT = "javascript", _("JavaScript")
        SQL = "sql", _("SQL")
        HTML = "html", _("HTML")
        CSS = "css", _("CSS")

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="coding_tasks")
    slug = models.SlugField(max_length=160)
    title = models.CharField(max_length=220)
    description = models.TextField(help_text="Markdown task description.")
    difficulty = models.CharField(max_length=12, choices=Difficulty.choices, db_index=True)
    language = models.CharField(max_length=20, choices=Language.choices, default=Language.PYTHON)
    starter_code = models.TextField(blank=True)
    solution_code = models.TextField(blank=True, help_text="Private reference solution; never sent to clients.")
    hints = models.JSONField(default=list, blank=True)
    xp_reward = models.PositiveSmallIntegerField(default=50)
    order = models.PositiveSmallIntegerField(default=0)
    is_required = models.BooleanField(default=True)
    is_published = models.BooleanField(default=True)
    time_limit_seconds = models.PositiveSmallIntegerField(default=5)
    memory_limit_mb = models.PositiveSmallIntegerField(default=128)
    fixture_sql = models.TextField(blank=True, help_text="SQL sandbox setup executed before a SQL submission.")

    class Meta:
        ordering = ["lesson__order", "order"]
        constraints = [models.UniqueConstraint(fields=["lesson", "slug"], name="uniq_coding_task_slug")]
        indexes = [
            models.Index(fields=["lesson", "is_required", "is_published"]),
            models.Index(fields=["difficulty", "language"]),
        ]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        if self.difficulty == self.Difficulty.EASY and not self.xp_reward:
            self.xp_reward = 50
        elif self.difficulty == self.Difficulty.MEDIUM and not self.xp_reward:
            self.xp_reward = 100
        elif self.difficulty == self.Difficulty.HARD and not self.xp_reward:
            self.xp_reward = 200
        super().save(*args, **kwargs)

    @property
    def test_count(self) -> int:
        return self.test_cases.count()


class TestCase(TimeStampedUUIDModel):
    class MatchType(models.TextChoices):
        EXACT = "exact", _("Exact")
        NORMALIZED = "normalized", _("Normalized whitespace")
        CONTAINS = "contains", _("Contains")

    task = models.ForeignKey(CodingTask, on_delete=models.CASCADE, related_name="test_cases")
    name = models.CharField(max_length=160, default="Test case")
    input_data = models.TextField(blank=True)
    expected_output = models.TextField()
    is_hidden = models.BooleanField(default=True)
    match_type = models.CharField(max_length=16, choices=MatchType.choices, default=MatchType.NORMALIZED)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self) -> str:
        return f"{self.task.title} — {self.name}"

    def clean(self):
        if self.task_id and self.task.language == CodingTask.Language.SQL and not self.task.fixture_sql:
            raise ValidationError(_("SQL tasks require fixture_sql to keep tests isolated."))


class CodeSubmission(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        PASSED = "passed", _("Passed")
        FAILED = "failed", _("Failed")
        ERROR = "error", _("Error")
        TIMEOUT = "timeout", _("Timeout")
        REJECTED = "rejected", _("Rejected")

    user_uuid = models.UUIDField(db_index=True)
    task = models.ForeignKey(CodingTask, on_delete=models.CASCADE, related_name="submissions")
    code = models.TextField()
    language = models.CharField(max_length=20, choices=CodingTask.Language.choices)
    status = models.CharField(max_length=12, choices=Status.choices, db_index=True)
    passed_count = models.PositiveSmallIntegerField(default=0)
    total_count = models.PositiveSmallIntegerField(default=0)
    test_results = models.JSONField(default=list, blank=True)
    stdout = models.TextField(blank=True)
    stderr = models.TextField(blank=True)
    execution_time_ms = models.PositiveIntegerField(default=0)
    memory_kb = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user_uuid", "task", "-created_at"]),
            models.Index(fields=["task", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.task.title} — {self.status}"
