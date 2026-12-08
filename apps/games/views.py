from __future__ import annotations

import json
import logging
from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Max
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _

from apps.gamification.models import UserXP
from apps.translations.content import apply_many, localize_game

from .models import Game, GameLevel, GameResult
from .services import GameError, game_progress, start_level, submit_level

logger = logging.getLogger("apps.games.views")


def _games_payload(category, language_code, force=False):
    cache_key = f"games-list:{language_code}:{category or 'all'}"
    if not force:
        try:
            cached = cache.get(cache_key)
            if cached is not None:
                return cached
        except Exception:  # noqa: BLE001
            pass
    games_qs = Game.objects.filter(is_published=True)
    if category in dict(Game.Category.choices):
        games_qs = games_qs.filter(category=category)
    games = list(games_qs.prefetch_related("levels"))
    for game in games:
        localize_game(game, language_code)
    try:
        cache.set(cache_key, games, 3600)
    except Exception:  # noqa: BLE001
        pass
    return games


def games_list(request):
    category = request.GET.get("category", "").strip()
    games = _games_payload(category, request.LANGUAGE_CODE)
    progress_map = {}
    if request.user.is_authenticated and games:
        results_by_game = defaultdict(list)
        results = GameResult.objects.filter(
            user_uuid=request.user.uuid, game__in=games
        ).values("game_id", "level_id", "score", "passed")
        for row in results:
            results_by_game[row["game_id"]].append(row)
        for game in games:
            levels = list(game.levels.all())
            best_by_level = {}
            passed_levels = set()
            for row in results_by_game[game.pk]:
                best_by_level[row["level_id"]] = max(
                    best_by_level.get(row["level_id"], 0), row["score"]
                )
                if row["passed"]:
                    passed_levels.add(row["level_id"])
            progress_map[game.pk] = {
                "best_by_level": best_by_level,
                "passed_levels": passed_levels,
                "total_best": sum(best_by_level.values()),
                "max_total": sum(level.points for level in levels),
                "completed": bool(levels) and len(passed_levels) == len(levels),
                "progress_percent": round(len(passed_levels) * 100 / len(levels)) if levels else 0,
            }
    return render(
        request,
        "games/list.html",
        {
            "games": games,
            "categories": Game.Category.choices,
            "selected_category": category,
            "progress_map": progress_map,
        },
    )


@login_required
@require_GET
def game_detail(request, slug):
    game = Game.objects.filter(slug=slug, is_published=True).first()
    if not game:
        raise Http404("O‘yin topilmadi.")
    levels = list(game.levels.all())
    if not levels:
        raise Http404("O‘yin levellari hali qo‘shilmagan.")
    progress = game_progress(request.user.uuid, game)
    localize_game(game, request.LANGUAGE_CODE)
    apply_many(levels, ["title", "prompt", "explanation", "hints"], request.LANGUAGE_CODE)
    requested = request.GET.get("level")
    level = None
    if requested:
        level = next((item for item in levels if str(item.level_number) == str(requested)), None)
    if level is None:
        level = next((item for item in levels if item.pk not in progress["passed_levels"]), levels[0])
    start_level(request.user.uuid, level)
    leaderboard_rows = (
        GameResult.objects.filter(game=game, passed=True)
        .values("user_uuid")
        .annotate(best=Max("score"))
        .order_by("-best")[:10]
    )
    from django.contrib.auth import get_user_model
    from django.urls import reverse

    User = get_user_model()
    users = {
        user.uuid: user
        for user in User.objects.using("auth").filter(id__in=[row["user_uuid"] for row in leaderboard_rows])
    }
    leaderboard = []
    for index, row in enumerate(leaderboard_rows, start=1):
        user = users.get(row["user_uuid"])
        if user:
            leaderboard.append(
                {"position": index, "username": user.username, "display_name": user.display_name, "avatar_url": user.avatar_url, "best": row["best"]}
            )
    current_index = next((index for index, item in enumerate(levels) if item.pk == level.pk), 0)
    next_level = levels[current_index + 1] if current_index + 1 < len(levels) else levels[0]
    game_config = {
        "levelId": str(level.pk),
        "engine": game.engine,
        "challenge": level.challenge,
        "points": level.points,
        "timeLimit": level.time_limit_seconds or game.time_limit_seconds,
        "submitUrl": reverse("games:api_submit", args=[level.pk]),
        "levelNumber": level.level_number,
        "totalLevels": len(levels),
        "nextUrl": reverse("games:detail", args=[game.slug]) + f"?level={next_level.level_number}",
        "gameTitle": game.title,
    }
    return render(
        request,
        "games/detail.html",
        {
            "game": game,
            "level": level,
            "levels": levels,
            "progress": progress,
            "best_score": progress["best_by_level"].get(level.pk, 0),
            "completed": progress["completed"],
            "leaderboard": leaderboard,
            "game_config": game_config,
            "next_level": next_level,
            "is_replay": progress["completed"],
        },
    )


@login_required
@require_POST
def api_submit_level(request, level_id):
    level = (
        GameLevel.objects.filter(pk=level_id, game__is_published=True)
        .select_related("game")
        .first()
    )
    if not level:
        return JsonResponse({"ok": False, "error": "Level topilmadi."}, status=404)
    try:
        payload = json.loads(request.body or b"{}") if request.content_type == "application/json" else request.POST
    except (ValueError, TypeError):
        payload = {}
    answer = payload.get("answer", {})
    duration = payload.get("duration_seconds", 0)
    try:
        result = submit_level(request.user.uuid, level, answer, int(duration or 0))
        return JsonResponse({"ok": True, "result": result})
    except GameError as exc:
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=400)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Game submission error: %s", type(exc).__name__)
        return JsonResponse({"ok": False, "error": "Natijani saqlashda xatolik yuz berdi."}, status=500)
