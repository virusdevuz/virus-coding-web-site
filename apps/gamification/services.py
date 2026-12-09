from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from .models import DailyActivity, Rank, UserAchievement, UserXP, XPTransaction

logger = logging.getLogger("apps.gamification")


@dataclass
class XPAwardResult:
    awarded: bool
    amount: int
    total_xp: int
    rank_upgraded: bool = False
    old_rank: Rank | None = None
    new_rank: Rank | None = None
    achievements: list = field(default_factory=list)


def rank_for_xp(total_xp: int) -> Rank | None:
    return Rank.objects.filter(min_xp__lte=total_xp).order_by("-min_xp").first()


def ensure_user_xp(user_uuid) -> UserXP:
    user_xp, _ = UserXP.objects.get_or_create(user_uuid=user_uuid)
    if user_xp.rank_id is None:
        user_xp.rank = rank_for_xp(user_xp.total_xp)
        user_xp.save(update_fields=["rank", "updated_at"])
    return user_xp


def record_activity(
    user_uuid,
    *,
    xp: int = 0,
    lessons: int = 0,
    quizzes: int = 0,
    tasks: int = 0,
    games: int = 0,
    minutes: int = 0,
) -> DailyActivity:
    today = timezone.localdate()
    activity, _ = DailyActivity.objects.get_or_create(user_uuid=user_uuid, date=today)
    DailyActivity.objects.filter(pk=activity.pk).update(
        xp_earned=F("xp_earned") + xp,
        lessons_completed=F("lessons_completed") + lessons,
        quizzes_completed=F("quizzes_completed") + quizzes,
        tasks_completed=F("tasks_completed") + tasks,
        games_completed=F("games_completed") + games,
        minutes_active=F("minutes_active") + minutes,
    )
    activity.refresh_from_db()
    return activity


def award_xp(
    user_uuid,
    amount: int,
    reason: str,
    reference_id,
    description: str = "",
    metadata: dict | None = None,
    *,
    evaluate: bool = True,
) -> XPAwardResult:
    """Award XP idempotently. Only the backend calls this function."""
    if isinstance(reference_id, str):
        reference_id = uuid.UUID(reference_id)
    if not isinstance(reference_id, uuid.UUID):
        raise ValueError("XP reference_id must be a UUID.")
    with transaction.atomic(using="default"):
        user_xp, _ = UserXP.objects.select_for_update().get_or_create(user_uuid=user_uuid)
        coding_reasons = [
            "coding_easy", "coding_medium", "coding_hard"
        ]
        existing_query = XPTransaction.objects.filter(
            user_uuid=user_uuid, reference_id=reference_id
        )
        if reason in coding_reasons:
            existing_query = existing_query.filter(
                reason__in=coding_reasons
            )
        else:
            existing_query = existing_query.filter(reason=reason)
        existing = existing_query.first()
        if existing:
            return XPAwardResult(
                awarded=False,
                amount=0,
                total_xp=user_xp.total_xp,
                old_rank=user_xp.rank,
                new_rank=user_xp.rank,
            )
        old_rank = user_xp.rank
        new_total = max(0, user_xp.total_xp + amount)
        new_rank = rank_for_xp(new_total)
        XPTransaction.objects.create(
            user_uuid=user_uuid,
            amount=amount,
            reason=reason,
            reference_id=reference_id,
            balance_after=new_total,
            description=description[:255],
            metadata=metadata or {},
        )
        user_xp.total_xp = new_total
        user_xp.rank = new_rank
        if old_rank != new_rank:
            user_xp.rank_updated_at = timezone.now()
        user_xp.save(update_fields=["total_xp", "rank", "rank_updated_at", "updated_at"])
        if amount > 0:
            record_activity(user_uuid, xp=amount)

    rank_upgraded = old_rank is not None and new_rank is not None and old_rank.pk != new_rank.pk
    if rank_upgraded and new_rank:
        try:
            from apps.notifications.services import create_notification

            create_notification(
                user_uuid,
                "rank",
                f"Yangi daraja: {new_rank.name}",
                f"Tabriklaymiz! Siz {new_rank.name} darajasiga ko‘tarildingiz.",
                "/achievements/",
                {"rank": new_rank.slug, "xp": new_total},
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Rank notification failed: %s", type(exc).__name__)
    achievements = []
    if evaluate:
        try:
            achievements = evaluate_achievements(user_uuid)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Achievement evaluation failed: %s", type(exc).__name__)
    try:
        from apps.dashboard.cache import invalidate_dashboard_cache

        invalidate_dashboard_cache(user_uuid)
    except Exception:  # noqa: BLE001
        pass
    return XPAwardResult(
        awarded=True,
        amount=amount,
        total_xp=new_total,
        rank_upgraded=rank_upgraded,
        old_rank=old_rank,
        new_rank=new_rank,
        achievements=achievements,
    )


def _achievement_metrics(user_uuid) -> dict:
    from apps.coding.models import CodeSubmission
    from apps.courses.models import Course
    from apps.games.models import GameResult
    from apps.lessons.models import Enrollment, UserProgress
    from apps.quizzes.models import QuizAttempt

    lessons = UserProgress.objects.filter(user_uuid=user_uuid, completed_at__isnull=False).count()
    quiz_passes = QuizAttempt.objects.filter(user_uuid=user_uuid, passed=True).values("quiz_id").distinct().count()
    perfect = (
        QuizAttempt.objects.filter(user_uuid=user_uuid, passed=True, score=5)
        .values("quiz_id")
        .distinct()
        .count()
    )
    coding = (
        CodeSubmission.objects.filter(user_uuid=user_uuid, status=CodeSubmission.Status.PASSED)
        .values("task_id")
        .distinct()
        .count()
    )
    games = GameResult.objects.filter(user_uuid=user_uuid).values("game_id", "level_id").distinct().count()
    game_passes = (
        GameResult.objects.filter(user_uuid=user_uuid, passed=True)
        .values("game_id", "level_id")
        .distinct()
        .count()
    )
    completed_enrollments = Enrollment.objects.filter(user_uuid=user_uuid, is_completed=True)
    courses_completed = completed_enrollments.count()
    categories = set(completed_enrollments.values_list("course__category", flat=True))
    fullstack = all(cat in categories for cat in (Course.Category.FRONTEND, Course.Category.BACKEND, Course.Category.FULLSTACK))
    user_xp = UserXP.objects.filter(user_uuid=user_uuid).first()
    return {
        "lessons": lessons,
        "quiz_passes": quiz_passes,
        "perfect": perfect,
        "coding": coding,
        "games": games,
        "game_passes": game_passes,
        "courses": courses_completed,
        "categories": categories,
        "fullstack": fullstack,
        "xp": user_xp.total_xp if user_xp else 0,
        "completed_enrollments": completed_enrollments,
    }


def evaluate_achievements(user_uuid) -> list[UserAchievement]:
    from .models import Achievement

    metrics = _achievement_metrics(user_uuid)
    unlocked_ids = set(UserAchievement.objects.filter(user_uuid=user_uuid).values_list("achievement_id", flat=True))
    candidates = Achievement.objects.exclude(id__in=unlocked_ids).order_by("order")
    results: list[UserAchievement] = []
    for achievement in candidates:
        condition = achievement.condition_type
        threshold = achievement.threshold
        value = achievement.condition_value
        met = False
        if condition == Achievement.Condition.FIRST_LESSON:
            met = metrics["lessons"] >= 1
        elif condition == Achievement.Condition.LESSONS_COMPLETED:
            met = metrics["lessons"] >= threshold
        elif condition == Achievement.Condition.FIRST_QUIZ:
            met = metrics["quiz_passes"] >= 1
        elif condition == Achievement.Condition.QUIZZES_PASSED:
            met = metrics["quiz_passes"] >= threshold
        elif condition == Achievement.Condition.PERFECT_QUIZZES:
            met = metrics["perfect"] >= threshold
        elif condition == Achievement.Condition.FIRST_CODING:
            met = metrics["coding"] >= 1
        elif condition == Achievement.Condition.CODING_TASKS:
            met = metrics["coding"] >= threshold
        elif condition == Achievement.Condition.GAMES_PLAYED:
            met = metrics["games"] >= threshold
        elif condition == Achievement.Condition.GAMES_PASSED:
            met = metrics["game_passes"] >= threshold
        elif condition == Achievement.Condition.COURSE_COMPLETED:
            met = metrics["courses"] >= threshold
        elif condition == Achievement.Condition.CATEGORY_COURSES:
            met = bool(value) and metrics["categories"] and value in metrics["categories"] and metrics["courses"] >= threshold
        elif condition == Achievement.Condition.COURSE_MASTER:
            met = metrics["completed_enrollments"].filter(course__slug=value).exists() if value else False
        elif condition == Achievement.Condition.XP_TOTAL:
            met = metrics["xp"] >= threshold
        elif condition == Achievement.Condition.BUG_HUNTER:
            from apps.games.models import GameResult

            met = GameResult.objects.filter(user_uuid=user_uuid, passed=True, game__slug=value or "bug-hunter").exists()
        elif condition == Achievement.Condition.FULLSTACK:
            met = metrics["fullstack"]
        if not met:
            continue
        try:
            with transaction.atomic(using="default"):
                user_achievement, created = UserAchievement.objects.get_or_create(
                    user_uuid=user_uuid, achievement=achievement
                )
                if not created:
                    continue
                results.append(user_achievement)
                if achievement.xp_reward:
                    award_xp(
                        user_uuid,
                        achievement.xp_reward,
                        XPTransaction.Reason.ACHIEVEMENT,
                        achievement.pk,
                        f"Achievement: {achievement.title}",
                        evaluate=False,
                    )
                from apps.notifications.services import create_notification

                create_notification(
                    user_uuid,
                    "achievement",
                    f"Achievement ochildi: {achievement.title}",
                    achievement.description,
                    "/achievements/",
                    {"achievement": achievement.slug, "xp": achievement.xp_reward},
                )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Could not unlock achievement %s: %s", achievement.slug, type(exc).__name__)
    return results


def leaderboard_queryset():
    return UserXP.objects.select_related("rank").order_by("-total_xp")
