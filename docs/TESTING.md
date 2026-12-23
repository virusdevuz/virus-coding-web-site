# Testing Guide

## 1. Test database isolation

Tests use two dedicated PostgreSQL test databases:

- main/TiDB alias → `test_virus_coding_main`
- auth/Neon alias → `test_virus_coding_auth`

Connection pooling is disabled when the process command includes `test`. Cache and Channels use in-memory layers, and email uses locmem. Production tables are never flushed or written by tests.

```powershell
python manage.py test --keepdb -v 2
```

Latest aggregate result: **166 tests passed, 0 failures, 0 errors** against the isolated `test_virus_coding_main` / `test_virus_coding_auth` test databases (not production tables). Repeated environment restarts interrupted monolithic runs, so the suite was executed as four grouped runs (57 + 43 + 53 + 12), followed by a separate re-run of `CertificateAndAdminTests` after the certificate redesign (3/3 passed, including holder display name, issue date and Unicode font checks); all 15 test modules were covered. `--keepdb` reuses test DBs for speed. Create both test databases once if the provider disallows automatic creation. Dropping test DBs after a run is safe.

Playwright Chromium E2E smoke (against a local server):

```powershell
npm install
npx playwright install chromium
npm run test:e2e
```

Latest local result: **3/3 E2E tests passed** (public home, catalog, course detail, lesson, fullstack roadmap, search, language switching persistence across reloads/pages and help/legal/auth pages).

```powershell
python manage.py test tests.test_improvements tests.test_page_smoke tests.test_i18n tests.test_platform --keepdb -v 1
python manage.py test tests.test_auth tests.test_major_features tests.test_learning tests.test_coding --keepdb -v 1
python manage.py test tests.test_google_oauth tests.test_security_websocket tests.test_teacher_applications tests.test_maintenance_mode tests.test_seo tests.test_translation_admin --keepdb -v 1
python manage.py test tests.test_presence --keepdb -v 1
```

Reference-solution audit:

```powershell
python manage.py audit_content --execute-solutions
```

Latest local result: **300/300 reference solutions passed all 900 test cases**, with exact content counts verified.

## 2. Coverage

`tests/test_auth.py`

- registration
- CSRF-enabled forms
- hashed 6-digit code and email verification
- duplicate username/email case-insensitivity
- expiry/attempt limits
- login by email and username
- wrong-password login history
- optional 2FA
- password reset
- Google OAuth redirect/callback, scope/PKCE/state, verified-email auto-link, administrator exclusion, link/unlink and legal pages
- presence WebSocket, Redis TTL, tab dedupe, admin live online list, restart/expiry cleanup and nonstaff rejection
- server monitoring metrics/persistence, private backup dry-run/archive/checksum, teacher class isolation and grading, PWA cache exclusions, announcement audience/dismissal
- Argon2 setting

`tests/test_learning.py`

- quiz PASS threshold (4/5)
- failed quiz does not unlock tasks/next lesson
- next lesson gating
- perfect quiz XP + idempotency
- lesson completion requires theory + quiz + 3 tasks
- course completion/certificate
- lesson bookmarks and personal notes persist on lesson detail and dashboard
- rank transition
- XP idempotency

`tests/test_coding.py`

- Python sandbox execution
- JavaScript Node execution
- SQL per-test fixture execution and read-only query
- locked task rejection
- timeout enforcement
- API authentication and playground run
- browser JavaScript worker compatibility: `require('fs')` stdin shim and editor fallback prelude

`tests/test_platform.py`

- router/aliases
- health endpoints
- 503 maintenance page
- strict outage behavior
- leaderboard privacy and visibility
- game scoring/idempotent XP
- certificate PDF/verification
- admin RBAC
- public profile contact visibility toggle and privacy
- user-focused homepage content with no admin/control-panel references
- practice/community navigation visibility for guests and members
- teacher application submission, admin accept/reject and private passport access
- signup password requirements checklist and live validation
- sitemap/robots, canonical/Open Graph/JSON-LD, Google verification and private-page noindex
- password-reset email link domain and single-use flow
- branded HTML email templates and text alternatives
- daily activity heatmap and six-month retention
- Markdown/XSS sanitization
- CSRF
- security headers/CSP
- login rate limit
- notification mark-read
- English/Russian navigation & fallback
- responsive/a11y CSS contract
- fullstack curriculum: 10 courses with 3 beginner, 3 intermediate and 4 advanced; 5 lessons each; quiz/task payload builders; roadmap groups all levels and shows completed/started progress for signed-in learners
- 30 optional course Capstone coding tasks: all reference solutions pass their sample tests
- Redis fallback cache works when Redis operations raise connection errors
- certificate verification and Telegram/LinkedIn/WhatsApp share links
- fullstack English/Russian translations: all 50 lessons localized, quiz answer alignment, coding task translations and idempotent translation seeding
- chat permission rules, minor safety, XSS escaping, IDOR-ish private room access

`tests/test_improvements.py`

- global search includes quizzes, coding tasks and public chat messages; guest search hides chat
- `?lang=en` language override and `hreflang` alternates
- privacy-friendly PWA install event endpoint and invalid-event rejection
- report site form deduplication, assignment notification and `ReportEvent` history
- teacher gradebook bulk grading, attendance and reusable templates
- spaced-repetition review queue for incorrect quiz answers
- chat @mention notification and private attachment upload/download
- admin bulk user action, audit action filter and role/module matrix
- analytics dashboard funnel/PWA rendering, 180-day purge command and opt-in backup schedule guard

`tests/test_security_websocket.py`

- unauthenticated WebSocket is closed with 4401
- private room permission at service layer

`tests/test_i18n.py`

- all 3 languages render the translated shell with correct `lang` and `dir`
- each language switch POST persists the cookie and redirects safely
- browser `Accept-Language` suggestion does not silently change the default language
- the 503 maintenance page is localized before LocaleMiddleware runs
- authenticated dashboard, settings, editor, games and chat pages render in every language
- settings language form saves the profile language and shows native language names

`tests/test_translation_admin.py`

- admin-only course translation list and editor render
- Uzbek, Russian and English admin tabs list every course with source/missing/partial/complete status, show the admin-translated course name when available, and display per-language translation completeness summary badges
- `audit_translations` management command validates 8,370 field translations per language with 0 missing and 0 code-fence mismatches across all 30 courses
- teacher dashboard course analytics (learners, completed, completion %, lesson count)
- saves course, module, lesson and nested translations to `TranslationEntry` and legacy `CourseTranslation`/`LessonTranslation`, including Uzbek/Russian translations of English-authored courses
- source-language editor is read-only and never saves duplicate source translations
- teacher course create/edit requires and persists the chosen language; admin review/approval preserves it on the published course
- published courses in any language appear in all 3 site languages with source fallback and a missing-translation notice until translated
- site language switching (including the header language form) updates course names on home, catalog, detail and search to the admin-translated title; admin list shows the translated name and original underneath
- student receives 403 on the translation editor

`tests/test_maintenance_mode.py`

- active scheduled maintenance returns the custom 503 page to visitors
- administrators and health endpoints remain accessible during maintenance
- future maintenance does not close the site
- the admin form enables maintenance with a duration and disables it cleanly

## 3. What is mocked vs real

- Real: Django URLs, forms, services, models, DB routing, SQL/Python/JS execution, PDF generation, certificate verification, WebSocket handshake with ASGI.
- Mocked/isolated: external SMTP delivery, Google authorization network exchange, OnlineCompiler submit API, Redis (in-memory for tests), static CDN assets and the browser runner iframe.
- Not mocked: both PostgreSQL schemas and ORM transactions on the configured test DBs.

## 4. Manual smoke checklist

1. Open `/` in Uzbek; no console errors.
2. Switch to English and Russian; nav and CTAs update and the selected language persists.
3. Sign up (with locmem/real SMTP), enter 6-digit code; account becomes verified.
4. Sign in; dashboard shows actual XP/rank.
5. Open a lesson, mark theory, pass 5-question quiz (4/5), complete three coding tasks; next lesson unlocks.
6. Open editor; run and submit Python/JS/SQL code; see test results. A passing task shows the success overlay and returns to the lesson task list automatically.
7. Complete a game level; verify database score/leaderboard.
8. Global chat real-time messages; private request accept flow.
9. Open `/control-panel/` as non-admin → 403; as admin → dashboard.
10. `/health/ready/` → 200; temporarily break DB config → 503 maintenance + auto recovery after repair.
11. Verify certificate QR URL.
12. Check dark/light/system toggle and mobile 390px viewport.

## 5. Manual content-translation checks

- `python manage.py audit_translations` audits all 30 courses and reports **8,370 fields per language with 0 missing and 0 code-fence mismatches** for English and Russian.
- `python manage.py translate_content --language en --language ru` reports 5,769 translated fields per language with no missing groups for the original seed set.
- Course list/detail, lesson, quiz, coding challenge, game, FAQ, leaderboard and dashboard pages render English/Russian `TranslationEntry` content (verified against the live server and Django test client).
- Verification, password-reset and security-alert email templates render in the selected language when rendered under `translation.override`.
- Lesson Markdown fenced code blocks are unchanged after translation (0 fence-count mismatches across 100 lessons).

## 6. Known test caveats

- Cloud test DBs can occasionally drop idle PostgreSQL connections. Tests disable the request-level health middleware (via test settings) and validate health/503 with explicit mocks, avoiding test-suite contamination.
- Gmail SMTP is configured with `4school.uz@gmail.com`; a control-panel test email and a real verification-code email were accepted by SMTP and found in the Gmail inbox. Google OAuth redirect parameters, PKCE/state, mocked callback, account linking and legal pages are covered by automated tests; live production consent remains a post-deploy check.
- Browser Run is validated with local runner assets and manual browser checks; OnlineCompiler submit requires the VPS API key and is exercised through mocked/controlled tests locally.
- Full browser WebSocket message flow is exercised manually against Uvicorn because `runserver` is WSGI-only in this environment.
