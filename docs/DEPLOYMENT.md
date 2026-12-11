# Deployment Guide

## 1. Production checklist

- [ ] Strong `DJANGO_SECRET_KEY` in secret manager
- [ ] `DEBUG=False`
- [ ] Explicit `ALLOWED_HOSTS`
- [ ] HTTPS domain in `CSRF_TRUSTED_ORIGINS`
- [ ] `SEO_BASE_URL` matches the canonical public domain
- [ ] Google Search Console verification token and sitemap submitted
- [ ] `/robots.txt` and `/sitemap.xml` return 200 in production
- [ ] Neon URL with `sslmode=require` / channel binding
- [ ] TiDB PostgreSQL-compatible URL with `sslmode=require`
- [ ] Redis service (private network)
- [ ] Gmail SMTP user + app password
- [ ] Google OAuth client + callback
- [ ] OnlineCompiler URL/key for Submit
- [ ] `runner.virusdev.uz` Nginx vhost + `static/runner` deployment
- [ ] Avatar bind mount `/var/www/virus-coding-avatars` (read-only)
- [ ] Compose overlays (`production`, `image`, `storage`, `vps`)
- [ ] Redis + worker + beat healthy
- [ ] Both DB migrations applied
- [ ] `seed_platform` run once
- [ ] TLS certs under host Let's Encrypt paths (never committed)
- [ ] Nginx/HTTPS enabled
- [ ] Backups scheduled and restore tested
- [ ] `python manage.py check --deploy` reviewed

## 2. Environment

Use `.env.example` as the template. Never commit `.env`. In production set `DJANGO_SETTINGS_MODULE=config.settings.production`.

Recommended:

```dotenv
DEBUG=False
ALLOWED_HOSTS=coding.virusdev.uz
CSRF_TRUSTED_ORIGINS=https://coding.virusdev.uz
SITE_URL=https://coding.virusdev.uz
SEO_BASE_URL=https://coding.virusdev.uz
GOOGLE_SITE_VERIFICATION=
STRICT_DATABASE_MODE=True
DATABASE_HEALTH_CHECK_INTERVAL=10
CODE_EXECUTION_MODE=judge0
CODE_EXECUTION_API_URL=https://api.onlinecompiler.io/api/judge0
CODE_EXECUTION_API_KEY=...
CODE_EXECUTION_MAX_OUTPUT=20000
CODE_EXECUTION_RATE_LIMIT=30
PRIVATE_MEDIA_ROOT=/app/private_media
PRESENCE_BACKEND=auto
PG_DUMP_BIN=pg_dump
BACKUP_ROOT=/app/backups
BACKUP_ENCRYPTION_KEY=
BACKUP_DAILY_RETENTION=7
BACKUP_WEEKLY_RETENTION=4
BACKUP_MONTHLY_RETENTION=3
BACKUP_MIN_FREE_BYTES=209715200
HOST_METRICS_PATH=
```

## 3. Database migrations

Run only after taking a backup:

```bash
python manage.py migrate --database=auth
python manage.py migrate --database=default
python manage.py warm_databases
```

Both databases must be reachable. If TiDB is not PostgreSQL-wire compatible, stop and fix `TIDB_DATABASE_URL`; do not switch to SQLite.

## 4. Docker

Build and start:

```bash
cp .env.example .env
# edit .env
docker compose -p virus-coding up -d --build
docker compose -p virus-coding exec web python manage.py migrate --database=auth
docker compose -p virus-coding exec web python manage.py migrate --database=default
docker compose -p virus-coding exec web python manage.py seed_platform
docker compose -p virus-coding exec web python manage.py warm_databases
docker compose -p virus-coding exec web python manage.py createsuperuser
```

Web, worker and beat run as separate services. Static files are collected by the web container at start. Media and static live in named volumes.

Production with Nginx and the VPS overlays:

```bash
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml \
  up -d --build
```

Nginx config expects host Let's Encrypt paths (never committed):

- `/etc/letsencrypt/live/coding.virusdev.uz/fullchain.pem`
- `/etc/letsencrypt/live/coding.virusdev.uz/privkey.pem`
- `/etc/letsencrypt/live/runner.virusdev.uz/fullchain.pem`
- `/etc/letsencrypt/live/runner.virusdev.uz/privkey.pem`

and proxies WebSocket upgrade to Uvicorn on `127.0.0.1:8001`.

## 5. ASGI

Uvicorn starts `config.asgi:application`, which serves:

- Django HTTP
- Django Channels `/ws/chat/...`
- `/ws/notifications/`
- ASGI lifespan + low-volume database keepalive

Do not use WSGI-only servers for chat.

## 6. Celery

Worker:

```bash
python -m celery -A config worker -l info --concurrency=2
```

Beat:

```bash
python -m celery -A config beat -l info
```

In Compose both are separate services. Beat schedules `apps.monitoring.tasks.persist_health_snapshot`. Celery/Kombu requires Redis 6.2+ (Compose uses Redis 7-alpine); the Windows helper downloads Redis 8.12.1 because the older 5.x Windows port cannot run Celery's Lua scripts.

Windows local:

```powershell
python -m celery -A config worker -l info --pool=solo
python -m celery -A config beat -l info --schedule logs/celerybeat-schedule
```

## 7. Google OAuth

Create a Web application OAuth client in Google Cloud Console.

- Authorized JavaScript origin: `https://coding.virusdev.uz`
- Production redirect URI: `https://coding.virusdev.uz/accounts/google/login/callback/`
- Local redirect URI (optional): `http://127.0.0.1:8000/accounts/google/login/callback/`

Scopes are exactly `openid`, `email` and `profile`. The implementation uses PKCE, allauth state validation, POST-based login initiation and `SOCIALACCOUNT_LOGIN_ON_GET=False`. Google access/refresh tokens are not stored. A verified Google email may auto-link to a normal existing account; administrator/staff accounts must authenticate with a password first and link Google from **Settings → Security**.

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the host `.env` (mode `600`), then restart the web/worker/beat services. If missing, the button is hidden and a setup notice is shown; the platform never pretends it is configured.

### Production deploy commands (prepared, run only after approval)

The VPS reference in [`deploy/vps/README.md`](../deploy/vps/README.md) records the project path as `/home/ubuntu/projects/virus-coding-web-site`. Production runs Django in Docker Compose, not a Python virtualenv/systemd app service. The Compose services are `web`, `worker`, `beat`, `redis` and `nginx` (see `docker-compose.yml` and `docker-compose.vps.yml`).

```bash
cd /home/ubuntu/projects/virus-coding-web-site
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml ps

git pull --ff-only
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml up -d --build --force-recreate web worker beat
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml exec web python manage.py check
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml exec web python manage.py migrate --noinput
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml restart web worker beat
docker compose -p virus-coding \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.image.yml \
  -f docker-compose.storage.yml \
  -f docker-compose.vps.yml exec web python -c "from django.conf import settings; print('google_oauth_enabled=', settings.GOOGLE_OAUTH_ENABLED)"
```

The last command prints only `True`/`False`; it never prints the client secret.

Verify before testing Google consent:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://coding.virusdev.uz/
curl -sS -o /dev/null -w '%{http_code}\n' https://coding.virusdev.uz/privacy/
curl -sS -o /dev/null -w '%{http_code}\n' https://coding.virusdev.uz/terms/
curl -sS -o /dev/null -w '%{http_code}\n' 'https://coding.virusdev.uz/accounts/google/login/?process=login'
```

The last URL should render the branded Google confirmation page (HTTP 200) because login starts with a POST form. Do not use a real Google password in automated tests; the callback exchange is covered by mocked tests.

## 8. Gmail SMTP

Requires a Gmail App Password (2FA must be enabled on the account):

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=...
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL="Virus-Coding <...>"
```

Test from `/control-panel/email/`. Never enable `EMAIL_BACKEND=console` in production.

## 8a. Monitoring, presence and backups
- Run migrations on both aliases before starting the new release. New main-db
  models: `monitoring.ServerMetric`, `backups.BackupRun`, `classrooms.*`,
  `core.Announcement`, `core.AnnouncementDismissal` and report severity fields.
- Presence uses Redis with a 30-second TTL. No new service is required.
- Server monitoring uses psutil inside the web container. Host data is only
  shown if a sanitized read-only `HOST_METRICS_PATH` file is provided; do not
  mount the Docker socket.
- Backup schedules are intentionally **not activated** in this repository.
  Configure daily/weekly/monthly Celery Beat entries or host jobs only after
  verifying retention, encryption key storage and offsite policy.
- `BACKUP_ROOT` must be a persistent private volume or host bind mount. The
  application image cannot guarantee backups survive a container replacement;
  do not place it under public media/static.
- The Docker image now includes `postgresql-client` for `pg_dump`/`pg_restore`.
  Verify with `docker compose ... exec web pg_dump --version` after deploy.
- Manual backup command in the web container (dry-run is default):
  `python manage.py run_backup --skip-databases` then `--execute`.
- Restore has no web endpoint. Use an isolated database first and take a new
  pre-restore backup. Never run `pg_restore` against production from the admin UI.
- PWA `service-worker.js` is a Django view so it can use hashed static URLs;
  after deploy confirm `/service-worker.js`, `/offline/` and
  `/manifest.webmanifest` return 200.

## 9. Code execution

- **Browser Run**: Pyodide (Python), a dedicated Web Worker (JavaScript) and SQL.js WASM (SQL) run inside the `runner.virusdev.uz` sandbox iframe. Run does not grant XP. Assets are deployed from `static/runner/` to `/var/www/virus-coding-runner`.
- **Server Submit**: task submission posts code and test metadata to `https://api.onlinecompiler.io/api/judge0` through the Django API. Hidden tests determine pass/fail and only a pass can award idempotent XP.
- **Rate/slots**: Redis enforces the per-minute submit limit and two parallel execution slots; output is capped by `CODE_EXECUTION_MAX_OUTPUT`.
- **Privacy**: OnlineCompiler may retain submitted code/test data for up to 365 days. The UI asks for confirmation and warns against secrets or personal data.
- **Local fallback**: `CODE_EXECUTION_MODE=local` + `DEBUG=True` uses a separate process/in-memory SQLite for development only. `DEBUG=False` rejects local execution.
- Nginx blocks `/api/coding/run` and rate-limits `/api/coding/submit/`; do not proxy arbitrary execution paths.

## 10. Nginx

Use `deploy/nginx.conf` for the app vhost and `deploy/vps/nginx/virus-runner.conf` for the runner. The app vhost includes:

- HTTP→HTTPS redirect
- HTTP/2, TLS 1.2/1.3
- HSTS
- `/media/avatars/` resolved from the read-only `/var/www/virus-coding-avatars` bind mount; all other `/media/` paths return 404
- `/api/coding/submit/` request/connection limits
- WebSocket proxy for `/ws/`
- websocket upgrade handling
- static/media aliases
- rate limits for auth and code APIs
- health endpoint routing

Delete `.dockerignore` rules if you deliberately need tests/docs in the runtime image.

## 11. Health & monitoring

- Liveness: `/health/live/`
- Readiness: `/health/ready/`
- Full sanitized: `/health/`
- CI/Docker healthchecks use live readiness; database failure returns 503.
- Custom panel: `/control-panel/monitoring/`, `/database-maintenance/`.

## 12. Backups

Use `scripts/backup_databases.ps1` or `.sh`. Restore drills should run in staging. A backup is not verified until a restore succeeds.

## 13. CI

`.github/workflows/ci.yml` runs Django checks, migration drift check, and the full test suite using local PostgreSQL services and Redis. It does not require cloud credentials and does not modify production data. A deployment workflow can be added with environment-protected secrets; do not put DB URLs or OAuth secrets into workflow YAML.
