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
- OAuth state validation handled by django-allauth.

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
- Email and phone data are not exposed in public profiles.

### Code execution

- No direct `exec()`/`eval()` in the Django process/thread.
- Development executor: separate process, temporary directory, filtered env, timeout, memory monitor, output limit, process-tree kill.
- Local execution is rejected when `DEBUG=False`.
- Production requires Judge0/other isolated sandbox.
- SQL uses an in-memory database with a SQLite authorizer that denies mutation/attach/pragma and a progress timeout.
- HTML/CSS/JS preview uses sandboxed iframe (`allow-scripts`, no same-origin).
- Inline preview scripts receive the page CSP nonce before being written to `srcdoc`; without the nonce the parent CSP correctly blocks them. The iframe cannot read parent DOM/cookies because `allow-same-origin` is intentionally absent.
- A script created by the preview cannot navigate the parent or access authenticated data; it runs in an opaque origin.

## 2. Deliberate security boundaries and caveats

1. **Local runner is not equivalent to Judge0.** It is only for development; production must set `CODE_EXECUTION_MODE=judge0`.
2. CSP allows `'unsafe-eval'` because Alpine.js and Monaco evaluate expressions. This is required by the selected front-end libraries; it is not a user-controlled script injection path, but a strict-CSP deployment can replace Alpine with a non-eval build.
3. CDN assets (Monaco, Google Fonts) are allow-listed. To avoid CDN supply-chain risk, vendor them and narrow `CSP_SCRIPT_SRC`/`CSP_FONT_SRC`.
4. SMTP/OAuth credentials are external configuration. Until provided, those integrations are intentionally disabled, not faked.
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
