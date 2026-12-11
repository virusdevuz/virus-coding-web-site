# Server monitoring

The control-panel **Server monitoring** page collects:

- CPU, RAM, disk, load average, host/application uptime.
- Application/container RSS and Django ASGI health.
- Redis, Celery worker, Celery beat, Neon and TiDB status/latency.
- HTTP request counts, 4xx/5xx and average response time from short-lived
  Redis hourly buckets.
- Recent `ErrorEvent` rows and last backup metadata.

## Caching and storage

`collect_server_metrics()` is cached in Redis for 25 seconds. A bounded
`ServerMetric` history row is written at most once per minute and retained for
seven days. The page polls a staff-only JSON endpoint every 30 seconds, only
while the tab is visible. No monitoring data is written for every request.

## Host vs application

The web container cannot see host resources safely. `HOST_METRICS_PATH` may
point to a read-only JSON collector file. If it is absent, the UI clearly says
host monitoring is unavailable; values are not fabricated. Do not mount the
Docker socket into the web container. A future collector must run separately
with read-only privileges and write a sanitized JSON file.

## Status semantics

`healthy`, `warning`, `critical` and `unavailable` are calculated from
thresholds for CPU/RAM/disk and service health. Critical alerts are shown at
most once per 30 minutes per resource through a Redis lock. The last backup is
shown only if a `BackupRun` record exists.

## Tests

`tests.test_major_features.MonitoringTests` verifies collection/persistence
without contacting production databases. `tests.test_page_smoke` verifies the
staff page renders.
