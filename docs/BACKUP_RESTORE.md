# Backup and restore

## Safety model

- `run_backup` is **dry-run by default**; `--execute` is required to create an
  archive.
- Archives live under `BACKUP_ROOT` (default `backups/`, ignored by Git) and
  never under public media/static. In production mount `BACKUP_ROOT` on a
  private persistent volume/bind; do not rely on the container layer.
- A Redis lock prevents concurrent runs. Free disk is checked before starting.
- Optional Fernet encryption uses `BACKUP_ENCRYPTION_KEY`; the key is never
  included in the archive or Git.
- Database dumps use `pg_dump --format=custom --no-owner`; the URL is passed
  only to the subprocess and never logged or displayed in the admin UI.
- There is no web restore endpoint. Restore is a deliberate CLI operation, not
  an admin button.

## Contents

`manifest.json` records application version, Git commit, timestamp, database
dump metadata, media/config file sizes and SHA256 hashes. The final archive is
also SHA256-checksummed. The archive can contain database dumps, public media,
private media and safe configuration examples; `.env` and credentials are not
included.

## Commands

```bash
python manage.py run_backup --skip-databases          # safe files-only dry run
python manage.py run_backup --execute --kind manual   # actual local backup
python manage.py run_backup --execute --skip-databases
```

The control-panel **Backups** page queues the Celery task
`apps.backups.tasks.run_platform_backup` only after an explicit POST and the
`backups` permission. No Celery Beat schedule is activated by this change; the
owner must schedule daily/weekly/monthly runs during deployment.

## Retention

Defaults: daily 7, weekly 4, monthly 3 (manual 10), configurable through
`BACKUP_DAILY_RETENTION`, `BACKUP_WEEKLY_RETENTION` and
`BACKUP_MONTHLY_RETENTION`. Retention removes both the file and its
`BackupRun` record.

## Restore drill

1. Create a fresh isolated test database.
2. Decrypt the archive outside public directories if encryption is enabled.
3. Verify `manifest.json` and its SHA256 entries.
4. `pg_restore --clean --if-exists --no-owner --dbname=<test-url> auth.dump`
   and the main dump similarly.
5. Run migrations/checks against the isolated database, then verify the app.
6. Never restore to production from the web UI; require an explicit owner
   change window and a pre-restore backup.

Account deletion removes active user rows. A restore can re-introduce old rows;
after any restore, run the normal account-deletion reapply policy or restore
from a backup taken after the deletion. This trade-off is intentional: backups
are point-in-time snapshots and cannot know future deletions.

## Not enabled here

No VPS cron/systemd timer/Celery Beat backup schedule was activated. No
offsite provider is configured or pretended to be working. An encrypted
offsite adapter can be added later with its own minimal credentials.


## Opt-in scheduled backups

Automatic daily backups are **disabled by default**. Set
`BACKUP_SCHEDULE_ENABLED=True` to register the `daily-platform-backup` Celery
beat entry (02:30 Asia/Tashkent). Keep `BACKUP_ROOT` on a persistent volume and
verify `pg_dump` before enabling it. Manual admin-triggered backups remain
available when the schedule is off.
