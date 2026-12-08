from __future__ import annotations

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

IDENTITY_IMAGE_MAX_BYTES = 5 * 1024 * 1024
IDENTITY_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
IDENTITY_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]


def validate_identity_document(upload) -> None:
    if not upload:
        return
    if getattr(upload, "size", 0) > IDENTITY_IMAGE_MAX_BYTES:
        raise ValidationError(_("Pasport rasmi hajmi 5 MB dan oshmasligi kerak."))
    content_type = getattr(upload, "content_type", "")
    if content_type and content_type not in IDENTITY_IMAGE_TYPES:
        raise ValidationError(_("Pasport rasmi JPG, PNG yoki WEBP formatida bo‘lishi kerak."))
