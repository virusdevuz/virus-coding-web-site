# Virus-Coding Architecture

## 1. High-level

Virus-Coding is a modular Django 6 monolith deployed as ASGI. Django REST Framework provides JSON endpoints, while Django templates, HTMX and Alpine.js provide the server-rendered Liquid Glass UI. Django Channels runs over the same ASGI application.

```
Browser / WebSocket
        │
        ▼
  Nginx / Uvicorn (ASGI)
        │
        ├── Django request pipeline
        │   ├── strict database health middleware
        │   ├── security headers / CSP nonce
        │   ├── sessions + locale + auth
        │   └── domain views / DRF APIs
        │
        ├── PostgreSQL wire ──► Neon   (auth alias)
        ├── PostgreSQL wire ──► TiDB   (default alias)
        ├── Redis           ──► cache + channels + Celery broker
        ├── Browser runner  ──► Pyodide / JS Worker / SQL.js WASM at runner.virusdev.uz
        └── OnlineCompiler  ──► server-side hidden-test Submit
```

## 2. Django app boundaries

| App | Responsibility |
|---|---|
| `accounts` | Custom UUID user, profile, email verification, 2FA, OAuth adapters, login history, auth security logs |
| `core` | Home/about/contact/legal/help/search, site settings, audit, reports, Markdown sanitisation, theme/language switching |
| `courses` | Course, translation, module, listing counts |
| `lessons` | Lessons, translations, progression, enrollment |
| `quizzes` | Quiz attempts, server-side grading |
| `coding` | Coding tasks, tests, submissions, sandbox executor, APIs |
| `games` | 15 games, levels, backend scoring |
| `gamification` | XP transactions, ranks, achievements, daily activity |
| `leaderboard` | On-demand leaderboards and privacy filtering |
| `community` | Stack Overflow style Q&A, votes |
| `chat` | Channels consumers, private requests, moderation, messages |
| `notifications` | Persistent in-app notifications + WebSocket push |
| `certificates` | PDF generation, QR verification, revocation |
| `dashboard` | User dashboard, public profile, settings, sessions |
| `control_panel` | Role-based custom administration |
| `translations` | Languages and content translation metadata |
| `monitoring` | Health checks, snapshots, error events |

## 3. Data ownership

### Neon (`DATABASES["auth"]`)

The custom user model and all identity/security tables live in Neon:

- `accounts.User`
- `accounts.UserProfile`
- `accounts.EmailVerification`
- `accounts.LoginHistory`
- `accounts.AuthSecurityLog`
- `accounts.TwoFactorBackupCode`
- Django auth, permissions, sessions, admin, sites
- django-allauth account/socialaccount tables

### TiDB (`DATABASES["default"]`)

All learning and community data lives in TiDB. No `ForeignKey` to the Neon user exists. References are UUID strings:

- Course (with authored `language_code`), CourseSubmission, Module, Lesson, CourseTranslation, LessonTranslation
- Quiz, Question, Answer, QuizAttempt
- CodingTask, TestCase, CodeSubmission
- UserProgress, Enrollment
- UserXP, XPTransaction, Rank, Achievement, UserAchievement, DailyActivity
- Leaderboard queries are derived dynamically; no stale materialised rank table is exposed
- Game, GameLevel, GameResult
- ChatRoom, ChatMembership, Message, etc.
- QuestionPost, QuestionAnswer, Vote
- Notification, Certificate, Report, AuditLog, SiteSettings
- TranslationEntry, Language, HealthSnapshot, ErrorEvent

## 4. Database router

`config.db_router.VirusDatabaseRouter`:

- routes identity app labels and Django auth/session/contenttype/site/socialaccount labels to `auth`;
- routes all application app labels to `default`;
- rejects cross-database relations;
- migrates auth tables only on `auth` and platform tables only on `default`.

Important lifecycle commands:

```bash
python manage.py migrate --database=auth
python manage.py migrate --database=default
```

Never replace either database with SQLite. `check_connections.py` verifies the PostgreSQL wire protocol of both endpoints.

## 5. Authentication

1. Custom `accounts.User` exists before the first migration.
2. Registration creates an inactive user and hashed 6-digit code.
3. Gmail SMTP sends the code; the client never sees whether an email exists.
4. Verify success activates the user and mirrors a verified allauth `EmailAddress`.
5. Login supports username OR email, case-insensitive lookup, rate limiting, suspicious-login alerting and optional TOTP 2FA.
6. Google OAuth uses django-allauth state validation and PKCE, requests only `openid email profile`, stores no access/refresh token, auto-links verified emails to normal accounts and requires explicit password-authenticated linking for administrators. SocialAccount tables are in Neon.
7. Sessions remain database-backed in Neon. Remember-me controls cookie expiry.
8. Account export and delete are self-service. Cross-DB cleanup is explicit in `anonymize_deleted_user`.
9. Real-time presence uses a Redis sorted set plus per-presence tab counters, a 30-second TTL, a 10-second client heartbeat and a staff-only WebSocket. It does not query the database on heartbeat; account deletion removes the presence key and revoked presence entries expire automatically.

## 6. Learning progression

```text
Lesson theory
   ↓
5 randomised quiz questions
   ↓ (4/5 required)
3 coding tasks: Easy / Medium / Hard
   ↓ (all mandatory tasks passed)
Lesson complete → +20 XP
   ↓
Next lesson unlocks
   ↓
All lessons complete → +500 XP → PDF + QR certificate
```

All decisions are server-side. Correct quiz answer flags and hidden coding test expectations are never sent before grading.

## 7. Code execution boundary

The editor never calls `exec()` or `eval()` in Django.

| Language | Browser Run | Server Submit |
|---|---|---|
| Python | Pyodide Web Worker | OnlineCompiler Judge0-compatible |
| JavaScript | dedicated Web Worker | OnlineCompiler Judge0-compatible |
| SQL | SQL.js WASM, in-memory | temporary SQLite `SELECT`/`WITH` via OnlineCompiler |
| HTML/CSS | preview-only iframe | not submitted for XP |

Browser Run loads assets from `static/runner` through `runner.virusdev.uz`; the iframe is `sandbox="allow-scripts"` and the runner has a restrictive CSP. Submit is the only path that can award XP, after all hidden tests pass and idempotent server-side `award_xp()` validation. Local `CODE_EXECUTION_MODE=local` is a DEBUG-only legacy fallback and is rejected when `DEBUG=False`. The local runner strips environment secrets, uses temporary working directories, enforces wall timeout, memory monitoring, output limit and process-tree kill; it is a development safeguard, not a replacement for OS-level isolation.

SQL Run never touches production databases. SQL Submit is limited to `SELECT`/`WITH` in an ephemeral SQLite database; mutation/attach/pragma operations are rejected.

## 8. Real-time layer

Channels uses Redis channel layer.

- `/ws/chat/<room_slug>/` requires authenticated session + room permission.
- `/ws/notifications/` is per-user.
- Consumers verify DB health before writes, enforce socket authentication, rate limits, room membership, block state and moderation rules.
- WebSocket payloads are plain text/JSON; the browser constructs DOM with `textContent`, never raw `innerHTML` for untrusted content.
- Private messages start only with accepted `MessageRequest`. Cold requests involving minors are blocked.

## 9. UI system

- Django templates + HTMX for server-rendered filtering and interaction.
- Alpine.js for nav drawers, dropdowns and small local interactions.
- Custom Liquid Glass design tokens in `static/css/app.css`.
- Responsive breakpoints at 1120/960/720/450 px.
- Light/dark/system mode, CSS variables, reduced motion, skip link and focus-visible states.
- Three UI languages: Uzbek (default), English and Russian; all are LTR.
- Uzbek, English and Russian gettext catalogs cover the application shell and system pages; course/lesson copy is translated per content object in the admin.
- Code and terminal content stays explicitly isolated from surrounding text.
- Long English/Russian translations switch to the mobile navigation drawer at 1120 px to prevent header overflow.

## 10. Performance decisions

- psycopg connection pool shared by request threads.
- Correlated-subquery annotations for course card counts (avoids N+1 on listings).
- Redis caches public home statistics and top learners briefly.
- Health network checks serialized and non-lock-blocking.
- pagination on Q&A, notifications, games, admin tables.
- `select_related`/`prefetch_related` for domain reads.
- Celery beat health snapshots keep cloud compute warm and populate admin monitoring.
- Static/compressed manifest storage in production and cache-busted assets (`ASSET_VERSION`).

## 11. Observability

- `/health/live/`, `/health/ready/`, `/health/`.
- sanitized public health JSON.
- `HealthSnapshot` rows from Celery beat with 30-day retention.
- `ErrorEvent` on 500.
- `AuthSecurityLog` and `LoginHistory` in Neon.
- `AuditLog` in TiDB.
- Rotating `logs/application.log` and `logs/security.log`.
- custom `/control-panel/monitoring/` and `/database-maintenance/`.
