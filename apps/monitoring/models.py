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
