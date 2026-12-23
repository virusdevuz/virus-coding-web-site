# Database Guide

## 1. Mandatory endpoints

The application is designed for two PostgreSQL-wire databases:

```dotenv
TIDB_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/postgres?sslmode=require
NEON_DATABASE_URL=postgresql://USER:PASSWORD@HOST/neondb?sslmode=require&channel_binding=require
```

- Alias `default` → TiDB Cloud PostgreSQL-compatible endpoint.
- Alias `auth` → Neon PostgreSQL.

No SQLite production fallback exists. A non-PostgreSQL endpoint raises a configuration error. If either endpoint is unreachable, strict mode returns HTTP 503.

## 2. Wire-protocol check

```powershell
python scripts/check_connections.py
```

The script executes `SELECT current_database(), version()` through Django on both aliases. It prints only database name, latency and the first 100 characters of server version. Credentials are never printed.

## 3. Router rules

`config.db_router.VirusDatabaseRouter` implements:

```python
db_for_read(model)  → "auth" for identity apps, "default" for learning apps
db_for_write(model) → same as read
allow_relation(a, b) → only models in the same alias
allow_migrate(db, app_label) → auth labels only on auth; app labels only on default
```

Cross-database `ForeignKey` is intentionally impossible and rejected by design. Use UUID references plus service-layer validation.

## 4. Migrations

Always manage both target databases independently:

```powershell
python manage.py makemigrations
python manage.py migrate --database=auth
python manage.py migrate --database=default
```

The router decides which schema operations actually execute. Django may mark unrelated migrations as applied in a database’s migration table, but it does not create tables for the wrong alias. Do not run a raw `TRUNCATE` or schema reset against production.

Migration policy:

1. Make a backup.
2. Test on dedicated test databases.
3. Apply to auth and default separately.
4. Run `python manage.py check`.
5. Run `/health/ready/` until both are up.
6. Verify startup and health snapshot.

## 5. Test databases

The settings include explicit test names:

- `test_virus_coding_main`
- `test_virus_coding_auth`

```powershell
python manage.py test --keepdb
```

Tests use psycopg’s regular connection path (pooling disabled for tests) and never touch production tables. They are created on the same TiDB/Neon hosts if created by the test runner, or can be created once by an administrator. Dropping them after testing is safe; they contain no production data.

## 6. Health model

`apps.monitoring.health`:

- runs `SELECT 1` on both aliases;
- stores a sanitized snapshot with monotonic timestamp;
- only one request performs a network check; concurrent requests immediately read the last snapshot;
- does not hold a lock while waiting for the network;
- logs only exception class, never URL/password;
- closes a failed connection so the next attempt can reconnect.

Strict middleware:

- exempts `/health/`, `/static/`, `/media/`;
- returns 503 Liquid Glass maintenance for every other request when either alias is down;
- returns JSON 503 for API/XHR;
- `Retry-After` header;
- auto-recovery on next successful check.

## 7. Connection pool

Production uses Django 6’s psycopg pool:

```dotenv
DB_POOL_MIN_SIZE=1
DB_POOL_MAX_SIZE=10
DB_POOL_TIMEOUT=60
DB_POOL_MAX_IDLE=300
DB_POOL_MAX_LIFETIME=1800
```

This reduces cold TLS/PostgreSQL handshakes that can be very slow on cloud endpoints. Test and migration-only subprocesses may bypass pooling via `RUNNING_TESTS`, but production web servers use it.

Cloud databases can suspend idle compute. Keep the DBs warm in production with:

```bash
python -m celery -A config beat -l info
# and/or:
python manage.py warm_databases --loop --interval 45
```

or run the web container’s ASGI keepalive (started automatically in `config/asgi.py`).

## 8. Backup and restore

Backup:

```powershell
.\scripts\backup_databases.ps1
```

Linux:

```bash
bash scripts/backup_databases.sh
```

Restore example:

```bash
pg_restore --clean --if-exists --no-owner --dbname="$NEON_DATABASE_URL" backups/virus-auth-....dump
pg_restore --clean --if-exists --no-owner --dbname="$TIDB_DATABASE_URL" backups/virus-main-....dump
```

Restore is destructive to the target schema. Test it in staging first; never run without a verified backup and an explicit change window.

## 9. Seed

```powershell
python manage.py seed_platform
```

Idempotent seed:

- 30 courses (10 frontend, 10 backend, 10 fullstack)
- 5 lessons per course (150)
- 5 questions per lesson (750)
- 3 coding tasks per lesson (450) + 3 tests each (1350 test cases)
- 1 optional Capstone coding task per course (30) + 3 tests each (90 test cases)
- 15 games / 45 levels
- 13 ranks / 15 achievements / 3 languages
- FAQs, chat rooms, site settings
- English and Russian translations for all 10 fullstack courses (course metadata, 50 lessons with Markdown content, quizzes and coding tasks)

The command uses stable slugs and `get_or_create`; reruns do not duplicate content or destroy user progress. It deliberately does not create fake users or fake statistics.

## 10. TiDB compatibility notes

- TiDB Cloud’s endpoint accepted PostgreSQL wire protocol and parameterised psycopg queries during verification.
- Server-side cursors (`pg_cursors`) are unavailable on the gateway; `DISABLE_SERVER_SIDE_CURSORS=True` is mandatory.
- Broad `GROUP BY` annotations with default model ordering are avoided; correlated scalar subqueries are used for course-card counts.
- SQL exercises are executed in a separate in-memory SQLite sandbox, never against TiDB production.
