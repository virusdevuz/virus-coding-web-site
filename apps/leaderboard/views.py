from __future__ import annotations

from django.shortcuts import render
from django.views.decorators.http import require_GET

from .services import build_leaderboard


@require_GET
def leaderboard(request):
    board = request.GET.get("board", "global")
    period = request.GET.get("period", "all")
    if board in {"weekly", "monthly"}:
        period = board
        board = "global"
    if period not in {"all", "weekly", "monthly"}:
        period = "all"
    data = build_leaderboard(board=board, period=period, limit=50, current_user=request.user)
    tabs = [
        ("global", "Global", "Barcha vaqt"),
        ("weekly", "Haftalik", "So‘nggi 7 kun"),
        ("monthly", "Oylik", "So‘nggi 30 kun"),
        ("frontend", "Frontend", "Yo‘nalish"),
        ("backend", "Backend", "Yo‘nalish"),
        ("fullstack", "Full Stack", "Yo‘nalish"),
        ("games", "O‘yinlar", "O‘yin ochkosi"),
        ("coding", "Challenges", "Yechimlar"),
    ]
    return render(request, "leaderboard/index.html", {"data": data, "tabs": tabs, **data})
