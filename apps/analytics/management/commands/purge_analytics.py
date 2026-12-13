from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.analytics.tasks import ANALYTICS_RETENTION_DAYS, purge_old_analytics


class Command(BaseCommand):
    help = "Delete privacy-friendly analytics events older than the retention window."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=ANALYTICS_RETENTION_DAYS)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        from datetime import timedelta

        from django.utils import timezone

        from apps.analytics.models import AnalyticsEvent

        days = max(1, int(options["days"]))
        cutoff = timezone.now() - timedelta(days=days)
        queryset = AnalyticsEvent.objects.filter(created_at__lt=cutoff)
        if options["dry_run"]:
            self.stdout.write(f"Would delete {queryset.count()} analytics events older than {cutoff.isoformat()}.")
            return
        result = purge_old_analytics(days=days)
        self.stdout.write(f"Deleted {result['deleted']} analytics events older than {result['cutoff']}.")
