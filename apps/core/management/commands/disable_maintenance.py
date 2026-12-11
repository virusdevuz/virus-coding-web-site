from __future__ import annotations

from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.models import SiteSettings


class Command(BaseCommand):
    help = "Emergency switch: disable maintenance mode without restarting the site."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="Actually disable maintenance mode.")

    def handle(self, *args, **options):
        site = SiteSettings.load()
        if not options["confirm"]:
            self.stdout.write(
                f"Maintenance status: {site.maintenance_status}. Re-run with --confirm to disable."
            )
            return
        site.maintenance_enabled = False
        site.maintenance_starts_at = None
        site.maintenance_ends_at = None
        site.save(update_fields=["maintenance_enabled", "maintenance_starts_at", "maintenance_ends_at"])
        cache.delete("site-settings")
        self.stdout.write(self.style.SUCCESS(f"Maintenance disabled at {timezone.now().isoformat()}"))
