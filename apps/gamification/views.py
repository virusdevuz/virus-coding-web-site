from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.translations.content import apply_many, apply_translations

from .models import Achievement, DailyActivity, Rank, UserAchievement
from .services import ensure_user_xp, record_activity


@login_required
def achievements_view(request):
    user_xp = ensure_user_xp(request.user.uuid)
    unlocked = {
        str(row.achievement_id): row
        for row in UserAchievement.objects.filter(user_uuid=request.user.uuid).select_related("achievement")
    }
    achievements = list(Achievement.objects.all())
    for achievement in achievements:
        achievement.unlock_row = unlocked.get(str(achievement.pk))
    ranks = list(Rank.objects.all())
    next_rank = user_xp.next_rank
    language_code = request.LANGUAGE_CODE
    apply_many(achievements, ["title", "description"], language_code)
    apply_many(ranks, ["name"], language_code)
    apply_translations(next_rank, ["name"], language_code)
    return render(
        request,
        "gamification/achievements.html",
        {
            "user_xp": user_xp,
            "achievements": achievements,
            "unlocked_count": len(unlocked),
            "ranks": ranks,
            "next_rank": next_rank,
        },
    )
