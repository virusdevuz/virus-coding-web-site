# Progressive Web App

## Files

- `/manifest.webmanifest` — installable app metadata and icons.
- `/service-worker.js` — same-origin service worker rendered with hashed static
  URLs.
- `/offline/` — public offline fallback.
- `static/icons/icon-192.png`, `icon-512.png`, `maskable-512.png`.

## Caching policy

Only the offline page, CSS, JS, logo and app icons are precached. Service worker
navigation requests are network-first with an offline fallback; dynamic HTML is
not cached. Requests under `/auth/`, `/accounts/`, `/control-panel/`, `/teacher/`,
`/dashboard/`, `/profile/`, `/chat/`, `/api/`, `/media/`, `/notifications/`,
`/certificates/`, `/settings/`, `/search/` and health endpoints are deliberately
excluded. Login, CSRF tokens, private media, chat, grades and admin responses
never enter Cache Storage. Logout sends a cache-clear message.

## Install and update

`beforeinstallprompt` reveals the header install button on supported browsers.
Unsupported browsers simply keep the button hidden. A new service worker asks
the old controller to skip waiting and reloads once after activation. No push
notification permission is requested automatically.

## Offline limitations

Server-side login, submissions, chat and code execution need connectivity and
the offline page states this explicitly. Public dynamic lesson pages are **not**
cached because they contain per-session CSRF/session markup; this is a security
choice. A future read-only lesson JSON endpoint can provide safe offline lesson
copies without caching authenticated HTML.

## Verification

`collectstatic` with `DEBUG=False`, manifest checks, PWA route tests and browser
Lighthouse/install checks are documented in `docs/TESTING.md` and the final
report. Docker was unavailable locally, so Docker image testing was not claimed.
