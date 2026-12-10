from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import TeacherApplication, UserProfile
from .user_cache import invalidate_user_cache

User = get_user_model()


@receiver(post_save, sender=User)
def ensure_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.using("auth").get_or_create(user=instance)
    else:
        UserProfile.objects.using("auth").get_or_create(user=instance)
    invalidate_user_cache(instance.pk)


@receiver(post_delete, sender=User)
def invalidate_deleted_user(sender, instance, **kwargs):
    invalidate_user_cache(instance.pk)
    try:
        from apps.presence.services import forget_user

        forget_user(instance.pk)
    except Exception:  # noqa: BLE001
        pass


@receiver(post_save, sender=UserProfile)
def invalidate_user_profile(sender, instance, **kwargs):
    invalidate_user_cache(instance.user_id)


@receiver(post_delete, sender=UserProfile)
def invalidate_deleted_user_profile(sender, instance, **kwargs):
    invalidate_user_cache(instance.user_id)


@receiver(post_delete, sender=TeacherApplication)
def delete_teacher_application_documents(sender, instance, **kwargs):
    for document in (instance.passport_front, instance.passport_back):
        if not document or not document.name:
            continue
        try:
            document.storage.delete(document.name)
        except Exception:  # noqa: BLE001
            pass
