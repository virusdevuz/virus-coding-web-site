from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .health import check_redis, fresh_snapshot
from .models import HealthSnapshot

HEALTH_SNAPSHOT_RETENTION_DAYS = 30


@shared_task(name="apps.monitoring.tasks.persist_health_snapshot")
def persist_health_snapshot() -> dict:
    """Periodic health snapshot plus bounded retention for the admin dashboard."""
    snapshot = fresh_snapshot()
    redis = check_redis()
    HealthSnapshot.objects.create(
        main_db=snapshot["databases"].get("default", "unknown"),
        auth_db=snapshot["databases"].get("auth", "unknown"),
        redis=redis,
        is_operational=bool(snapshot["required_ok"]),
    )
    pruned, _ = HealthSnapshot.objects.filter(
        checked_at__lt=timezone.now() - timedelta(days=HEALTH_SNAPSHOT_RETENTION_DAYS)
    ).delete()
    return {
        "checked_at": snapshot["checked_at"],
        "main": snapshot["databases"].get("default"),
        "auth": snapshot["databases"].get("auth"),
        "redis": redis,
        "pruned": pruned,
    }
