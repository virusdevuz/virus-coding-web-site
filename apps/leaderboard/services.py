from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db.models import Count, Max, Sum
from django.utils import timezone, translation
from django.utils.translation import gettext

from apps.coding.models import CodeSubmission
from apps.courses.models import Course
from apps.games.models import GameResult
from apps.gamification.models import UserAchievement, UserXP, XPTransaction
from apps.lessons.models import Enrollment, UserProgress
from apps.translations.content import apply_translations

logger = logging.getLogger("apps.leaderboard")
User = get_user_model()


BOARD_LABELS = {
    "global": "Global",
    "weekly": "Haftalik",
    "monthly": "Oylik",
    "frontend": "Frontend",
    "backend": "Backend",
    "fullstack": "Full Stack",
    "games": "O'yinlar",
    "coding": "Coding Challenges",
}


def _public_user_map(user_ids):
    users = User.objects.using("auth").filter(id__in=user_ids).select_related("profile")
    result = {}
    for user in users:
        profile = getattr(user, "profile", None)
        result[user.uuid] = {
            "uuid": user.uuid,
            "username": user.username,
            "display_name": user.display_name,
            "avatar_url": user.avatar_url,
            "initials": user.initials,
            "public": profile.public_leaderboard if profile else True,
            "is_staff": user.is_staff,
            "is_minor": profile.is_minor if profile else False,
        }
    return result


def _stats_for(user_ids):
    lessons = dict(
        UserProgress.objects.filter(user_uuid__in=user_ids, completed_at__isnull=False)
        .values_list("user_uuid")
        .annotate(total=Count("id"))
    )
    tasks = dict(
        CodeSubmission.objects.filter(
            user_uuid__in=user_ids, status=CodeSubmission.Status.PASSED
        )
        .values_list("user_uuid")
        .annotate(total=Count("task_id", distinct=True))
    )
    achievements = dict(
        UserAchievement.objects.filter(user_uuid__in=user_ids)
        .values_list("user_uuid")
        .annotate(total=Count("id"))
    )
    return lessons, tasks, achievements


def _category_user_ids(category: str):
    return set(
        Enrollment.objects.filter(course__category=category)
        .values_list("user_uuid", flat=True)
        .distinct()
    )


def _score_rows(board: str, period: str):
    """Return ordered [(user_uuid, score)] for the requested board."""
    if board == "games":
        best = (
            GameResult.objects.filter(passed=True)
            .values("user_uuid", "level_id")
            .annotate(best=Max("score"))
        )
        totals = defaultdict(int)
        for row in best:
            totals[row["user_uuid"]] += row["best"] or 0
        return sorted(totals.items(), key=lambda item: (-item[1], str(item[0])))

    if board == "coding":
        rows = (
            CodeSubmission.objects.filter(status=CodeSubmission.Status.PASSED)
            .values("user_uuid")
            .annotate(solved=Count("task_id", distinct=True))
            .order_by("-solved")
        )
        return [(row["user_uuid"], row["solved"]) for row in rows]

    qs = UserXP.objects.all()
    if board in {"frontend", "backend", "fullstack"}:
        category = {
            "frontend": Course.Category.FRONTEND,
            "backend": Course.Category.BACKEND,
            "fullstack": Course.Category.FULLSTACK,
        }[board]
        eligible = _category_user_ids(category)
        if not eligible:
            return []
        if period in {"weekly", "monthly"}:
            start = timezone.now() - timedelta(days=7 if period == "weekly" else 30)
            rows = (
                XPTransaction.objects.filter(user_uuid__in=eligible, created_at__gte=start, amount__gt=0)
                .values("user_uuid")
                .annotate(score=Sum("amount"))
                .order_by("-score")
            )
            return [(row["user_uuid"], row["score"]) for row in rows]
        rows = qs.filter(user_uuid__in=eligible).order_by("-total_xp")
        return [(row.user_uuid, row.total_xp) for row in rows]

    if period in {"weekly", "monthly"}:
        start = timezone.now() - timedelta(days=7 if period == "weekly" else 30)
        rows = (
            XPTransaction.objects.filter(created_at__gte=start, amount__gt=0)
            .values("user_uuid")
            .annotate(score=Sum("amount"))
            .order_by("-score")
        )
        return [(row["user_uuid"], row["score"]) for row in rows]

    rows = qs.order_by("-total_xp")
    return [(row.user_uuid, row.total_xp) for row in rows]


def build_leaderboard(board="global", period="all", limit=50, current_user=None, force=False):
    if board == "weekly":
        period, board = "weekly", "global"
    if board == "monthly":
        period, board = "monthly", "global"
    if board not in BOARD_LABELS:
        board = "global"
    language_code = translation.get_language() or "uz"
    current_id = getattr(current_user, "uuid", None) if current_user is not None else None
    cache_key = f"leaderboard:{board}:{period}:{limit}:{language_code}:{current_id or 'anon'}"
    if not force:
        try:
            cached = cache.get(cache_key)
            if cached is not None:
                return cached
        except Exception:  # noqa: BLE001
            pass
    rows = _score_rows(board, period)
    user_ids = [user_uuid for user_uuid, _score in rows]
    user_map = _public_user_map(user_ids)
    public_ids = {
        uid
        for uid, info in user_map.items()
        if info["public"] and not info["is_staff"]
    }
    filtered = [(user_uuid, score) for user_uuid, score in rows if user_uuid in public_ids]
    top = filtered[:limit]
    top_ids = [uid for uid, _ in top]
    xp_map = {xp.user_uuid: xp for xp in UserXP.objects.filter(user_uuid__in=top_ids).select_related("rank")}
    for xp in xp_map.values():
        apply_translations(xp.rank, ["name"], language_code)
    lessons, tasks, achievements = _stats_for(top_ids)
    entries = []
    for position, (user_uuid, score) in enumerate(top, start=1):
        info = user_map.get(user_uuid)
        if not info:
            continue
        xp = xp_map.get(user_uuid)
        entries.append(
            {
                "position": position,
                **info,
                "score": score,
                "xp": xp.total_xp if xp else 0,
                "rank": xp.rank if xp else None,
                "completed_lessons": lessons.get(user_uuid, 0),
                "completed_tasks": tasks.get(user_uuid, 0),
                "achievements": achievements.get(user_uuid, 0),
            }
        )
    current_entry = None
    if current_user and current_user.is_authenticated:
        own_uuid = current_user.uuid
        public_position = next((idx for idx, (uid, _s) in enumerate(filtered, start=1) if uid == own_uuid), None)
        all_position = next((idx for idx, (uid, _s) in enumerate(rows, start=1) if uid == own_uuid), None)
        own_score = next((score for uid, score in rows if uid == own_uuid), 0)
        info = user_map.get(own_uuid) or _public_user_map([own_uuid]).get(own_uuid, {})
        xp = UserXP.objects.select_related("rank").filter(user_uuid=own_uuid).first()
        if xp:
            apply_translations(xp.rank, ["name"], language_code)
        is_public = own_uuid in public_ids
        if own_score:
            current_entry = {
                "position": public_position or all_position,
                "public_position": public_position,
                "score": own_score,
                "xp": xp.total_xp if xp else 0,
                "rank": xp.rank if xp else None,
                "is_public": is_public,
                **info,
            }
    if board == "games":
        value_label, score_kind = "O‘yin ochkosi", "score"
    elif board == "coding":
        value_label, score_kind = "Yechilgan vazifa", "solved"
    else:
        value_label, score_kind = "XP", "xp"
    data = {
        "entries": entries,
        "current_entry": current_entry,
        "board": board,
        "period": period,
        "board_label": BOARD_LABELS[board],
        "value_label": value_label,
        "score_kind": score_kind,
        "period_label": {"all": "Barcha vaqt", "weekly": "7 kun", "monthly": "30 kun"}[period],
    }
    try:
        cache.set(cache_key, data, 1800)
    except Exception:  # noqa: BLE001
        pass
    return data


def top_learners(limit=5):
    from django.core.cache import cache

    language_code = translation.get_language() or "uz"
    cache_key = f"top-learners:{language_code}:{limit}"
    try:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
    except Exception:  # noqa: BLE001
        pass
    rows = build_leaderboard("global", "all", limit=limit)
    entries = rows["entries"]
    try:
        cache.set(cache_key, entries, 120)
    except Exception:  # noqa: BLE001
        pass
    return entries
