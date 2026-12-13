from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import AnalyticsEvent

ANALYTICS_RETENTION_DAYS = 180


@shared_task(name="apps.analytics.tasks.purge_old_analytics")
def purge_old_analytics(days: int = ANALYTICS_RETENTION_DAYS) -> dict:
    cutoff = timezone.now() - timedelta(days=max(1, int(days)))
    deleted, _ = AnalyticsEvent.objects.filter(created_at__lt=cutoff).delete()
    return {"cutoff": cutoff.isoformat(), "deleted": deleted}
