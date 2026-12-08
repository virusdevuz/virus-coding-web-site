from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel


class Game(TimeStampedUUIDModel):
    class Category(models.TextChoices):
        HTML = "html", _("HTML")
        CSS = "css", _("CSS")
        JAVASCRIPT = "javascript", _("JavaScript")
        PYTHON = "python", _("Python")
        SQL = "sql", _("SQL")
        BACKEND = "backend", _("Backend")
        ALGORITHM = "algorithm", _("Algorithms")
        GIT = "git", _("Git")
        FULLSTACK = "fullstack", _("Full Stack")

    class Engine(models.TextChoices):
        CHOICE = "choice", _("Multiple choice")
        ORDER = "order", _("Order blocks")
        FILL = "fill", _("Fill blank")
        MATCH = "match", _("Match pairs")
        CODE_PICK = "code_pick", _("Choose correct code")

    slug = models.SlugField(max_length=160, unique=True)
    title = models.CharField(max_length=180)
    description = models.TextField()
    category = models.CharField(max_length=20, choices=Category.choices, db_index=True)
    engine = models.CharField(max_length=20, choices=Engine.choices)
    difficulty = models.CharField(
        max_length=20,
        choices=[("easy", _("Easy")), ("medium", _("Medium")), ("hard", _("Hard"))],
    )
    icon = models.CharField(max_length=80, default="gamepad")
    accent = models.CharField(max_length=20, default="#22D3EE")
    xp_reward = models.PositiveSmallIntegerField(default=40)
    time_limit_seconds = models.PositiveSmallIntegerField(default=0, help_text="0 means no timer.")
    order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=True, db_index=True)
    play_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "title"]
        indexes = [models.Index(fields=["category", "is_published", "order"])]

    def __str__(self) -> str:
        return self.title

    @property
    def level_count(self) -> int:
        prefetched = getattr(self, "_prefetched_objects_cache", {})
        if "levels" in prefetched:
            return len(prefetched["levels"])
        return self.levels.count()


class GameLevel(TimeStampedUUIDModel):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="levels")
    level_number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=180)
    prompt = models.TextField()
    challenge = models.JSONField(default=dict)
    correct_answer = models.JSONField()
    hints = models.JSONField(default=list, blank=True)
    explanation = models.TextField(blank=True)
    points = models.PositiveSmallIntegerField(default=100)
    time_limit_seconds = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["level_number"]
        constraints = [models.UniqueConstraint(fields=["game", "level_number"], name="uniq_game_level")]

    def __str__(self) -> str:
        return f"{self.game.title} — Level {self.level_number}"

    def clean(self):
        if not isinstance(self.correct_answer, (dict, list, str, int)):
            raise ValidationError(_("Invalid answer format."))


class GameResult(TimeStampedUUIDModel):
    user_uuid = models.UUIDField(db_index=True)
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="results")
    level = models.ForeignKey(GameLevel, on_delete=models.CASCADE, related_name="results")
    score = models.PositiveSmallIntegerField(default=0)
    max_score = models.PositiveSmallIntegerField(default=0)
    passed = models.BooleanField(default=False)
    duration_seconds = models.PositiveIntegerField(default=0)
    answers = models.JSONField(default=dict, blank=True)
    xp_awarded = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user_uuid", "game", "-score"]),
            models.Index(fields=["game", "-score"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_uuid} — {self.game.title} — {self.score}"
