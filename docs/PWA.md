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
Unsupported browsers simply keep the button hidden. Prompt/install/dismiss
events are recorded as privacy-friendly analytics (no IP or user-agent). A new
service worker asks the old controller to skip waiting and reloads once after
activation. No push notification permission is requested automatically.

## Offline lesson snapshot

The lesson page has an **Offline saqlash** button. It stores only the rendered
lesson article locally in `localStorage` after removing forms, scripts, inputs
and other interactive/CSRF-bearing markup. The offline page renders this local
read-only snapshot. It is device-specific and never uploaded to the server.

## Offline limitations

Server-side login, submissions, chat and code execution need connectivity and
the offline page states this explicitly. Public dynamic lesson pages are **not**
cached because they contain per-session CSRF/session markup; instead the
**Offline saqlash** button stores a sanitized read-only lesson snapshot in the
device's `localStorage`. This is a security choice, not a full offline course
download.

## Verification

`collectstatic` with `DEBUG=False`, manifest checks, PWA route tests and browser
Lighthouse/install checks are documented in `docs/TESTING.md` and the final
report. Docker was unavailable locally, so Docker image testing was not claimed.
