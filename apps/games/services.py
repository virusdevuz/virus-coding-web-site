from __future__ import annotations

import logging
import time

from django.core.cache import cache
from django.db.models import Max, Sum
from django.utils import timezone

from apps.gamification.models import XPTransaction
from apps.gamification.services import award_xp, record_activity
from apps.notifications.services import create_notification

from .models import Game, GameLevel, GameResult

logger = logging.getLogger("apps.games.services")


class GameError(Exception):
    pass


def start_level(user_uuid, level: GameLevel) -> float:
    key = f"game-start:{user_uuid}:{level.pk}"
    try:
        existing = cache.get(key)
        if existing:
            return float(existing)
        cache.set(key, time.time(), timeout=3600)
    except Exception:  # noqa: BLE001
        pass
    return time.time()


def _normal(value) -> str:
    return str(value).strip().lower()


def _is_correct(level: GameLevel, answer) -> bool:
    expected = level.correct_answer
    engine = level.game.engine
    if engine in {Game.Engine.CHOICE, Game.Engine.CODE_PICK}:
        if isinstance(answer, dict):
            answer = answer.get("value")
        if isinstance(expected, dict):
            expected = expected.get("value")
        return _normal(answer) == _normal(expected)
    if engine == Game.Engine.FILL:
        value = answer.get("value") if isinstance(answer, dict) else answer
        accepted = expected if isinstance(expected, list) else [expected]
        return _normal(value) in {_normal(item) for item in accepted}
    if engine == Game.Engine.ORDER:
        value = answer.get("value") if isinstance(answer, dict) else answer
        if not isinstance(value, list) or not isinstance(expected, list):
            return False
        return [str(item) for item in value] == [str(item) for item in expected]
    if engine == Game.Engine.MATCH:
        value = answer.get("value") if isinstance(answer, dict) else answer
        if not isinstance(value, dict) or not isinstance(expected, dict):
            return False
        return {str(k): str(v) for k, v in value.items()} == {str(k): str(v) for k, v in expected.items()}
    return False


def game_progress(user_uuid, game: Game) -> dict:
    levels = list(game.levels.all())
    results = GameResult.objects.filter(user_uuid=user_uuid, game=game).select_related("level")
    best_by_level = {}
    passed_levels = set()
    for result in results:
        best_by_level[result.level_id] = max(best_by_level.get(result.level_id, 0), result.score)
        if result.passed:
            passed_levels.add(result.level_id)
    total_best = sum(best_by_level.values())
    max_total = sum(level.points for level in levels)
    completed = bool(levels) and len(passed_levels) == len(levels)
    return {
        "levels": levels,
        "best_by_level": best_by_level,
        "passed_levels": passed_levels,
        "total_best": total_best,
        "max_total": max_total,
        "completed": completed,
        "progress_percent": round(len(passed_levels) * 100 / len(levels)) if levels else 0,
    }


def submit_level(user_uuid, level: GameLevel, answer, duration_seconds: int = 0) -> dict:
    if not level.game.is_published:
        raise GameError("O‘yin mavjud emas.")
    key = f"game-start:{user_uuid}:{level.pk}"
    try:
        started = cache.get(key)
        if started:
            server_duration = max(0, int(time.time() - float(started)))
        else:
            server_duration = max(0, min(duration_seconds, 3600))
    except Exception:  # noqa: BLE001
        server_duration = max(0, min(duration_seconds, 3600))
    correct = _is_correct(level, answer)
    limit = level.time_limit_seconds or level.game.time_limit_seconds
    timed_out = bool(limit and server_duration > limit + 2)
    passed = correct and not timed_out
    score = level.points if passed else 0
    game_result = GameResult.objects.create(
        user_uuid=user_uuid,
        game=level.game,
        level=level,
        score=score,
        max_score=level.points,
        passed=passed,
        duration_seconds=server_duration,
        answers=answer if isinstance(answer, dict) else {"value": answer},
    )
    try:
        cache.delete(key)
    except Exception:  # noqa: BLE001
        pass
    progress = game_progress(user_uuid, level.game)
    xp_result = None
    completion_awarded = False
    if progress["completed"]:
        result = award_xp(
            user_uuid,
            level.game.xp_reward,
            XPTransaction.Reason.GAME,
            level.game.pk,
            f"O‘yin yakunlandi: {level.game.title}",
            {"game": level.game.slug},
        )
        completion_awarded = result.awarded
        if result.awarded:
            game_result.xp_awarded = level.game.xp_reward
            game_result.save(update_fields=["xp_awarded", "updated_at"])
            record_activity(user_uuid, games=1, minutes=max(1, server_duration // 60))
            create_notification(
                user_uuid,
                "achievement",
                "O‘yin yakunlandi!",
                f"{level.game.title} o‘yinining barcha levellari yakunlandi.",
                "/games/",
                {"game": level.game.slug, "xp": level.game.xp_reward},
            )
    if passed:
        Game.objects.filter(pk=level.game.pk).update(play_count=level.game.play_count + 1)
    return {
        "correct": correct,
        "timed_out": timed_out,
        "passed": passed,
        "score": score,
        "max_score": level.points,
        "explanation": level.explanation,
        "correct_answer": level.correct_answer if (correct or timed_out) else None,
        "game_completed": progress["completed"],
        "xp_awarded": level.game.xp_reward if completion_awarded else 0,
        "progress": {
            "completed_levels": len(progress["passed_levels"]),
            "total_levels": len(progress["levels"]),
            "percent": progress["progress_percent"],
            "total_best": progress["total_best"],
        },
    }


def game_leaderboard(limit=50):
    return (
        GameResult.objects.filter(passed=True)
        .values("user_uuid")
        .annotate(total_score=Sum("score"))
        .order_by("-total_score")[:limit]
    )
