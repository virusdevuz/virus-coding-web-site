from __future__ import annotations

from celery import shared_task

from .activity import retention_cutoff
from .models import DailyActivity


@shared_task(name="apps.gamification.tasks.purge_old_activity")
def purge_old_activity() -> dict:
    """Keep only the latest six months of daily activity for every user."""
    cutoff = retention_cutoff()
    deleted, _ = DailyActivity.objects.filter(date__lt=cutoff).delete()
    return {"cutoff": cutoff.isoformat(), "deleted": deleted}
