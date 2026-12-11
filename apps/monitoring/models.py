from __future__ import annotations

import uuid

from django.db import models


class HealthSnapshot(models.Model):
    id = models.BigAutoField(primary_key=True)
    main_db = models.CharField(max_length=12, default="unknown")
    auth_db = models.CharField(max_length=12, default="unknown")
    redis = models.CharField(max_length=12, default="unknown")
    is_operational = models.BooleanField(default=False)
    checked_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-checked_at"]

    def __str__(self) -> str:
        return f"{self.checked_at:%Y-%m-%d %H:%M} operational={self.is_operational}"


class ServerMetric(models.Model):
    id = models.BigAutoField(primary_key=True)
    cpu_percent = models.FloatField(default=0)
    memory_percent = models.FloatField(default=0)
    disk_percent = models.FloatField(default=0)
    load_1 = models.FloatField(null=True, blank=True)
    load_5 = models.FloatField(null=True, blank=True)
    load_15 = models.FloatField(null=True, blank=True)
    host_uptime_seconds = models.BigIntegerField(default=0)
    app_uptime_seconds = models.BigIntegerField(default=0)
    main_db_latency_ms = models.FloatField(null=True, blank=True)
    auth_db_latency_ms = models.FloatField(null=True, blank=True)
    redis_status = models.CharField(max_length=12, default="unknown")
    celery_worker_status = models.CharField(max_length=12, default="unknown")
    celery_beat_status = models.CharField(max_length=12, default="unknown")
    django_status = models.CharField(max_length=12, default="unknown")
    http_requests = models.PositiveBigIntegerField(default=0)
    http_4xx = models.PositiveBigIntegerField(default=0)
    http_5xx = models.PositiveBigIntegerField(default=0)
    http_avg_ms = models.FloatField(default=0)
    host_metrics_available = models.BooleanField(default=False)
    checked_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-checked_at"]
        indexes = [models.Index(fields=["checked_at"])]

    def __str__(self) -> str:
        return f"{self.checked_at:%Y-%m-%d %H:%M} cpu={self.cpu_percent:.1f}%"


class ErrorEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    path = models.CharField(max_length=500, blank=True)
    method = models.CharField(max_length=10, blank=True)
    status_code = models.PositiveSmallIntegerField(default=500)
    exception_type = models.CharField(max_length=160, blank=True)
    message = models.TextField(blank=True)
    user_uuid = models.UUIDField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status_code", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.status_code} {self.path}"
