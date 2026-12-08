from __future__ import annotations

from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce

from .models import Course


def course_queryset_with_counts():
    """Return courses annotated in one query to avoid N+1 on card listings.

    TiDB's PostgreSQL-compatible endpoint handles correlated subqueries more
    reliably than broad GROUP BY annotations with default ordering, so use
    scalar subqueries here.
    """
    from apps.lessons.models import Enrollment, Lesson

    enrollment_subquery = (
        Enrollment.objects.filter(course_id=OuterRef("pk"))
        .values("course_id")
        .annotate(total=Count("id"))
        .values("total")
    )
    lesson_subquery = (
        Lesson.objects.filter(course_id=OuterRef("pk"), is_published=True)
        .values("course_id")
        .annotate(total=Count("id"))
        .values("total")
    )
    return Course.objects.annotate(
        enrollment_count=Coalesce(Subquery(enrollment_subquery, output_field=IntegerField()), 0),
        lesson_count=Coalesce(Subquery(lesson_subquery, output_field=IntegerField()), 0),
    )
