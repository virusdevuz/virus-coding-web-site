from __future__ import annotations

import logging

from celery import shared_task

from .services import BackupError, run_backup

logger = logging.getLogger("apps.backups")


@shared_task(
    bind=True,
    name="apps.backups.tasks.run_platform_backup",
    acks_late=True,
    time_limit=7200,
    soft_time_limit=6900,
    max_retries=1,
)
def run_platform_backup(self, kind="manual", triggered_by_uuid=None):
    try:
        return run_backup(
            kind=kind,
            execute=True,
            include_databases=True,
            triggered_by_uuid=triggered_by_uuid,
        )
    except BackupError as exc:
        logger.warning("Backup failed: %s", type(exc).__name__)
        raise
