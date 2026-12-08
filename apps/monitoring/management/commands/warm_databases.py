from __future__ import annotations

import time

from django.core.management.base import BaseCommand

from apps.monitoring.health import check_redis, fresh_snapshot


class Command(BaseCommand):
    help = "Ping the mandatory databases and Redis, or keep them warm in a loop."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Keep checking until interrupted.")
        parser.add_argument("--interval", type=int, default=45)

    def handle(self, *args, **options):
        while True:
            snapshot = fresh_snapshot()
            redis = check_redis()
            message = (
                f"main={snapshot['databases'].get('default')} "
                f"auth={snapshot['databases'].get('auth')} redis={redis} "
                f"checked_at={snapshot['checked_at']}"
            )
            if snapshot["required_ok"]:
                self.stdout.write(self.style.SUCCESS(message))
                try:
                    from apps.core.views import _platform_stats
                    from apps.leaderboard.services import top_learners

                    _platform_stats()
                    top_learners(5)
                except Exception:
                    pass
            else:
                self.stderr.write(self.style.ERROR(message))
            if not options["loop"]:
                break
            try:
                time.sleep(max(10, options["interval"]))
            except KeyboardInterrupt:
                break
