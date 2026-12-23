from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel
from apps.courses.models import Course, Module


class Lesson(TimeStampedUUIDModel):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="lessons")
    module = models.ForeignKey(Module, on_delete=models.SET_NULL, null=True, blank=True, related_name="lessons")
    slug = models.SlugField(max_length=160)
    title = models.CharField(max_length=220)
    summary = models.CharField(max_length=400)
    content = models.TextField(help_text="Markdown lesson content. Rendered with sanitization.")
    objectives = models.JSONField(default=list, blank=True)
    key_points = models.JSONField(default=list, blank=True)
    common_mistakes = models.JSONField(default=list, blank=True)
    estimated_minutes = models.PositiveSmallIntegerField(default=25)
    xp_reward = models.PositiveSmallIntegerField(default=20)
    order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=True, db_index=True)
    video_url = models.URLField(blank=True)

    class Meta:
        ordering = ["course__order", "order"]
        constraints = [models.UniqueConstraint(fields=["course", "slug"], name="uniq_lesson_slug_per_course")]
        indexes = [models.Index(fields=["course", "is_published", "order"])]

    def __str__(self) -> str:
        return f"{self.course.title} — {self.title}"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def clean(self):
        if self.module_id and self.course_id and self.module.course_id != self.course_id:
            raise ValidationError(_("Module must belong to the same course."))

    @property
    def next_lesson(self):
        return (
            Lesson.objects.filter(course=self.course, order__gt=self.order, is_published=True)
            .order_by("order")
            .first()
        )

    @property
    def previous_lesson(self):
        return (
            Lesson.objects.filter(course=self.course, order__lt=self.order, is_published=True)
            .order_by("-order")
            .first()
        )


class LessonTranslation(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="translations")
    language_code = models.CharField(max_length=10, db_index=True)
    title = models.CharField(max_length=220)
    summary = models.CharField(max_length=400, blank=True)
    content = models.TextField(blank=True)
    objectives = models.JSONField(default=list, blank=True)
    key_points = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["lesson", "language_code"], name="uniq_lesson_translation")]
        indexes = [models.Index(fields=["language_code", "lesson"])]

    def __str__(self) -> str:
        return f"{self.lesson} [{self.language_code}]"


class UserProgress(TimeStampedUUIDModel):
    user_uuid = models.UUIDField(db_index=True)
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="user_progress")
    theory_completed = models.BooleanField(default=False)
    quiz_passed = models.BooleanField(default=False)
    coding_completed = models.BooleanField(default=False)
    best_quiz_score = models.PositiveSmallIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_accessed_at = models.DateTimeField(default=timezone.now)
    time_spent_seconds = models.PositiveIntegerField(default=0)
    is_bookmarked = models.BooleanField(default=False, db_index=True)
    note = models.TextField(blank=True, max_length=4000)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user_uuid", "lesson"], name="uniq_user_lesson_progress")]
        indexes = [
            models.Index(fields=["user_uuid", "completed_at"]),
            models.Index(fields=["user_uuid", "last_accessed_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.lesson.title}"

    @property
    def is_complete(self) -> bool:
        return bool(self.theory_completed and self.quiz_passed and self.coding_completed)

    def mark_theory_complete(self):
        if not self.theory_completed:
            self.theory_completed = True
            self.last_accessed_at = timezone.now()
            self.save(update_fields=["theory_completed", "last_accessed_at", "updated_at"])

    def recalculate_completion(self):
        if self.is_complete and not self.completed_at:
            self.completed_at = timezone.now()
            self.save(update_fields=["completed_at", "updated_at"])
        elif not self.is_complete and self.completed_at:
            self.completed_at = None
            self.save(update_fields=["completed_at", "updated_at"])


class Enrollment(TimeStampedUUIDModel):
    user_uuid = models.UUIDField(db_index=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_accessed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user_uuid", "course"], name="uniq_user_course_enrollment")]
        indexes = [models.Index(fields=["user_uuid", "is_completed"])]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.course.title}"

    @property
    def completed_lessons(self) -> int:
        return UserProgress.objects.filter(
            user_uuid=self.user_uuid,
            lesson__course=self.course,
            completed_at__isnull=False,
        ).count()

    @property
    def total_lessons(self) -> int:
        return self.course.lessons.filter(is_published=True).count()

    @property
    def percent(self) -> int:
        total = self.total_lessons
        return round(self.completed_lessons * 100 / total) if total else 0
