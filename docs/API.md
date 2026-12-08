# API & WebSocket Reference

All JSON APIs are same-origin, session/CSRF protected, and return JSON. Session cookie + CSRF token are required for unsafe methods.

## HTTP health

### `GET /health/live/`

Process liveness. 200 even while databases are down.

```json
{"status": "alive", "service": "Virus-Coding"}
```

### `GET /health/ready/`

Readiness; forces a database check. 200 if both aliases are up, 503 otherwise.

### `GET /health/`

Sanitized overall health.

```json
{
  "service": "Virus-Coding",
  "status": "operational",
  "checked_at": "2026-12-06T14:00:00+00:00",
  "databases": {"main": "up", "auth": "up"},
  "redis": "up"
}
```

No hosts, usernames, passwords or SQL are returned.

## Code execution

### `POST /api/coding/run/`

Authenticated, CSRF, rate limited.

```json
{
  "task_id": "optional-uuid",
  "code": "print(2 + 2)",
  "language": "python",
  "input": "optional stdin"
}
```

Without `task_id` this is a playground run. With a task, the task must be unlocked. Returns stdout/stderr, exit code, duration, memory and optional visible-test pass boolean.

### `POST /api/coding/submit/`

```json
{"task_id": "uuid", "code": "...", "language": "..."}
```

Runs all tests on the server. Response includes per-test status; hidden expected outputs are never returned. Passing all tests awards difficulty XP once (backend unique XP reference).

## Games

### `POST /api/games/levels/<level_uuid>/submit/`

```json
{"answer": {"value": "selected option"}, "duration_seconds": 12}
```

The answer shape depends on engine:

- choice/code_pick: `{"value": "A"}`
- fill: `{"value": "h1"}`
- order: `{"value": ["step1", "step2"]}`
- match: `{"value": {"left-id": "right-id"}}`

The server validates correctness; client scores are ignored. XP is awarded only when all levels of the game are complete and only once.

## Notifications

### `GET /api/notifications/unread/`

```json
{"unread": 3}
```

## WebSocket

### `ws://host/ws/chat/<room_slug>/`

Session cookie required. The consumer closes with code `4401` when unauthenticated and `4403` when private room access is forbidden.

Client → server:

```json
{"type": "message", "content": "Salom", "message_type": "text", "code_language": "", "reply_to": null}
{"type": "typing", "is_typing": true}
{"type": "reaction", "message_id": "uuid", "emoji": "👍"}
{"type": "read", "message_id": "uuid"}
```

Server → client events:

- `message`
- `typing`
- `reaction`
- `read`
- `message_updated`
- `message_deleted`
- `error`
- `connected`

All message text is untrusted; clients render it with `textContent` and build code blocks manually. Rate limit, block, mute, room and DB-health checks are enforced server-side.

### `ws://host/ws/notifications/`

Authenticated per-user notification channel. Events have `event: "notification"` plus a sanitized payload and link.

## Error format

```json
{"ok": false, "error": "Human-readable, non-sensitive message"}
```

HTTP 401/403/404/429/503 are used where appropriate.
