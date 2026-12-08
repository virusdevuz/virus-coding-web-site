from __future__ import annotations

from datetime import date, timedelta

from django.template.defaultfilters import date as date_filter
from django.utils import timezone

from .models import DailyActivity

ACTIVITY_WINDOW_MONTHS = 6


def activity_window_start(today: date | None = None) -> date:
    """First day of the oldest month in the current six-month window."""
    today = today or timezone.localdate()
    total_months = today.year * 12 + (today.month - 1) - (ACTIVITY_WINDOW_MONTHS - 1)
    return date(total_months // 12, total_months % 12 + 1, 1)


def retention_cutoff(today: date | None = None) -> date:
    """Activity rows before this date fall outside the visible half-year window."""
    return activity_window_start(today)


def _activity_count(row) -> int:
    if not row:
        return 0
    actions = (
        (row["lessons_completed"] or 0)
        + (row["quizzes_completed"] or 0)
        + (row["tasks_completed"] or 0)
        + (row["games_completed"] or 0)
    )
    if not actions and (row["minutes_active"] or 0) >= 15:
        actions = 1
    return actions


def _activity_level(count: int) -> int:
    if count <= 0:
        return 0
    if count == 1:
        return 1
    if count == 2:
        return 2
    if count <= 4:
        return 3
    return 4


def build_activity_heatmap(user_uuid, today: date | None = None) -> dict:
    """Build a Monday-first, GitHub-style six-month activity grid."""
    today = today or timezone.localdate()
    start = activity_window_start(today)
    rows = {
        row["date"]: row
        for row in DailyActivity.objects.filter(
            user_uuid=user_uuid,
            date__gte=start,
            date__lte=today,
        ).values(
            "date",
            "lessons_completed",
            "quizzes_completed",
            "tasks_completed",
            "games_completed",
            "minutes_active",
        )
    }

    grid_start = start - timedelta(days=start.weekday())
    weeks = []
    total = 0
    total_minutes = 0
    active_days = 0
    current = grid_start
    while current <= today:
        days = []
        month_label = ""
        for offset in range(7):
            day = current + timedelta(days=offset)
            if day < start or day > today:
                days.append(
                    {
                        "date": day,
                        "count": 0,
                        "minutes": 0,
                        "level": 0,
                        "empty": True,
                    }
                )
                continue
            row = rows.get(day)
            count = _activity_count(row)
            minutes = (row["minutes_active"] or 0) if row else 0
            total += count
            total_minutes += minutes
            if count:
                active_days += 1
            days.append(
                {
                    "date": day,
                    "count": count,
                    "minutes": minutes,
                    "level": _activity_level(count),
                    "empty": False,
                }
            )
            if day.day == 1:
                month_label = date_filter(day, "M")
        if not month_label and current == grid_start:
            month_label = date_filter(start, "M")
        weeks.append({"days": days, "month_label": month_label})
        current += timedelta(days=7)

    return {
        "weeks": weeks,
        "total": total,
        "total_minutes": total_minutes,
        "active_days": active_days,
        "start": start,
        "end": today,
    }
