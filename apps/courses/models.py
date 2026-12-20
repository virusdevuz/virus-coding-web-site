from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel


class Course(TimeStampedUUIDModel):
    class Category(models.TextChoices):
        FRONTEND = "frontend", _("Frontend")
        BACKEND = "backend", _("Backend")
        FULLSTACK = "fullstack", _("Full Stack")

    class Level(models.TextChoices):
        BEGINNER = "beginner", _("Beginner")
        INTERMEDIATE = "intermediate", _("Intermediate")
        ADVANCED = "advanced", _("Advanced")

    class Language(models.TextChoices):
        UZBEK = "uz", _("O‘zbekcha")
        ENGLISH = "en", _("English")
        RUSSIAN = "ru", _("Русский")

    language_code = models.CharField(
        max_length=10,
        choices=Language.choices,
        default=Language.UZBEK,
        db_index=True,
    )
    slug = models.SlugField(max_length=160, unique=True)
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=300, blank=True)
    description = models.TextField()
    category = models.CharField(max_length=20, choices=Category.choices, db_index=True)
    level = models.CharField(max_length=20, choices=Level.choices, db_index=True)
    icon = models.CharField(max_length=80, default="code")
    accent = models.CharField(max_length=20, default="#8B5CF6")
    duration_minutes = models.PositiveIntegerField(default=300)
    xp_reward = models.PositiveIntegerField(default=500)
    order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False)
    instructor_uuid = models.UUIDField(null=True, blank=True)
    instructor_name = models.CharField(max_length=150, default="Virus-Coding Team")

    class Meta:
        ordering = ["category", "order", "title"]
        indexes = [
            models.Index(fields=["category", "is_published", "order"]),
            models.Index(fields=["level", "is_published"]),
        ]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    @property
    def total_lessons(self) -> int:
        annotated = getattr(self, "lesson_count", None)
        if annotated is not None:
            return int(annotated)
        return self.lessons.filter(is_published=True).count()


class CourseTranslation(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="translations")
    language_code = models.CharField(max_length=10, db_index=True)
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["course", "language_code"], name="uniq_course_translation")]
        indexes = [models.Index(fields=["language_code", "course"])]

    def __str__(self) -> str:
        return f"{self.course} [{self.language_code}]"


class Module(TimeStampedUUIDModel):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="modules")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "title"]
        constraints = [models.UniqueConstraint(fields=["course", "order"], name="uniq_module_order_per_course")]

    def __str__(self) -> str:
        return f"{self.course.title} — {self.title}"

    def clean(self):
        if self.course_id and self.order < 0:
            raise ValidationError({"order": _("Order cannot be negative.")})


class CourseSubmission(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Tasdiqlanishi kutilmoqda")
        CHANGES_REQUESTED = "changes_requested", _("O‘zgartirish talab qilindi")
        APPROVED = "approved", _("Tasdiqlangan")
        REJECTED = "rejected", _("Rad etilgan")

    teacher_uuid = models.UUIDField(db_index=True)
    teacher_username = models.CharField(max_length=150)
    title = models.CharField(max_length=200)
    goal = models.TextField()
    total_hours = models.PositiveSmallIntegerField(default=1)
    language_code = models.CharField(
        max_length=10,
        choices=Course.Language.choices,
        default=Course.Language.UZBEK,
        db_index=True,
    )
    category = models.CharField(max_length=20, choices=Course.Category.choices, default=Course.Category.FRONTEND)
    level = models.CharField(max_length=20, choices=Course.Level.choices, default=Course.Level.BEGINNER)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    admin_note = models.TextField(blank=True)
    reviewed_by_uuid = models.UUIDField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.SET_NULL, related_name="submissions")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"]), models.Index(fields=["teacher_uuid", "status"])]

    def __str__(self) -> str:
        return f"{self.title} ? {self.teacher_username} [{self.status}]"
