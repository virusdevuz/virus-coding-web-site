from __future__ import annotations

import json
import logging
import os
import time
from datetime import timedelta
from pathlib import Path

import psutil
from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.utils import timezone

from .health import check_redis, fresh_snapshot
from .models import ErrorEvent, ServerMetric

logger = logging.getLogger("apps.monitoring.metrics")

CACHE_KEY = "monitor:server:current"
CACHE_SECONDS = 25
HISTORY_RETENTION_DAYS = 7
HTTP_BUCKET_TTL = 8 * 24 * 3600


def _safe_percent(value) -> float:
    try:
        return round(max(0.0, min(100.0, float(value))), 1)
    except (TypeError, ValueError):
        return 0.0


def _db_latency(alias: str) -> float | None:
    connection = connections[alias]
    started = time.perf_counter()
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return round((time.perf_counter() - started) * 1000, 1)
    except Exception:  # noqa: BLE001
        return None


def _celery_worker_status() -> str:
    try:
        from config.celery import app

        replies = app.control.ping(timeout=0.35)
        return "up" if replies else "down"
    except Exception:  # noqa: BLE001
        return "unavailable"


def _celery_beat_status() -> str:
    candidates = [
        Path(settings.BASE_DIR) / "celerybeat-schedule",
        Path("/app/celerybeat-schedule"),
    ]
    for path in candidates:
        try:
            age = time.time() - path.stat().st_mtime
            if age <= 180:
                return "up"
        except OSError:
            continue
    return "unavailable"


def _host_metrics() -> tuple[dict, bool]:
    path_value = getattr(settings, "HOST_METRICS_PATH", "")
    if not path_value:
        return {}, False
    try:
        data = json.loads(Path(path_value).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}, False
        return data, True
    except (OSError, ValueError):
        return {}, False


def _http_bucket_key(hour: str, suffix: str) -> str:
    return f"monitor:http:{hour}:{suffix}"


def record_http_request(status_code: int, elapsed_seconds: float) -> None:
    """Record one request in hourly Redis buckets without a database write."""
    try:
        hour = timezone.now().strftime("%Y%m%d%H")
        cache.add(_http_bucket_key(hour, "requests"), 0, timeout=HTTP_BUCKET_TTL)
        cache.incr(_http_bucket_key(hour, "requests"))
        if status_code >= 500:
            cache.add(_http_bucket_key(hour, "5xx"), 0, timeout=HTTP_BUCKET_TTL)
            cache.incr(_http_bucket_key(hour, "5xx"))
        elif status_code >= 400:
            cache.add(_http_bucket_key(hour, "4xx"), 0, timeout=HTTP_BUCKET_TTL)
            cache.incr(_http_bucket_key(hour, "4xx"))
        cache.add(
            _http_bucket_key(hour, "duration_ms"),
            0,
            timeout=HTTP_BUCKET_TTL,
        )
        cache.incr(_http_bucket_key(hour, "duration_ms"), max(0, int(elapsed_seconds * 1000)))
    except Exception as exc:  # noqa: BLE001
        logger.debug("HTTP metrics skipped: %s", type(exc).__name__)


def _http_stats() -> dict:
    now = timezone.now()
    keys = []
    for offset in range(24 * 7):
        hour = (now - timedelta(hours=offset)).strftime("%Y%m%d%H")
        keys.extend(
            [
                _http_bucket_key(hour, "requests"),
                _http_bucket_key(hour, "4xx"),
                _http_bucket_key(hour, "5xx"),
                _http_bucket_key(hour, "duration_ms"),
            ]
        )
    values = cache.get_many(keys)
    requests = four_xx = five_xx = duration = 0
    for offset in range(24 * 7):
        hour = (now - timedelta(hours=offset)).strftime("%Y%m%d%H")
        requests += int(values.get(_http_bucket_key(hour, "requests")) or 0)
        four_xx += int(values.get(_http_bucket_key(hour, "4xx")) or 0)
        five_xx += int(values.get(_http_bucket_key(hour, "5xx")) or 0)
        duration += int(values.get(_http_bucket_key(hour, "duration_ms")) or 0)
    return {
        "requests": requests,
        "4xx": four_xx,
        "5xx": five_xx,
        "avg_ms": round(duration / requests, 1) if requests else 0,
    }


def _history() -> dict:
    now = timezone.now()
    try:
        rows = list(
            ServerMetric.objects.filter(
                checked_at__gte=now - timedelta(days=HISTORY_RETENTION_DAYS)
            )
            .order_by("checked_at")
            .values(
                "checked_at",
                "cpu_percent",
                "memory_percent",
                "disk_percent",
                "main_db_latency_ms",
                "auth_db_latency_ms",
            )
        )
    except Exception:  # noqa: BLE001
        rows = []
    def bucket(minutes: int):
        grouped = {}
        for row in rows:
            when = row["checked_at"]
            age = (now - when).total_seconds() / 60
            if age > minutes:
                continue
            key = when.strftime("%H:%M") if minutes <= 60 else (
                when.strftime("%d.%m") if minutes > 1440 else when.strftime("%H:00")
            )
            item = grouped.setdefault(
                key,
                {
                    "label": key,
                    "cpu": [],
                    "memory": [],
                    "disk": [],
                    "main_ms": [],
                    "auth_ms": [],
                },
            )
            item["cpu"].append(row["cpu_percent"] or 0)
            item["memory"].append(row["memory_percent"] or 0)
            item["disk"].append(row["disk_percent"] or 0)
            if row["main_db_latency_ms"] is not None:
                item["main_ms"].append(row["main_db_latency_ms"])
            if row["auth_db_latency_ms"] is not None:
                item["auth_ms"].append(row["auth_db_latency_ms"])
        return [
            {
                "label": item["label"],
                "cpu": round(sum(item["cpu"]) / len(item["cpu"]), 1),
                "memory": round(sum(item["memory"]) / len(item["memory"]), 1),
                "disk": round(sum(item["disk"]) / len(item["disk"]), 1),
                "main_ms": round(sum(item["main_ms"]) / len(item["main_ms"]), 1)
                if item["main_ms"]
                else None,
                "auth_ms": round(sum(item["auth_ms"]) / len(item["auth_ms"]), 1)
                if item["auth_ms"]
                else None,
            }
            for item in grouped.values()
        ][-60:]

    return {
        "hour": bucket(60),
        "day": bucket(24 * 60),
        "week": bucket(7 * 24 * 60),
    }


def _status(value: float, warning: float, critical: float) -> str:
    if value >= critical:
        return "critical"
    if value >= warning:
        return "warning"
    return "healthy"


def _duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _last_backup():
    try:
        from apps.backups.models import BackupRun

        run = BackupRun.objects.order_by("-started_at").first()
        if not run:
            return None
        return {
            "status": run.status,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "size_bytes": run.total_size,
        }
    except Exception:  # noqa: BLE001
        return None


def collect_server_metrics(force: bool = False) -> dict:
    if not force:
        cached = cache.get(CACHE_KEY)
        if cached:
            return cached
    process = psutil.Process()
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(settings.BASE_DIR))
    host, host_available = _host_metrics()
    cpu_percent = _safe_percent(
        host.get("cpu_percent", psutil.cpu_percent(interval=None))
    )
    memory_percent = _safe_percent(host.get("memory_percent", memory.percent))
    disk_percent = _safe_percent(host.get("disk_percent", disk.percent))
    try:
        load = list(os.getloadavg())
    except (AttributeError, OSError):
        load = [None, None, None]
    host, host_available = _host_metrics()
    snapshot = fresh_snapshot()
    redis_status = check_redis()
    worker_status = _celery_worker_status()
    beat_status = _celery_beat_status()
    django_status = "healthy" if snapshot.get("required_ok") else "critical"
    main_latency = _db_latency("default")
    auth_latency = _db_latency("auth")
    http = _http_stats()
    backup = _last_backup()
    now = timezone.now()
    try:
        since = now - timedelta(hours=24)
        errors_24h = ErrorEvent.objects.filter(created_at__gte=since).count()
        errors_5xx = ErrorEvent.objects.filter(
            created_at__gte=since, status_code__gte=500
        ).count()
    except Exception:  # noqa: BLE001
        errors_24h = errors_5xx = 0
    data = {
        "cpu": cpu_percent,
        "memory": memory_percent,
        "disk": disk_percent,
        "load_1": load[0],
        "load_5": load[1],
        "load_15": load[2],
        "host_uptime": int(time.time() - psutil.boot_time()),
        "app_uptime": int(time.time() - process.create_time()),
        "host_uptime_human": _duration(int(time.time() - psutil.boot_time())),
        "app_uptime_human": _duration(int(time.time() - process.create_time())),
        "app_rss_mb": round(process.memory_info().rss / 1024 / 1024, 1),        "main_db_latency": main_latency,
        "auth_db_latency": auth_latency,
        "redis": redis_status,
        "celery_worker": worker_status,
        "celery_beat": beat_status,
        "django": django_status,
        "http": http,
        "errors_24h": errors_24h,
        "errors_5xx": errors_5xx,
        "host_available": host_available,
        "host": host if host_available else {},
        "backup": backup,
        "checked_at": now.isoformat(),
        "status": {
            "cpu": _status(cpu_percent, 70, 90),
            "memory": _status(memory_percent, 75, 90),
            "disk": _status(disk_percent, 75, 90),
            "django": "healthy" if snapshot.get("required_ok") else "critical",
            "redis": "healthy" if redis_status == "up" else "critical",
            "celery_worker": "healthy" if worker_status == "up" else "warning",
            "celery_beat": "healthy" if beat_status == "up" else "warning",
        },
        "history": _history(),
    }
    cache.set(CACHE_KEY, data, CACHE_SECONDS)
    if cache.add("monitor:server:persist-lock", 1, 60):
        try:
            ServerMetric.objects.create(
                cpu_percent=data["cpu"],
                memory_percent=data["memory"],
                disk_percent=data["disk"],
                load_1=data["load_1"],
                load_5=data["load_5"],
                load_15=data["load_15"],
                host_uptime_seconds=data["host_uptime"],
                app_uptime_seconds=data["app_uptime"],
                main_db_latency_ms=main_latency,
                auth_db_latency_ms=auth_latency,
                redis_status=redis_status,
                celery_worker_status=worker_status,
                celery_beat_status=beat_status,
                django_status=django_status,
                http_requests=http["requests"],
                http_4xx=http["4xx"],
                http_5xx=http["5xx"],
                http_avg_ms=http["avg_ms"],
                host_metrics_available=host_available,
            )
            ServerMetric.objects.filter(
                checked_at__lt=now - timedelta(days=HISTORY_RETENTION_DAYS)
            ).delete()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Server metric persistence skipped: %s", type(exc).__name__)
    return data
