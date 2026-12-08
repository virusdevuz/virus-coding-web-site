from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.db import connections
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.monitoring.health import check_redis, fresh_snapshot
from apps.monitoring.models import HealthSnapshot

from .views import _panel_context, panel_required


def _safe_count(alias, model_label):
    try:
        with connections[alias].cursor() as cursor:
            cursor.execute(f'SELECT COUNT(*) FROM "{model_label}"')
            return cursor.fetchone()[0]
    except Exception:  # noqa: BLE001
        return None


@panel_required("monitoring")
@require_GET
def database_maintenance(request):
    snapshot = fresh_snapshot()
    redis = check_redis()
    counts = {
        "courses": _safe_count("default", "courses_course"),
        "lessons": _safe_count("default", "lessons_lesson"),
        "questions": _safe_count("default", "quizzes_question"),
        "submissions": _safe_count("default", "coding_codesubmission"),
        "progress": _safe_count("default", "lessons_userprogress"),
        "users": _safe_count("auth", "accounts_user"),
        "sessions": _safe_count("auth", "django_session"),
        "email_codes": _safe_count("auth", "accounts_emailverification"),
    }
    context = _panel_context(request)
    context.update(
        {
            "snapshot": snapshot,
            "redis_status": redis,
            "counts": counts,
            "snapshots": HealthSnapshot.objects.all()[:15],
            "now": timezone.now(),
            "database_hosts": {
                "main": "TiDB Cloud PostgreSQL endpoint",
                "auth": "Neon PostgreSQL endpoint",
            },
            "strict_mode": settings.STRICT_DATABASE_MODE,
            "health_interval": settings.DATABASE_HEALTH_CHECK_INTERVAL,
        }
    )
    return render(request, "control_panel/database_maintenance.html", context)
