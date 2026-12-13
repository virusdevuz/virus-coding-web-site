from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.certificates.models import Certificate
from apps.courses.models import Course
from apps.gamification.models import DailyActivity
from apps.lessons.models import Enrollment, UserProgress
from apps.quizzes.models import QuizAttempt

from .models import AnalyticsEvent
from .services import event_summary


def dashboard_data(days: int = 30) -> dict:
    now = timezone.now()
    since = now - timedelta(days=days)

    def distinct_users(queryset, field="user_uuid"):
        return queryset.values(field).distinct().count()

    active_1 = distinct_users(DailyActivity.objects.filter(date__gte=timezone.localdate() - timedelta(days=1)))
    active_7 = distinct_users(DailyActivity.objects.filter(date__gte=timezone.localdate() - timedelta(days=7)))
    active_30 = distinct_users(DailyActivity.objects.filter(date__gte=timezone.localdate() - timedelta(days=30)))

    enrolled = Enrollment.objects.count()
    started = distinct_users(UserProgress.objects.all())
    completed_lessons = distinct_users(UserProgress.objects.filter(completed_at__isnull=False))
    quiz_passed = distinct_users(QuizAttempt.objects.filter(passed=True))
    certificates = Certificate.objects.filter(revoked_at__isnull=True).count()

    def rate(value, total):
        return round(value * 100 / total) if total else 0

    funnel = [
        {
            "key": "enrolled",
            "label": "Kursga yozilgan",
            "value": enrolled,
            "percent": rate(enrolled, enrolled),
        },
        {
            "key": "started",
            "label": "Darsni boshlagan",
            "value": started,
            "percent": rate(started, enrolled),
        },
        {
            "key": "completed",
            "label": "Darsni yakunlagan",
            "value": completed_lessons,
            "percent": rate(completed_lessons, enrolled),
        },
        {
            "key": "quiz",
            "label": "Testdan o‘tgan",
            "value": quiz_passed,
            "percent": rate(quiz_passed, enrolled),
        },
        {
            "key": "certificate",
            "label": "Sertifikat olgan",
            "value": certificates,
            "percent": rate(certificates, enrolled),
        },
    ]

    course_rows = list(
        Course.objects.filter(is_published=True).only("title", "slug").order_by("title")[:12]
    )
    courses = []
    for course in course_rows:
        enrolled_count = Enrollment.objects.filter(course=course).count()
        completed_count = Enrollment.objects.filter(course=course, is_completed=True).count()
        courses.append(
            {
                "title": course.title,
                "slug": course.slug,
                "enrolled": enrolled_count,
                "completed": completed_count,
                "completion": rate(completed_count, enrolled_count),
            }
        )
    courses.sort(key=lambda item: item["enrolled"], reverse=True)

    searches = AnalyticsEvent.objects.filter(kind=AnalyticsEvent.Kind.SEARCH, created_at__gte=since)
    return {
        "active": {"day": active_1, "week": active_7, "month": active_30},
        "funnel": funnel,
        "courses": courses,
        "events": event_summary(days),
        "search_total": searches.count(),
        "search_empty": searches.filter(metadata__results=0).count(),
        "search_conversion": rate(searches.exclude(metadata__results=0).count(), searches.count()),
    }
