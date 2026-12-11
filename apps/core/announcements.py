from __future__ import annotations

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from .models import Announcement, AnnouncementDismissal

CACHE_KEY = "announcements:active"
CACHE_SECONDS = 30


def active_announcements() -> list[Announcement]:
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    now = timezone.now()
    items = list(
        Announcement.objects.filter(is_published=True)
        .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        .order_by("-is_pinned", "-created_at")[:100]
    )
    cache.set(CACHE_KEY, items, CACHE_SECONDS)
    return items


def invalidate_cache() -> None:
    cache.delete(CACHE_KEY)


def _matches_audience(item: Announcement, user) -> bool:
    audience = item.audience
    if audience == Announcement.Audience.ALL:
        return True
    if not getattr(user, "is_authenticated", False):
        return False
    if audience == Announcement.Audience.REGISTERED:
        return True
    if audience == Announcement.Audience.STUDENTS:
        return getattr(user, "role", "") == "student"
    if audience == Announcement.Audience.TEACHERS:
        return getattr(user, "role", "") == "teacher"
    if audience == Announcement.Audience.CLASS and item.class_group_uuid:
        from apps.classrooms.models import ClassMembership

        return ClassMembership.objects.filter(
            class_group_id=item.class_group_uuid, student_uuid=user.uuid
        ).exists()
    if audience == Announcement.Audience.COURSE and item.course_uuid:
        from apps.lessons.models import Enrollment

        return Enrollment.objects.filter(
            course_id=item.course_uuid, user_uuid=user.uuid
        ).exists()
    return False


def dismissed_ids(request) -> set:
    user = getattr(request, "user", None)
    query = AnnouncementDismissal.objects.all()
    if user and user.is_authenticated:
        query = query.filter(user_uuid=user.uuid)
    else:
        session_key = getattr(getattr(request, "session", None), "session_key", "") or ""
        if not session_key:
            return set()
        query = query.filter(session_key=session_key)
    return set(query.values_list("announcement_id", flat=True))


def for_request(request) -> list[Announcement]:
    items = [
        item
        for item in active_announcements()
        if _matches_audience(item, getattr(request, "user", None))
    ]
    if not items:
        return []
    dismissed = dismissed_ids(request)
    return [item for item in items if item.pk not in dismissed]


def dismiss(request, announcement: Announcement) -> None:
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        AnnouncementDismissal.objects.get_or_create(
            announcement=announcement,
            user_uuid=user.uuid,
            defaults={"session_key": ""},
        )
    else:
        session = getattr(request, "session", None)
        if session and not session.session_key:
            session.save()
        session_key = getattr(session, "session_key", "") or ""
        if session_key:
            AnnouncementDismissal.objects.get_or_create(
                announcement=announcement,
                session_key=session_key,
                defaults={"user_uuid": None},
            )
