from __future__ import annotations

import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel
from apps.lessons.models import Lesson


class Quiz(TimeStampedUUIDModel):
    lesson = models.OneToOneField(Lesson, on_delete=models.CASCADE, related_name="quiz")
    title = models.CharField(max_length=220)
    instructions = models.TextField(blank=True)
    pass_score = models.PositiveSmallIntegerField(default=4)
    total_questions = models.PositiveSmallIntegerField(default=5)
    xp_reward = models.PositiveSmallIntegerField(default=50)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["lesson__order"]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        if self.total_questions != 5:
            raise ValidationError(_("Every Virus-Coding quiz must contain exactly 5 questions."))
        if not 1 <= self.pass_score <= self.total_questions:
            raise ValidationError(_("Pass score must be between 1 and the question count."))


class Question(TimeStampedUUIDModel):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    explanation = models.TextField()
    order = models.PositiveSmallIntegerField(default=0)
    points = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["quiz", "order"], name="uniq_quiz_question_order")]

    def __str__(self) -> str:
        return self.text[:90]

    def clean(self):
        if self.quiz_id and self.quiz.questions.exclude(pk=self.pk).count() >= 5 and not self.pk:
            raise ValidationError(_("A quiz cannot have more than 5 questions."))


class Answer(TimeStampedUUIDModel):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    text = models.TextField()
    is_correct = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self) -> str:
        return self.text[:90]

    def clean(self):
        if self.question_id:
            correct = self.question.answers.exclude(pk=self.pk).filter(is_correct=True).count()
            if correct and self.is_correct:
                raise ValidationError(_("A question can only have one correct answer."))


class ReviewItem(models.Model):
    user_uuid = models.UUIDField(db_index=True)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="review_items")
    due_at = models.DateTimeField(db_index=True)
    interval_days = models.PositiveSmallIntegerField(default=1)
    correct_streak = models.PositiveSmallIntegerField(default=0)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user_uuid", "question"], name="uniq_user_review_question"),
        ]
        indexes = [models.Index(fields=["user_uuid", "due_at"])]
        ordering = ["due_at"]

    def __str__(self) -> str:
        return f"{self.user_uuid}: {self.question_id} due {self.due_at:%Y-%m-%d}"


class QuizAttempt(TimeStampedUUIDModel):
    user_uuid = models.UUIDField(db_index=True)
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    question_order = models.JSONField(default=list)
    answer_orders = models.JSONField(default=dict)
    selected_answers = models.JSONField(default=dict, blank=True)
    score = models.PositiveSmallIntegerField(default=0)
    total_questions = models.PositiveSmallIntegerField(default=5)
    passed = models.BooleanField(default=False)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    xp_awarded = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user_uuid", "quiz", "-created_at"]),
            models.Index(fields=["user_uuid", "passed"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.quiz_id} — {self.score}/{self.total_questions}"

    @property
    def score_percent(self) -> int:
        return round(self.score * 100 / self.total_questions) if self.total_questions else 0


def random_attempt_orders(quiz: Quiz) -> tuple[list[str], dict[str, list[str]]]:
    """Return shuffled question IDs and shuffled answer IDs without correct flags."""
    import random

    questions = list(quiz.questions.prefetch_related("answers").all())
    random.shuffle(questions)
    question_order = [str(q.id) for q in questions]
    answer_orders: dict[str, list[str]] = {}
    for question in questions:
        answers = list(question.answers.all())
        random.shuffle(answers)
        answer_orders[str(question.id)] = [str(a.id) for a in answers]
    return question_order, answer_orders
