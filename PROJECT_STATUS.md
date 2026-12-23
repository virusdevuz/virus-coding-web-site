# Virus-Coding — Project Status

**Last updated:** 2026-12-20
**Overall:** Local and VPS full-stack implementations are operational with real Neon + TiDB and Redis. Production uses a browser Run sandbox and OnlineCompiler.io Submit. Google OAuth is implemented and locally verified; live production consent remains a deploy-time check.

---

## 1. Completed features

### Architecture & data

- [x] Django 6 project at repository root.
- [x] Custom UUID `accounts.User` created before first migration.
- [x] Neon PostgreSQL auth alias and TiDB PostgreSQL-wire main alias.
- [x] `config.db_router.VirusDatabaseRouter` with no cross-database FK.
- [x] UUID service-layer references in all TiDB tables.
- [x] Separate auth/main migrations; actual table placement verified.
- [x] psycopg connection pool, `DISABLE_SERVER_SIDE_CURSORS` for TiDB gateway.
- [x] Real `SELECT 1`/`version()` wire check on both databases.
- [x] Strict fail-closed 503 middleware + auto recovery.
- [x] VPS deployment reference: Compose project `virus-coding` at `/home/ubuntu/projects/virus-coding-web-site`, image/storage/vps overlays, app + runner Nginx vhosts, Let's Encrypt reload hooks, read-only avatar bind mount. Production uses Docker Compose only; no host virtualenv/systemd app unit.
- [x] `/health/`, `/health/live/`, `/health/ready/`.

### Authentication

- [x] Register/login/logout.
- [x] Signup password requirements checklist with live strike-through for satisfied rules.
- [x] Responsive hero, navigation and small-screen typography fixed from 320px upward; no horizontal page overflow.
- [x] Password-reset email links honor `SITE_URL` and the request host, including localhost ports.
- [x] Branded HTML emails for password reset, verification codes, security alerts and SMTP tests, with site logo, wordmark, CTA and text alternatives.
- [x] Email/username login, case-insensitive.
- [x] 6-digit hashed email code: 5 min expiry, 60 s resend cooldown, 5 attempts, one-time use.
- [x] Login rate limiting and suspicious-login security alert.
- [x] Remember me, secure show/hide password, strength meter.
- [x] Optional TOTP 2FA + hashed backup codes.
- [x] Password reset / reset confirm.
- [x] Login history and session management.
- [x] Google Allauth OAuth: official button, `openid email profile`, PKCE, state/CSRF, verified-email auto-link, explicit admin linking, connect/disconnect and mocked callback tests.
- [x] Real-time online presence: Redis TTL + tab dedupe, guest/registered counts, heartbeat WebSocket, admin live list (username/avatar), restart-safe multi-worker state (startup never wipes other workers), and account-delete removal.
- [x] Account export and self-delete/anonymisation service.

### Education

- [x] 30 courses (10 frontend, 10 backend, 10 fullstack: 3 beginner, 3 intermediate, 4 advanced); fullstack courses include seeded English and Russian translations for course metadata, lessons, quizzes and coding tasks.
- [x] Every course has an optional complex **Capstone** coding task with deterministic sample tests and English/Russian translations (30 capstone tasks, attached to the final lesson without changing mandatory lesson progression).
- [x] Translation audit command (`python manage.py audit_translations`) validates English/Russian translation coverage and code-fence parity for courses, modules, lessons, quizzes, questions, answers and coding tasks.
- [x] 150 lessons with authored content/examples/key points/mistakes.
- [x] 750 quiz questions, 3000 answer options.
- [x] 450 lesson coding tasks (Easy/Medium/Hard) + 30 optional course Capstone tasks, with 1440 test cases total.
- [x] Idempotent `seed_platform`.
- [x] Progression: theory → quiz (4/5) → coding tasks → lesson/course completion.
- [x] Collision-safe XP transactions.
- [x] 13 ranks (Newbie → Virus Emperor).
- [x] 15 achievements.
- [x] Monaco editor, multiple tabs, preview, fullscreen, autosave, terminal, execution metrics, hints.
- [x] Passing coding submissions show a success overlay and automatically return to the lesson task list.
- [x] Python/JavaScript execution in separate processes; SQL in-memory SELECT sandbox.
- [x] VPS browser runner: Pyodide, JavaScript Web Worker, SQL.js WASM, sandboxed iframe + CSP.
- [x] OnlineCompiler.io Submit with hidden tests, Redis rate/slot limits, output limits and 365-day external retention disclosure.
- [x] Coding XP idempotency across difficulty changes; Run practice never grants XP.

### Community & engagement

- [x] 15 games / 45 levels with backend validation, timer, hints, personal best, game leaderboard.
- [x] Leaderboard: global, weekly, monthly, frontend, backend, fullstack, games, coding.
- [x] Leaderboard podium, current position and privacy opt-out.
- [x] Q&A with tags/categories/search/votes/accepted answer/report/related questions.
- [x] Global chat channels + private requests + accept/reject.
- [x] WebSocket chat with typing, replies, reactions, edit/delete, read receipts, search, @mentions and secure 5 MB private attachments.
- [x] Real-time notification socket, notification list/mark-read.
- [x] Global search across courses, lessons, quizzes, coding tasks, games, Q&A and public chat messages.
- [x] Stable XSS-safe rendering and link/personal-info flagging.
- [x] Minor-safe private messaging defaults.
- [x] Configuration/account deletion and privacy settings.
- [x] Certificate PDF with logo/QR, certificate code and public verification/revocation; share buttons for Telegram, LinkedIn and WhatsApp on valid certificates.

### UI/UX

- [x] Liquid Glass design system: animated aurora/particles, glass panels, blur/refraction layers, neon glow, responsive nav, custom scrollbars.
- [x] Dark/light/system theme with persistence.
- [x] HTMX filters + Alpine.js menus/dropdowns.
- [x] 3-language switcher (Uzbek, English, Russian), browser-language suggestion and Uzbek default.
- [x] Complete 3-language UI catalogs (Uzbek, English, Russian) covering navigation, auth, dashboard, chat, games, leaderboard, legal/help pages and the 503 maintenance page.
- [x] Browser-language detection, persisted settings language form with native language names, and localized JS timestamps.
- [x] Responsive header for long English/Russian translations.
- [x] Auth pages, dashboard, public profile, forms, empty states, skeleton primitives, toasts, modals, paginated tables.
- [x] Public profile details: contact visibility toggle, phone, skills, country, birth date/month-year, rank, certificates, completed courses and bio.
- [x] User-focused homepage overview: who the platform is for, four-step learning journey, complete feature set, certificate/profile results and support links, with no admin/control-panel references.
- [x] Practice and community navigation is hidden from guests and appears after login.
- [x] Teacher cabinet: classes, invite codes, assignments, deadlines, grading, CSV export and class announcements with teacher-level server-side isolation.
- [x] Teacher gradebook with bulk grading, daily attendance register, reusable assignment templates and class completion analytics.
- [x] Teacher course language selection: teachers must choose the authored course language (`uz`, `ru` or `en`); approved courses keep that source language, appear in all 3 site languages immediately while missing translations fall back to the source, and admins translate missing language versions one by one.
- [x] Server monitoring and private backup management: psutil metrics, cached history, Celery/Redis/DB status, SHA256 manifests, optional encryption, retention and an opt-in daily Celery beat schedule (`BACKUP_SCHEDULE_ENABLED`).
- [x] PWA: installable manifest, service worker, offline page, privacy-safe cache exclusions, install analytics and a local read-only offline lesson snapshot.
- [x] Announcement admin: audiences, scheduling, pinning, dismissals and banner delivery.
- [x] Admin navigation: Live users, teachers, classes, announcements, server monitoring, analytics and backups integrated into the existing panel.
- [x] Admin bulk user activation/blocking, audit-log action filters and a role/module permission matrix.
- [x] Report moderation: assignment, `ReportEvent` status history, duplicate/rate-limit protection and a site-issue footer form.
- [x] Privacy-friendly analytics dashboard: DAU/WAU/MAU, learning funnel, course completion, search totals, PWA conversion and 180-day event retention.
- [x] Learning review queue and spaced repetition for incorrect quiz answers.
- [x] Learning UX: per-lesson bookmarks and personal notes on lesson pages, “Saqlangan darslar” panel on the dashboard, and roadmap progress badges (completed / started) for signed-in learners.
- [x] Teacher dashboard now shows per-approved-course analytics: learners count, completed learners, completion percentage and lesson count.
- [x] Redis outage resilience: `RedisFallbackCache` keeps cache reads/writes working through a process-local fallback if Redis is temporarily unavailable.
- [x] Playwright browser E2E smoke suite (`tests/e2e/public.spec.js`) covers home, catalog, course detail, lesson, fullstack roadmap, search, language switching persistence and help/legal/auth pages.
- [x] CI pipeline includes dependency consistency (`pip check`) and static JavaScript syntax checks alongside Django checks, migration drift checks and the test suite.
- [x] Admin control panel shows a 2FA setup reminder to administrators who have not enabled two-factor authentication yet.
- [x] SEO: dynamic `sitemap.xml` and `robots.txt`, canonical URLs, hreflang alternates (`uz`, `en`, `ru`, `x-default`), Open Graph/Twitter metadata, JSON-LD (WebSite, EducationalOrganization, Course, LearningResource, FAQPage), Google Search Console verification, Uzbek SEO copy, and noindex protection for private/admin/chat/API/review pages.
- [x] Six-month daily activity heatmap on profiles with automatic retention cleanup.
- [x] Teacher applications: user form with identity documents, skills, experience, subject and motivation; admin “Ustozlikka nomzodlar” review with accept/reject reasons; automatic teacher access on approval; 3-month DB retention and private passport storage.
- [x] Custom 403/404/500 and 503 maintenance pages; the premium localized 404 includes animated 404 art, search, quick links and a terminal card, and replaces Django's technical page even with `DEBUG=True`.
- [x] `/control-panel/` complete custom admin surface with RBAC.
- [x] Scheduled maintenance mode in the admin panel: enable/disable, start/end datetimes or duration in minutes, custom message, automatic return when the end time passes, and admin/health exemptions.
- [x] Dedicated admin **Tarjima** section with Uzbek, Russian and English language tabs showing all courses in every language (and original name underneath), per-language translation completeness summary badges, per-course translation status (source / missing / partial / complete), and editing of course name, subtitle, description, module, lesson, quiz, question, answer and coding task translations into any of the 3 languages with automatic source-language fallback. Changing the site language updates course names across home, catalog, detail, search, dashboard and certificates to the admin translation.
- [x] `/database-maintenance/` (monitoring permission) and DB health page.
- [x] Footer ostida sayt dizayniga mos katta gradient “VIRUS CODING” wordmark; 320px’dan boshlab responsive, dark/light mavzuda ishlaydi.
- [x] Dark and mobile breakpoints; reduced-motion support.

### Security

- [x] Argon2 password hashing.
- [x] CSRF + CSP nonces + HSTS/secure-cookie production settings.
- [x] Server-side permissions and IDOR checks.
- [x] Rate limiting: login, verification, code execution, chat, contact.
- [x] Upload validation, sanitised Markdown, output limits.
- [x] Secrets only in `.env`/environment.
- [x] Audit and security logs, sanitized error responses.
- [x] No SQLite fallback for application storage.

### Operations

- [x] Dockerfile, Compose, Nginx HTTPS/WebSocket config, Celery worker/beat, CI workflow.
- [x] PowerShell setup/run/backup scripts, Linux backup script.
- [x] Health snapshot Celery task and DB keepalive (worker + beat verified with Redis 8.12.1).
- [x] `check_connections.py` and `audit_content.py` commands.
- [x] `.env.example`, `.gitignore`, docs and README.

## 2. Seed inventory (production DB)

| Content | Count |
|---|---:|
| Courses | 30 |
| Lessons | 150 |
| Quiz questions | 750 |
| Answer options | 3000 |
| Coding tasks | 480 |
| Test cases | 1440 |
| Games | 15 |
| Game levels | 45 |
| Ranks | 13 |
| Achievements | 15 |
| Languages | 3 |
| FAQs | 8 |

Seed command is idempotent and does not create fake users or fake statistics.

## 3. Test and content validation status

Latest aggregate test result: **166 tests passed, 0 failures, 0 errors** on isolated `test_virus_coding_main` / `test_virus_coding_auth` test databases (not production tables). Because repeated environment restarts interrupted monolithic runs, the suite was executed as four grouped runs (57 + 43 + 53 + 12), followed by a separate re-run of the certificate/control-panel tests after the certificate redesign (3/3 passed); every test module is covered. Coverage includes auth and branded email/reset links, 3-language UI/content, learning/quiz/coding/game flows, review queue/spaced repetition, browser runner/OnlineCompiler guards, certificates, chat/Q&A/WebSocket, chat mentions/attachments, account deletion and chat mute expiry, teacher applications/classes/gradebook/attendance/templates, report assignment/events/dedup, global search, hreflang, admin/control-panel RBAC and all panel/content forms, admin bulk actions/audit filters, analytics funnel/PWA install events, scheduled maintenance, health/503 behavior, security/CSRF/XSS, real-time presence/WebSocket restart safety, server monitoring, backups (dry-run), announcements, PWA, and public/member/admin page smoke tests.

Content validation: `python manage.py audit_content --execute-solutions` executed every one of the **300 reference solutions against all 900 test cases with 0 failures** for the original seed set. The seed curriculum now contains **30 courses (10 frontend + 10 backend + 10 fullstack), 150 lessons, 150 quizzes, 750 questions, 480 coding tasks and 1440 test cases**. The 10 new fullstack courses (3 beginner, 3 intermediate, 4 advanced) are validated by `FullStackCurriculumTests` for level distribution, lesson/quiz/task payload builders and fullstack roadmap visibility. Each course also has an optional Capstone coding task whose reference solution passes all three sample tests. Every lesson still has exactly 5 quiz questions and 3 mandatory coding tasks, each mandatory task 3 test cases, and each game 3 levels.

Content translation validation: `python manage.py translate_content --language en --language ru` produced **5,769 translated fields per language** across courses, modules, lessons, quizzes, questions, answers, coding tasks, games, FAQs, ranks and achievements, with **0 missing entries** in a full coverage comparison. All 100 lesson Markdown contents preserved their fenced code blocks (0 fence-count mismatches), and English/Russian pages for the home, course list/detail, lesson, coding challenges, games, help/FAQ, leaderboard, achievements, dashboard and certificates returned HTTP 200 with translated database content. The newer `python manage.py audit_translations` audits all **30 courses / 8,370 fields per language** (including the 30 Capstone tasks) and reported **0 missing and 0 code-fence mismatches** for both English and Russian. Playwright Chromium public E2E smoke passed **3/3** against the local server, covering home, catalog, course detail, lesson, fullstack roadmap, search, language switching persistence and help/legal/auth pages.

Final browser QA passed for:

- login + dashboard;
- preferences POST (daily goal 45 and online-status saved to the database);
- game level submission (`h1` accepted, 100/100, progress 1/3);
- global chat WebSocket message delivery;
- Monaco load, JavaScript run (`Salom, Virus-Coding!`), and HTML preview inline-script execution under the CSP nonce;
- all `/control-panel/` sections plus `/database-maintenance/` as a superuser;
- owner login as `admin` and `/control-panel/` access;
- owner contact details rendered on `/`, `/contact/` and `/about/`;
- `/control-panel/settings/` includes editable owner email, phone, GitHub and website fields;
- site-settings POST persisted and was restored to the original value;
- notifications WebSocket handshakes accepted by Uvicorn;
- Gmail SMTP test email and a real verification-code email delivered to the `4school.uz@gmail.com` inbox.

The temporary `smoke_tester`, `qa_admin` and teacher demo accounts and their learning/chat/game artifacts were removed. A real owner administrator now exists: **`admin` / `virusdev.uz@gmail.com`**, superuser and email-verified. On 2026-12-08 a full user-data reset was executed with `reset_platform --confirm`: all other users, sessions, activity, messages, certificates, notifications, reports and logs were deleted, while all courses, modules, lessons, quizzes, coding tasks, test cases, games and translations were preserved. Only `admin` remains; existing admin sessions were cleared, so a fresh login is required. generated initial password is in the git-ignored `logs/initial_admin_password.txt`; change it immediately after the first login. Owner contact details are shown in the footer, `/contact/` and `/about/`, and are editable in `/control-panel/settings/`.

**Test data safety:** all automated tests use `test_virus_coding_main` and `test_virus_coding_auth`, never production tables. External services are mocked/isolated.

## 4. In progress / partial

- [x] Gmail SMTP configured with `4school.uz@gmail.com` and a working App Password. A control-panel test email and a real verification-code email were accepted by SMTP and found in the Gmail inbox via IMAP.
- [ ] Live production Google OAuth consent on `coding.virusdev.uz` after deploy; local redirect/PKCE/state/callback tests pass.
- [x] Browser runner (Pyodide/Worker/SQL.js) and OnlineCompiler Submit integration present on VPS.
- [x] Database curriculum translation. All 5,769 translatable fields per language (courses, modules, lessons, quizzes, questions, answers, coding tasks, games, FAQs, ranks and achievements) of the original 20 courses are translated into English and Russian and stored in `TranslationEntry`. The 10 fullstack courses are seeded with complete English and Russian translations for course metadata, lessons, quizzes and coding tasks (English course metadata is also stored in `CourseTranslation`). Other new admin-created content must be followed by `python manage.py translate_content --language en --language ru`; native-speaker review of machine output is recommended. Teachers choose an authored course language and admins can translate any course into the missing languages one by one in the 3-tab **Tarjima** section (including English/Russian-authored courses into Uzbek).
- [ ] Cloud DB cold-start UX can show a brief 503 while pooled connections wake suspended compute. Auto-recovery is enabled; a keepalive command/beat is provided.

## 5. Required external configuration / blockers

| Blocker | Impact | Resolution |
|---|---|---|
| Google OAuth production verification | Code and local env are ready; live Google consent must be checked after deploy | Deploy, then complete one consent with the production client; callback `/accounts/google/login/callback/`; credentials only in host `.env` |
| OnlineCompiler API unavailable | Submit (hidden tests) and XP award unavailable; browser Run still works | Configure `CODE_EXECUTION_MODE=judge0`, API URL/key on VPS |
| Redis must be running | Chat, presence, cache, Celery unavailable while down | Start local portable Redis or Compose Redis service |
| Owner admin password rotation | Initial generated password is in a local ignored file | Log in as `admin` (`virusdev.uz@gmail.com`), change the password, then delete `logs/initial_admin_password.txt` |

## 6. Known issues / limitations

1. **Browser Run is not OS-level isolation.** It runs Pyodide, JavaScript workers and SQL.js WASM inside a sandboxed iframe with CSP and runner Nginx limits. Submit evaluation is delegated to OnlineCompiler.io. Never put secrets or personal data into submitted code; external retention can be up to 365 days.
2. **Remote cloud database latency.** Each warm SQL query still costs roughly 170–500 ms because the app runs locally while TiDB and Neon are in US-East / EU-Central. Neon can take 30+ seconds to wake from suspend. Mitigations now include: `cached_db` sessions, 30-minute signal-invalidated user/profile caching, 1-hour public caches for home/courses/games/leaderboard with a 40-minute background refresh, and a 30-second dashboard context cache. First cold loads after a cache reset and heavy control-panel aggregates can still be slower. For a snappy local development experience, point both database URLs at a local PostgreSQL instance, or host the app close to the databases.
3. **Content translation quality.** Courses, modules, lessons, quizzes, questions, answers, coding tasks, games, FAQs, ranks and achievements now have English and Russian machine translations stored in `TranslationEntry`. Native-speaker review is still recommended, and new admin-created content requires re-running `python manage.py translate_content --language en --language ru`; teacher-created courses can also be translated per language in the admin **Tarjima** section.
4. **UI catalogs and emails are machine-assisted translations.** Navigation, forms, system pages, long-form UI copy and verification/password-reset/security-alert emails are covered in all 3 languages. User-generated chat messages, community Q&A and usernames are intentionally not machine-translated. In-app notifications keep the language that was active when they were generated; historical notification rows are not retroactively re-translated.
5. **Alpine.js requires `'unsafe-eval'` in CSP due its expression compiler.** Documented; a CSP-hardened build should use non-eval Alpine or custom JS.
6. **Monaco is CDN-loaded** and allow-listed in CSP. Offline/vendor deployment can self-host it.
7. **No payment system**, not requested.
8. **Public profile contact fields are opt-in.** Email, phone and birth date are visible only when the owner enables contact visibility; passport documents never appear publicly and are served through an owner/admin-only view.
9. **Some admin long-running operations are synchronous** (e.g. course announcement loops) for the small initial user base.

## 7. Verification checklist

- [x] `python manage.py check`
- [x] Migrations generated and applied on both aliases.
- [x] Live Neon connection.
- [x] Live TiDB PostgreSQL-wire connection.
- [x] `scripts/check_connections.py` PostgreSQL wire check.
- [x] Exact seed inventory counts.
- [x] All 300 reference solutions vs 900 hidden test cases.
- [x] Full automated suite: 166/166 passed (grouped runs + certificate redesign re-run).
- [x] Playwright Chromium E2E public smoke: 3/3 passed.
- [x] Browser check: homepage, login, dashboard, chat, editor, game page.
- [x] All 3 languages: shell, auth, dashboard, settings, editor, games, chat.
- [x] Native language names in the settings form; language POST persists cookie/profile.
- [x] Long English/Russian header breakpoint behavior.
- [x] Both `.po` catalogs (English and Russian) compiled with 1,548 entries and no empty msgstr.
- [x] Monaco code render + JavaScript execution.
- [x] HTML preview inline script under sandbox + CSP nonce.
- [x] Settings POST persisted to the database.
- [x] Control-panel GET coverage across all sections.
- [x] Control-panel site-settings POST persisted and restored.
- [x] WebSocket notification handshake.
- [x] Global chat WebSocket message.
- [x] Certificate PDF/verification tests.
- [x] CSRF/security header tests.
- [x] 503 maintenance/strict health mock tests.
- [x] Full auth/login/2FA/email/password reset tests.
- [x] Python/JS/SQL sandbox tests.
- [x] Leaderboard/game/admin/RBAC/translation tests.
- [x] Unauthenticated WebSocket rejection test.
- [x] Temporary QA accounts and artifacts removed.
- [x] Browser Run (Pyodide/Worker/SQL.js) and OnlineCompiler Submit integration synced from VPS.
- [x] Google OAuth automated tests; live production consent pending deploy.
- [x] Celery worker + beat integration with Redis 8.12.1 (task + periodic snapshot verified).
- [ ] First administrator via `python manage.py createsuperuser` (intentionally not seeded).
