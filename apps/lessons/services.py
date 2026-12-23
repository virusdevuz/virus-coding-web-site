from __future__ import annotations

import logging

from django.db import transaction
from django.utils import timezone

from apps.courses.models import Course
from apps.gamification.models import XPTransaction
from apps.gamification.services import award_xp, record_activity
from apps.notifications.services import create_notification

from .models import Enrollment, Lesson, UserProgress

logger = logging.getLogger("apps.lessons.services")


def get_or_create_progress(user_uuid, lesson: Lesson) -> UserProgress:
    progress, _ = UserProgress.objects.get_or_create(
        user_uuid=user_uuid,
        lesson=lesson,
        defaults={"last_accessed_at": timezone.now()},
    )
    UserProgress.objects.filter(pk=progress.pk).update(last_accessed_at=timezone.now())
    return progress


def ensure_enrollment(user_uuid, course: Course) -> Enrollment:
    enrollment, _ = Enrollment.objects.get_or_create(
        user_uuid=user_uuid,
        course=course,
        defaults={"last_accessed_at": timezone.now()},
    )
    Enrollment.objects.filter(pk=enrollment.pk).update(last_accessed_at=timezone.now())
    return enrollment


def is_lesson_unlocked(user_uuid, lesson: Lesson) -> bool:
    previous = (
        Lesson.objects.filter(course=lesson.course, is_published=True, order__lt=lesson.order)
        .order_by("-order")
        .first()
    )
    if not previous:
        return True
    return UserProgress.objects.filter(
        user_uuid=user_uuid, lesson=previous, completed_at__isnull=False
    ).exists()


def mark_theory_complete(user_uuid, lesson: Lesson):
    progress = get_or_create_progress(user_uuid, lesson)
    progress.mark_theory_complete()
    return progress


def toggle_lesson_bookmark(user_uuid, lesson: Lesson) -> UserProgress:
    progress = get_or_create_progress(user_uuid, lesson)
    progress.is_bookmarked = not progress.is_bookmarked
    progress.save(update_fields=["is_bookmarked", "updated_at"])
    return progress


def save_lesson_note(user_uuid, lesson: Lesson, note: str) -> UserProgress:
    progress = get_or_create_progress(user_uuid, lesson)
    progress.note = (note or "").strip()[:4000]
    progress.save(update_fields=["note", "updated_at"])
    return progress


def all_coding_tasks_passed(user_uuid, lesson: Lesson) -> bool:
    from apps.coding.models import CodeSubmission, CodingTask

    required_ids = list(
        CodingTask.objects.filter(lesson=lesson, is_required=True, is_published=True).values_list("id", flat=True)
    )
    if not required_ids:
        return True
    passed_ids = set(
        CodeSubmission.objects.filter(
            user_uuid=user_uuid,
            task_id__in=required_ids,
            status=CodeSubmission.Status.PASSED,
        ).values_list("task_id", flat=True)
    )
    return set(required_ids).issubset(passed_ids)


def update_coding_progress(user_uuid, lesson: Lesson) -> UserProgress:
    progress = get_or_create_progress(user_uuid, lesson)
    passed = all_coding_tasks_passed(user_uuid, lesson)
    progress.coding_completed = passed
    progress.save(update_fields=["coding_completed", "updated_at"])
    maybe_complete_lesson(user_uuid, lesson)
    return progress


def maybe_complete_lesson(user_uuid, lesson: Lesson) -> UserProgress:
    progress = get_or_create_progress(user_uuid, lesson)
    if not (progress.theory_completed and progress.quiz_passed and progress.coding_completed):
        progress.recalculate_completion()
        return progress
    if progress.completed_at:
        return progress
    with transaction.atomic(using="default"):
        progress = UserProgress.objects.select_for_update().get(pk=progress.pk)
        if progress.completed_at:
            return progress
        progress.completed_at = timezone.now()
        progress.save(update_fields=["completed_at", "updated_at"])
        result = award_xp(
            user_uuid,
            lesson.xp_reward,
            XPTransaction.Reason.LESSON_COMPLETE,
            lesson.pk,
            f"Dars yakunlandi: {lesson.title}",
        )
        record_activity(user_uuid, lessons=1, minutes=lesson.estimated_minutes)
        create_notification(
            user_uuid,
            "course",
            "Dars yakunlandi",
            f"{lesson.title} darsi muvaffaqiyatli yakunlandi.",
            f"/lessons/{lesson.course.slug}/{lesson.slug}/",
            {"lesson": str(lesson.pk)},
        )
    maybe_complete_course(user_uuid, lesson.course)
    return progress


def maybe_complete_course(user_uuid, course: Course) -> bool:
    enrollment = ensure_enrollment(user_uuid, course)
    if enrollment.is_completed:
        return True
    lesson_ids = list(course.lessons.filter(is_published=True).values_list("id", flat=True))
    if not lesson_ids:
        return False
    completed = UserProgress.objects.filter(
        user_uuid=user_uuid, lesson_id__in=lesson_ids, completed_at__isnull=False
    ).count()
    if completed < len(lesson_ids):
        return False
    with transaction.atomic(using="default"):
        enrollment = Enrollment.objects.select_for_update().get(pk=enrollment.pk)
        if enrollment.is_completed:
            return True
        enrollment.is_completed = True
        enrollment.completed_at = timezone.now()
        enrollment.save(update_fields=["is_completed", "completed_at", "updated_at"])
        award_xp(
            user_uuid,
            course.xp_reward,
            XPTransaction.Reason.COURSE_COMPLETE,
            course.pk,
            f"Kurs yakunlandi: {course.title}",
        )
        create_notification(
            user_uuid,
            "course",
            "Kurs yakunlandi!",
            f"{course.title} kursini muvaffaqiyatli tugatdingiz. Sertifikatingiz tayyorlanmoqda.",
            "/certificates/",
            {"course": str(course.pk)},
        )
    try:
        from apps.certificates.services import issue_certificate

        from django.contrib.auth import get_user_model

        user = get_user_model().objects.using("auth").filter(pk=user_uuid).first()
        if user:
            issue_certificate(user, course)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Certificate issue failed for course %s: %s", course.pk, type(exc).__name__)
    return True


def course_progress_for_user(user_uuid):
    from django.db.models import Count, Q

    return (
        Enrollment.objects.filter(user_uuid=user_uuid)
        .select_related("course")
        .annotate(
            completed_lessons_count=Count(
                "course__lessons",
                filter=Q(course__lessons__user_progress__user_uuid=user_uuid, course__lessons__user_progress__completed_at__isnull=False),
                distinct=True,
            )
        )
        .order_by("-last_accessed_at")
    )
