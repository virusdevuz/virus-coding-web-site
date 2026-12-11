from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.backups.models import BackupRun
from apps.backups.services import BackupError, run_backup


class Command(BaseCommand):
    help = "Create a private backup (dry-run by default) and apply retention."

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Actually create the archive. Without this flag only validates the plan.",
        )
        parser.add_argument(
            "--kind",
            default=BackupRun.Kind.MANUAL,
            choices=BackupRun.Kind.values,
        )
        parser.add_argument(
            "--skip-databases",
            action="store_true",
            help="Do not run pg_dump (useful for an isolated files-only test).",
        )

    def handle(self, *args, **options):
        try:
            result = run_backup(
                kind=options["kind"],
                execute=options["execute"],
                include_databases=not options["skip_databases"],
            )
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(str(result)))
