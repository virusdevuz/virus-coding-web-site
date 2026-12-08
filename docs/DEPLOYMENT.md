# Deployment Guide

## 1. Production checklist

- [ ] Strong `DJANGO_SECRET_KEY` in secret manager
- [ ] `DEBUG=False`
- [ ] Explicit `ALLOWED_HOSTS`
- [ ] HTTPS domain in `CSRF_TRUSTED_ORIGINS`
- [ ] Neon URL with `sslmode=require` / channel binding
- [ ] TiDB PostgreSQL-compatible URL with `sslmode=require`
- [ ] Redis service (private network)
- [ ] Gmail SMTP user + app password
- [ ] Google OAuth client + callback
- [ ] Judge0 URL/key for code execution
- [ ] Redis + worker + beat healthy
- [ ] Both DB migrations applied
- [ ] `seed_platform` run once
- [ ] TLS certs under `deploy/certs`
- [ ] Nginx/HTTPS enabled
- [ ] Backups scheduled and restore tested
- [ ] `python manage.py check --deploy` reviewed

## 2. Environment

Use `.env.example` as the template. Never commit `.env`. In production set `DJANGO_SETTINGS_MODULE=config.settings.production`.

Recommended:

```dotenv
DEBUG=False
ALLOWED_HOSTS=virus-coding.uz
CSRF_TRUSTED_ORIGINS=https://virus-coding.uz
SITE_URL=https://virus-coding.uz
STRICT_DATABASE_MODE=True
DATABASE_HEALTH_CHECK_INTERVAL=10
CODE_EXECUTION_MODE=judge0
CODE_EXECUTION_API_URL=https://judge0.example.com
CODE_EXECUTION_API_KEY=...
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
docker compose up -d --build
docker compose exec web python manage.py migrate --database=auth
docker compose exec web python manage.py migrate --database=default
docker compose exec web python manage.py seed_platform
docker compose exec web python manage.py warm_databases
docker compose exec web python manage.py createsuperuser
```

Web, worker and beat run as separate services. Static files are collected by the web container at start. Media and static live in named volumes.

Production with Nginx:

```bash
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --build
```

Nginx config expects:

- `deploy/certs/fullchain.pem`
- `deploy/certs/privkey.pem`

and proxies WebSocket upgrade to Uvicorn.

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

Create a Web application Client ID. Redirect URI:

- local: `http://127.0.0.1:8000/auth/social/google/login/callback/`
- production: `https://your-domain.example/auth/social/google/login/callback/`

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then restart. If missing, the button is hidden and a setup notice is shown; the platform never pretends it is configured.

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

## 9. Code execution

- Local Windows: `CODE_EXECUTION_MODE=local` + `DEBUG=True`.
- Production: set `judge0` and provide URL/key. The executor maps Python and JavaScript to Judge0 language IDs, disables network and enforces CPU/memory limits.
- SQL tasks are executed in a separate in-memory sandbox on the app host.
- If Judge0 is unavailable the API returns a controlled 503; it does not fall back to executing code in Django.

## 10. Nginx

Use `deploy/nginx.conf`. It includes:

- HTTP→HTTPS redirect
- HTTP/2, TLS 1.2/1.3
- HSTS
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
