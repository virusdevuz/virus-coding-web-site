# Real-time online presence

## Architecture

- `/ws/presence/` is the client heartbeat socket for every browser tab.
- `/ws/admin/presence/` is the staff-only admin socket.
- Redis stores `presence:active` (sorted set scored by expiry), per-presence
  metadata/tab counters and daily unique/peak counters.
- Heartbeat interval: 10 seconds. Presence TTL: 30 seconds.
- The server never queries the database on a heartbeat. A registered user's
  username/avatar is queried once when the socket connects.

## Deduplication

Registered users use `user:<uuid>`; guests use a random ID stored in
`localStorage` and shared between tabs. A tab counter means the presence is
removed only when the last tab disconnects.

## Offline detection

Normal disconnect removes presence immediately. A crashed tab, browser close,
network loss or powered-off device stops heartbeats; Redis expiry plus the
admin consumer's five-second prune marks it offline within approximately 30
seconds. Browser background-throttling can add a few seconds; it is not
presented as exact to the second.

## Admin availability

The admin card shows registered users, guests, unique visitors today and peak
concurrent users, with username/avatar/last heartbeat and a username search.
If Redis/presence is unavailable the card says **Monitoring mavjud emas**
instead of showing a false zero.

## Restart and account deletion

ASGI lifespan does **not** clear active/meta/tab keys. With multiple ASGI
workers or rolling container restarts, clearing Redis at startup would erase
live users owned by another worker. Stale entries expire through the 30-second
TTL; the admin consumer prunes expired sorted-set members every five seconds.
Only the explicit test/management reset helper clears state. Account deletion
triggers `post_delete` presence removal and a short revocation marker prevents
an already-open socket from re-registering.

## Tests

`python manage.py test tests.test_presence tests.test_major_features` covers
tab dedupe, TTL expiry, admin update, heartbeat, reset, permissions and
account-delete cleanup. Tests use the in-memory presence backend; the Redis
backend was additionally smoke-tested against a temporary local Redis.
