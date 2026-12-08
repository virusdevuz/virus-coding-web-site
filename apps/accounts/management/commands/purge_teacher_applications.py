from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import TeacherApplication

RETENTION_DAYS = 90


class Command(BaseCommand):
    help = "Delete teacher applications (and their private passport images) after three months."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show how many applications would be deleted without deleting them.",
        )

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=RETENTION_DAYS)
        stale = TeacherApplication.objects.filter(created_at__lt=cutoff)
        if options["dry_run"]:
            count = stale.count()
            if options["verbosity"]:
                self.stdout.write(
                    f"Would delete {count} teacher application(s) before {cutoff.isoformat()}."
                )
            return
        deleted = 0
        for application in stale.iterator():
            application.delete()
            deleted += 1
        if options["verbosity"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Deleted {deleted} teacher application(s) before {cutoff.isoformat()}."
                )
            )
