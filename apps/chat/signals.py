from __future__ import annotations

from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import MessageAttachment


@receiver(post_delete, sender=MessageAttachment)
def delete_attachment_file(sender, instance, **kwargs):
    if not instance.file:
        return
    try:
        instance.file.storage.delete(instance.file.name)
    except Exception:  # noqa: BLE001
        pass
