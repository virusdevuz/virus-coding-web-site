from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel


class Rank(TimeStampedUUIDModel):
    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=80, unique=True)
    min_xp = models.PositiveIntegerField(unique=True)
    max_xp = models.PositiveIntegerField(null=True, blank=True)
    color = models.CharField(max_length=20, default="#8B5CF6")
    icon = models.CharField(max_length=80, default="spark")
    badge = models.CharField(max_length=120, default="")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["min_xp"]

    def __str__(self) -> str:
        return self.name


class UserXP(TimeStampedUUIDModel):
    user_uuid = models.UUIDField(unique=True, db_index=True)
    total_xp = models.PositiveBigIntegerField(default=0)
    rank = models.ForeignKey(Rank, on_delete=models.SET_NULL, null=True, blank=True, related_name="users")
    rank_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-total_xp"]
        indexes = [models.Index(fields=["-total_xp"])]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.total_xp} XP"

    @property
    def next_rank(self):
        if not self.rank:
            return Rank.objects.order_by("min_xp").first()
        return Rank.objects.filter(min_xp__gt=self.rank.min_xp).order_by("min_xp").first()

    @property
    def progress_percent(self) -> int:
        next_rank = self.next_rank
        if not next_rank or not self.rank:
            return 100
        span = max(1, next_rank.min_xp - self.rank.min_xp)
        return min(100, max(0, round((self.total_xp - self.rank.min_xp) * 100 / span)))


class XPTransaction(TimeStampedUUIDModel):
    class Reason(models.TextChoices):
        LESSON_COMPLETE = "lesson_complete", _("Lesson completed")
        QUIZ_PASS = "quiz_pass", _("Quiz passed")
        QUIZ_PERFECT = "quiz_perfect", _("Perfect quiz")
        CODING_EASY = "coding_easy", _("Easy coding task")
        CODING_MEDIUM = "coding_medium", _("Medium coding task")
        CODING_HARD = "coding_hard", _("Hard coding task")
        GAME = "game", _("Game completed")
        COURSE_COMPLETE = "course_complete", _("Course completed")
        ACHIEVEMENT = "achievement", _("Achievement unlocked")
        ADMIN_ADJUSTMENT = "admin_adjustment", _("Admin adjustment")
        BONUS = "bonus", _("Bonus")

    user_uuid = models.UUIDField(db_index=True)
    amount = models.IntegerField()
    reason = models.CharField(max_length=40, choices=Reason.choices, db_index=True)
    reference_id = models.UUIDField()
    balance_after = models.PositiveBigIntegerField(default=0)
    description = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user_uuid", "reason", "reference_id"],
                name="uniq_xp_award_per_reference",
            )
        ]
        indexes = [
            models.Index(fields=["user_uuid", "-created_at"]),
            models.Index(fields=["user_uuid", "reason"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_uuid} {self.amount:+d} XP — {self.reason}"


class Achievement(TimeStampedUUIDModel):
    class Condition(models.TextChoices):
        FIRST_LESSON = "first_lesson", _("First lesson")
        LESSONS_COMPLETED = "lessons_completed", _("Lessons completed")
        FIRST_QUIZ = "first_quiz", _("First quiz passed")
        QUIZZES_PASSED = "quizzes_passed", _("Quizzes passed")
        PERFECT_QUIZZES = "perfect_quizzes", _("Perfect quizzes")
        FIRST_CODING = "first_coding", _("First coding task")
        CODING_TASKS = "coding_tasks", _("Coding tasks passed")
        GAMES_PLAYED = "games_played", _("Games played")
        GAMES_PASSED = "games_passed", _("Game levels passed")
        COURSE_COMPLETED = "course_completed", _("Courses completed")
        CATEGORY_COURSES = "category_courses", _("Courses completed in a category")
        COURSE_MASTER = "course_master", _("Specific course mastered")
        XP_TOTAL = "xp_total", _("Total XP")
        BUG_HUNTER = "bug_hunter", _("Bug Hunter game")
        FULLSTACK = "fullstack", _("Full Stack developer")

    slug = models.SlugField(max_length=100, unique=True)
    title = models.CharField(max_length=150)
    description = models.TextField()
    icon = models.CharField(max_length=80, default="trophy")
    color = models.CharField(max_length=20, default="#F59E0B")
    condition_type = models.CharField(max_length=40, choices=Condition.choices)
    threshold = models.PositiveIntegerField(default=1)
    condition_value = models.CharField(max_length=120, blank=True, help_text="Category, course slug, or game slug.")
    xp_reward = models.PositiveIntegerField(default=0)
    is_secret = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self) -> str:
        return self.title


class UserAchievement(TimeStampedUUIDModel):
    user_uuid = models.UUIDField(db_index=True)
    achievement = models.ForeignKey(Achievement, on_delete=models.CASCADE, related_name="unlocks")
    unlocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-unlocked_at"]
        constraints = [
            models.UniqueConstraint(fields=["user_uuid", "achievement"], name="uniq_user_achievement")
        ]
        indexes = [models.Index(fields=["user_uuid", "-unlocked_at"])]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.achievement.title}"


class DailyActivity(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_uuid = models.UUIDField(db_index=True)
    date = models.DateField(db_index=True)
    xp_earned = models.PositiveIntegerField(default=0)
    lessons_completed = models.PositiveSmallIntegerField(default=0)
    quizzes_completed = models.PositiveSmallIntegerField(default=0)
    tasks_completed = models.PositiveSmallIntegerField(default=0)
    games_completed = models.PositiveSmallIntegerField(default=0)
    minutes_active = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user_uuid", "date"], name="uniq_user_activity_date")]
        indexes = [models.Index(fields=["user_uuid", "-date"])]
        verbose_name_plural = _("daily activity")

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.date}"
