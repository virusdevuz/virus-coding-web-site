from __future__ import annotations

import secrets

from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel
from apps.courses.models import Course
from apps.coding.models import CodingTask
from apps.lessons.models import Lesson
from apps.quizzes.models import Quiz


def generate_invite_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(10))


class ClassGroup(TimeStampedUUIDModel):
    teacher_uuid = models.UUIDField(db_index=True)
    teacher_username = models.CharField(max_length=150)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True, max_length=2000)
    invite_code = models.CharField(max_length=12, unique=True, db_index=True)
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.SET_NULL, related_name="class_groups")
    is_archived = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["teacher_uuid", "is_archived"])]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.invite_code:
            for _ in range(10):
                candidate = generate_invite_code()
                if not type(self).objects.filter(invite_code=candidate).exists():
                    self.invite_code = candidate
                    break
        super().save(*args, **kwargs)

    @property
    def student_count(self) -> int:
        return self.memberships.count()


class ClassMembership(models.Model):
    class_group = models.ForeignKey(ClassGroup, on_delete=models.CASCADE, related_name="memberships")
    student_uuid = models.UUIDField(db_index=True)
    student_username = models.CharField(max_length=150)
    joined_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["class_group", "student_uuid"], name="uniq_class_membership"),
        ]
        indexes = [models.Index(fields=["student_uuid", "class_group"])]
        ordering = ["joined_at"]

    def __str__(self) -> str:
        return f"{self.student_username} → {self.class_group.name}"


class Assignment(TimeStampedUUIDModel):
    class Kind(models.TextChoices):
        LESSON = "lesson", _("Dars")
        QUIZ = "quiz", _("Test")
        CODING = "coding", _("Coding vazifa")
        CUSTOM = "custom", _("Erkin topshiriq")

    class_group = models.ForeignKey(ClassGroup, on_delete=models.CASCADE, related_name="assignments")
    teacher_uuid = models.UUIDField(db_index=True)
    template = models.ForeignKey(
        "AssignmentTemplate",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignments",
    )
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True, max_length=5000)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.CUSTOM)
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.SET_NULL, related_name="class_assignments")
    lesson = models.ForeignKey(Lesson, null=True, blank=True, on_delete=models.SET_NULL, related_name="class_assignments")
    quiz = models.ForeignKey(Quiz, null=True, blank=True, on_delete=models.SET_NULL, related_name="class_assignments")
    coding_task = models.ForeignKey(CodingTask, null=True, blank=True, on_delete=models.SET_NULL, related_name="class_assignments")
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    max_score = models.PositiveSmallIntegerField(default=100)
    is_published = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["class_group", "is_published", "-due_at"])]

    def __str__(self) -> str:
        return self.title

    @property
    def target_label(self) -> str:
        if self.kind == self.Kind.LESSON and self.lesson:
            return self.lesson.title
        if self.kind == self.Kind.QUIZ and self.quiz:
            return self.quiz.title
        if self.kind == self.Kind.CODING and self.coding_task:
            return self.coding_task.title
        if self.course:
            return self.course.title
        return self.get_kind_display()

    @property
    def is_overdue(self) -> bool:
        return bool(self.due_at and self.due_at < timezone.now())


class AssignmentSubmission(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", _("Topshirilgan")
        GRADED = "graded", _("Baholangan")
        RETURNED = "returned", _("Qaytarilgan")

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student_uuid = models.UUIDField(db_index=True)
    student_username = models.CharField(max_length=150)
    answer_text = models.TextField(blank=True, max_length=20000)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    teacher_comment = models.TextField(blank=True, max_length=4000)
    submitted_at = models.DateTimeField(auto_now_add=True, db_index=True)
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["assignment", "student_uuid"], name="uniq_assignment_submission"),
        ]
        indexes = [models.Index(fields=["assignment", "status"])]
        ordering = ["-submitted_at"]

    def __str__(self) -> str:
        return f"{self.student_username} → {self.assignment.title}"


class AssignmentTemplate(TimeStampedUUIDModel):
    class Kind(models.TextChoices):
        LESSON = "lesson", _("Dars")
        QUIZ = "quiz", _("Test")
        CODING = "coding", _("Coding vazifa")
        CUSTOM = "custom", _("Erkin topshiriq")

    teacher_uuid = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True, max_length=5000)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.CUSTOM)
    max_score = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["teacher_uuid", "kind"])]

    def __str__(self) -> str:
        return self.title


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", _("Bor")
        ABSENT = "absent", _("Yo‘q")
        LATE = "late", _("Kechikdi")
        EXCUSED = "excused", _("Sababli")

    class_group = models.ForeignKey(ClassGroup, on_delete=models.CASCADE, related_name="attendance")
    student_uuid = models.UUIDField(db_index=True)
    student_username = models.CharField(max_length=150)
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PRESENT)
    note = models.CharField(max_length=300, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["class_group", "student_uuid", "date"],
                name="uniq_class_attendance",
            )
        ]
        indexes = [models.Index(fields=["class_group", "date"])]
        ordering = ["-date", "student_username"]

    def __str__(self) -> str:
        return f"{self.student_username} {self.date}: {self.status}"


class ClassAnnouncement(TimeStampedUUIDModel):
    class_group = models.ForeignKey(ClassGroup, on_delete=models.CASCADE, related_name="announcements")
    teacher_uuid = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    body = models.TextField(max_length=4000)
    is_pinned = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_pinned", "-created_at"]

    def __str__(self) -> str:
        return f"{self.class_group.name}: {self.title}"
