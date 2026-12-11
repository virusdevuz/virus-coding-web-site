# Security Notes

## 1. Implemented controls

### Identity

- Custom UUID user model created before first migration.
- Case-insensitive unique username and email constraints.
- Argon2 is the first password hasher.
- Django passwords validated by similarity, length, common-password and numeric checks.
- Registration rate limiting and honeypot field.
- 6-digit email code:
  - hashed with Django password hasher,
  - 5-minute TTL,
  - 5 attempt maximum,
  - 60-second resend cooldown,
  - invalidated after first successful use,
  - no plaintext code logged or stored.
- Login by username or email with generic errors.
- Five-attempt lockout per identifier/IP with cache + database fallback.
- Suspicious login detection for new IP/UA, with security log and notification.
- Session rotation through Django login; remember-me expiry.
- Optional TOTP 2FA with hashed one-time backup codes and attempt limit.
- Login history and session revocation.
- Logout is POST with CSRF.

### Browser / HTTP

- Django CSRF middleware.
- Strict CSP with per-request nonce, `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'self'`.
- HSTS, HTTPS redirect, secure cookies and proxy SSL header in production.
- `X-Frame-Options: DENY`, `nosniff`, referrer policy, Permissions-Policy.
- Same-origin WebSocket validation by `AllowedHostsOriginValidator`.
- Custom 403/404/500 pages do not disclose secrets or stack traces.
- Server-side authorization on every private object, not just hidden UI.
- Template autoescaping plus sanitised Markdown (`bleach`) and plain-text chat construction.
- Avatar file extension/type/size validation.
- OAuth state validation and PKCE handled by django-allauth; login starts with a CSRF-protected POST, only `openid email profile` is requested, and Google access/refresh tokens are not stored. Administrator accounts cannot be silently auto-linked.
- Presence admin WebSocket is staff-only, guest IDs are validated and only sanitized username/avatar metadata is exposed. Stale presence expires after 30 seconds.
- Teacher classes are filtered by `teacher_uuid`; students can access only their own memberships. Teacher pages never expose email, IP, OAuth tokens or other students' grades.
- Backups are written only under a private `BACKUP_ROOT`, never public media/static; `.env` is excluded, checksums are recorded and optional Fernet encryption uses a key outside the archive. There is no web restore endpoint.
- PWA service worker excludes auth, admin, teacher, dashboard, profile, chat, API, media, notification, certificate, settings, search and health paths from Cache Storage.

### Database

- Two isolated aliases; no cross-database foreign keys.
- SSL PostgreSQL connections.
- Connection pool and explicit health checks.
- Strict mode fails closed with HTTP 503.
- No SQLite app fallback.
- SQL exercise sandbox is separate, in-memory, SELECT-only and never touches production databases.
- Credentials only in `.env` or a secret manager; sanitised health output.

### Chat / community

- Session-authenticated WebSocket only.
- Room membership/block/mute checks server-side.
- Rate limit and duplicate-message guard.
- Spam, suspicious shortened links and possible personal information flagged for moderation.
- Report flow, moderation queue, message deletion, user mute.
- Minor users: private-message requests restricted; cold messaging from/to minors blocked.
- Email, phone and birth date are opt-in public-profile fields controlled by the owner. Passport/teacher documents are never public.

### Code execution

- No direct `exec()`/`eval()` in the Django process/thread.
- Browser Run executes Python (Pyodide), JavaScript (Web Worker) and SQL (SQL.js WASM) inside a sandboxed iframe served from `runner.virusdev.uz`; the runner has a restrictive CSP and `sandbox="allow-scripts"`.
- Run has input/code/output/time limits and never awards XP.
- Server Submit delegates hidden-test evaluation to OnlineCompiler.io's Judge0-compatible API; only an all-tests pass can award XP through idempotent server-side validation.
- Redis enforces submit rate limits and two parallel execution slots; Nginx additionally rate-limits `/api/coding/submit/` and blocks `/api/coding/run`.
- Submitted code/test data may be retained externally for up to 365 days; UI consent and a secrets warning are shown.
- Development fallback: separate process, temporary directory, filtered env, timeout, memory monitor, output limit, process-tree kill. Local execution is rejected when `DEBUG=False`.
- SQL Submit uses an ephemeral SQLite database limited to `SELECT`/`WITH`; SQL Run never touches production databases.
- HTML/CSS preview uses a sandboxed iframe (`sandbox=""`, no same-origin or scripts); it cannot read parent DOM/cookies.

## 2. Deliberate security boundaries and caveats

1. **Browser Run is not OS-level isolation.** The iframe/CSP and runner Nginx limits reduce risk, but Submit evaluation is delegated to OnlineCompiler.io. Do not put secrets or personal data in submitted code.
2. **External submission retention.** OnlineCompiler.io may retain code and test data for up to 365 days; this is disclosed in the editor and legal pages.
2. CSP allows `'unsafe-eval'` because Alpine.js and Monaco evaluate expressions. This is required by the selected front-end libraries; it is not a user-controlled script injection path, but a strict-CSP deployment can replace Alpine with a non-eval build.
3. CDN assets (Monaco, Google Fonts) are allow-listed. To avoid CDN supply-chain risk, vendor them and narrow `CSP_SCRIPT_SRC`/`CSP_FONT_SRC`.
4. SMTP/OAuth credentials are external configuration. OAuth is enabled only when both env values are present; never commit or print the client secret.
5. The app uses session-authenticated WebSockets. Cross-origin websocket origins are checked by AllowedHostsOriginValidator.
6. Strict-mode health checks intentionally trade a brief 503 for never serving stale/fake data. The remote cloud cold start can take longer than the pool timeout; recovery is automatic.
7. Some UI strings and dynamic notification text are currently Uzbek-only; UI shell translations are available for 3 languages. Admin can add content translations.

## 3. Secret handling

- `.env` is ignored by git and Docker context.
- `.env.example` contains only placeholders.
- The database URLs, Gmail app password and OAuth secret are never written in source, migrations, fixtures, tests expected output, logs, health JSON or error pages.
- Test logs and seeded content do not include credentials.
- Rotate any credential that has ever been pasted into a chat, ticket or shared log.

## 4. Reporting

Send security reports via the contact page or a private administrator channel. Do not post tokens, cookies, database URLs, email codes or personal data in the public chat.
