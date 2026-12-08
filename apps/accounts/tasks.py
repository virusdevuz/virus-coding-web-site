from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import TeacherApplication

RETENTION_DAYS = 90


@shared_task(name="apps.accounts.tasks.purge_teacher_applications")
def purge_teacher_applications() -> dict:
    """Keep teacher applications for three months, then remove them and their files."""
    cutoff = timezone.now() - timedelta(days=RETENTION_DAYS)
    deleted = 0
    for application in TeacherApplication.objects.filter(created_at__lt=cutoff).iterator():
        application.delete()
        deleted += 1
    return {"cutoff": cutoff.isoformat(), "deleted": deleted}
