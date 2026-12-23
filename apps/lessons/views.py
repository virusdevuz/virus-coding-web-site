from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import strip_tags
from django.views.decorators.http import require_POST
from django.utils.translation import gettext as _

from apps.coding.models import CodeSubmission, CodingTask
from apps.core.seo import lesson_json_ld
from apps.courses.models import Course
from apps.quizzes.models import QuizAttempt
from apps.translations.content import apply_many, apply_translations
from apps.translations.services import localize_course, localize_lesson

from .models import Lesson, UserProgress
from .services import (
    all_coding_tasks_passed,
    ensure_enrollment,
    get_or_create_progress,
    is_lesson_unlocked,
    mark_theory_complete,
    save_lesson_note,
    toggle_lesson_bookmark,
)


def _get_lesson(course_slug, lesson_slug):
    lesson = (
        Lesson.objects.filter(course__slug=course_slug, course__is_published=True, slug=lesson_slug, is_published=True)
        .select_related("course")
        .prefetch_related("translations")
        .first()
    )
    if not lesson:
        raise Http404("Dars topilmadi.")
    return lesson


def lesson_detail(request, course_slug: str, lesson_slug: str):
    lesson = _get_lesson(course_slug, lesson_slug)
    course_localized = localize_course(lesson.course, request.LANGUAGE_CODE)
    if request.user.is_authenticated and not is_lesson_unlocked(request.user.uuid, lesson):
        messages.warning(request, _("Bu dars hali ochilmagan. Avval oldingi darsni yakunlang."))
        return redirect("core:course_detail", slug=lesson.course.slug)
    progress = None
    if request.user.is_authenticated:
        ensure_enrollment(request.user.uuid, lesson.course)
        progress = get_or_create_progress(request.user.uuid, lesson)
    localized = localize_lesson(lesson, request.LANGUAGE_CODE)
    language_code = request.LANGUAGE_CODE
    apply_translations(lesson, ["title", "summary", "content", "objectives", "key_points", "common_mistakes"], language_code)
    apply_translations(lesson.course, ["title", "subtitle", "description"], language_code)
    apply_translations(lesson.previous_lesson, ["title", "summary"], language_code)
    apply_translations(lesson.next_lesson, ["title", "summary"], language_code)
    tasks = list(lesson.coding_tasks.filter(is_published=True).order_by("order"))
    apply_many(tasks, ["title", "description", "hints"], language_code)
    passed_task_ids = set()
    if request.user.is_authenticated:
        passed_task_ids = set(
            CodeSubmission.objects.filter(
                user_uuid=request.user.uuid,
                task__lesson=lesson,
                status=CodeSubmission.Status.PASSED,
            ).values_list("task_id", flat=True)
        )
    quiz_attempt = None
    if request.user.is_authenticated:
        quiz_attempt = QuizAttempt.objects.filter(
            user_uuid=request.user.uuid, quiz__lesson=lesson, completed_at__isnull=False
        ).order_by("-created_at").first()
    previous_lesson = lesson.previous_lesson
    next_lesson = lesson.next_lesson
    lesson_description = " ".join(strip_tags(lesson.summary or lesson.title).split())
    return render(
        request,
        "lessons/detail.html",
        {
            "lesson": lesson,
            "course": lesson.course,
            "course_localized": course_localized,
            "localized": localized,
            "progress": progress,
            "tasks": tasks,
            "passed_task_ids": passed_task_ids,
            "previous_lesson": previous_lesson,
            "next_lesson": next_lesson,
            "quiz_attempt": quiz_attempt,
            "has_quiz": hasattr(lesson, "quiz"),
            "seo_title": f"{lesson.title} — {lesson.course.title} — Virus-Coding",
            "seo_description": lesson_description[:160],
            "seo_json_ld": lesson_json_ld(lesson, lesson.course, lesson_description, request.path),
        },
    )


@login_required
@require_POST
def complete_theory(request, course_slug: str, lesson_slug: str):
    lesson = _get_lesson(course_slug, lesson_slug)
    if not is_lesson_unlocked(request.user.uuid, lesson):
        messages.error(request, _("Bu dars hali ochilmagan."))
        return redirect("core:course_detail", slug=lesson.course.slug)
    progress = mark_theory_complete(request.user.uuid, lesson)
    ensure_enrollment(request.user.uuid, lesson.course)
    if hasattr(lesson, "quiz"):
        messages.success(request, _("Nazariya yakunlandi. Endi 5 savolli testni yeching."))
        return redirect("quizzes:take", course_slug=lesson.course.slug, lesson_slug=lesson.slug)
    messages.success(request, _("Nazariya yakunlandi."))
    return redirect("lessons:detail", course_slug=lesson.course.slug, lesson_slug=lesson.slug)


@login_required
@require_POST
def toggle_bookmark(request, course_slug: str, lesson_slug: str):
    lesson = _get_lesson(course_slug, lesson_slug)
    progress = toggle_lesson_bookmark(request.user.uuid, lesson)
    from apps.dashboard.cache import invalidate_dashboard_cache

    invalidate_dashboard_cache(request.user.uuid)
    if progress.is_bookmarked:
        messages.success(request, _("Dars saqlanganlarga qo‘shildi."))
    else:
        messages.info(request, _("Dars saqlanganlardan olib tashlandi."))
    return redirect("lessons:detail", course_slug=lesson.course.slug, lesson_slug=lesson.slug)


@login_required
@require_POST
def save_note(request, course_slug: str, lesson_slug: str):
    lesson = _get_lesson(course_slug, lesson_slug)
    save_lesson_note(request.user.uuid, lesson, request.POST.get("note", ""))
    from apps.dashboard.cache import invalidate_dashboard_cache

    invalidate_dashboard_cache(request.user.uuid)
    messages.success(request, _("Eslatma saqlandi."))
    return redirect("lessons:detail", course_slug=lesson.course.slug, lesson_slug=lesson.slug)


@login_required
def tasks_view(request, course_slug: str, lesson_slug: str):
    lesson = _get_lesson(course_slug, lesson_slug)
    if not is_lesson_unlocked(request.user.uuid, lesson):
        messages.warning(request, _("Avval oldingi darsni yakunlang."))
        return redirect("core:course_detail", slug=lesson.course.slug)
    progress = get_or_create_progress(request.user.uuid, lesson)
    if not progress.quiz_passed:
        messages.warning(request, _("Coding vazifalar testdan o‘tgandan keyin ochiladi."))
        return redirect("quizzes:take", course_slug=course_slug, lesson_slug=lesson_slug)
    tasks = list(lesson.coding_tasks.filter(is_published=True).order_by("order"))
    language_code = request.LANGUAGE_CODE
    apply_translations(lesson, ["title", "summary"], language_code)
    apply_translations(lesson.course, ["title", "subtitle", "description"], language_code)
    apply_many(tasks, ["title", "description", "hints"], language_code)
    submissions = {}
    for task in tasks:
        latest = CodeSubmission.objects.filter(user_uuid=request.user.uuid, task=task).order_by("-created_at").first()
        submissions[task.pk] = latest
    all_passed = all_coding_tasks_passed(request.user.uuid, lesson)
    return render(
        request,
        "lessons/tasks.html",
        {
            "lesson": lesson,
            "course": lesson.course,
            "progress": progress,
            "tasks": tasks,
            "submissions": submissions,
            "all_passed": all_passed,
        },
    )
