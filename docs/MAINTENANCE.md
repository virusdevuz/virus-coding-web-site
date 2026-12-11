# Maintenance mode

The existing `SiteSettings` maintenance mode is retained. Administrators can:

- turn it on/off, set a message, start time and end time/duration;
- keep control-panel, auth, health, robots/sitemap, service worker and offline
  page reachable;
- let administrators bypass the maintenance response;
- let the page auto-refresh and return automatically when `maintenance_ends_at`
  passes;
- use HTTP 503 plus `Retry-After` for normal/API requests;
- use `/health/`, `/health/live/` and `/health/ready/` during maintenance.

Emergency disable (no restart):

```bash
python manage.py disable_maintenance --confirm
```

The cache key `site-settings` is invalidated by admin saves and by the command.
Maintenance settings are cached in Redis for 30 seconds in the request
middleware. WebSocket write paths are not used for public presence during an
active maintenance window when the HTTP layer returns 503; Chat consumers should
be treated as requiring a maintenance-aware deployment check before opening new
write operations. No VPS maintenance action is performed by this repository.

SEO: maintenance responses are 503 and no-store, and the maintenance page is not
cached by the service worker.
