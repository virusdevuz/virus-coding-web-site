from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedUUIDModel
from apps.courses.models import Course


class Certificate(TimeStampedUUIDModel):
    certificate_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    certificate_code = models.CharField(max_length=40, unique=True)
    user_uuid = models.UUIDField(db_index=True)
    username = models.CharField(max_length=150)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name="certificates")
    course_title = models.CharField(max_length=220)
    issued_at = models.DateTimeField(default=timezone.now, db_index=True)
    pdf_file = models.FileField(upload_to="certificates/%Y/%m/", blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.CharField(max_length=300, blank=True)
    verification_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-issued_at"]
        constraints = [
            models.UniqueConstraint(fields=["user_uuid", "course"], name="uniq_user_course_certificate")
        ]

    def __str__(self) -> str:
        return f"{self.certificate_code} — {self.username}"

    @property
    def is_valid(self) -> bool:
        return self.revoked_at is None

    def verification_url(self) -> str:
        from django.conf import settings

        return f"{settings.SITE_URL}/certificates/verify/{self.certificate_id}/"


class CertificateVerificationLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    certificate = models.ForeignKey(Certificate, on_delete=models.CASCADE, related_name="verification_logs")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    verified_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-verified_at"]
