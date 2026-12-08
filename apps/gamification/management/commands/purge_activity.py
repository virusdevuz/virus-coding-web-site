from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.gamification.activity import retention_cutoff
from apps.gamification.models import DailyActivity


class Command(BaseCommand):
    help = (
        "Remove daily activity rows outside the current six-month window. "
        "Each new half-year starts fresh while the heatmap keeps the latest six months."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show how many rows would be deleted without deleting them.",
        )

    def handle(self, *args, **options):
        cutoff = retention_cutoff()
        stale = DailyActivity.objects.filter(date__lt=cutoff)
        if options["dry_run"]:
            count = stale.count()
            if options["verbosity"]:
                self.stdout.write(f"Would delete {count} activity row(s) before {cutoff.isoformat()}.")
            return
        deleted, _ = stale.delete()
        if options["verbosity"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Deleted {deleted} activity row(s) before {cutoff.isoformat()}."
                )
            )
