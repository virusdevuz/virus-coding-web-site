from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from apps.lessons.models import Lesson
from apps.lessons.services import get_or_create_progress, is_lesson_unlocked
from apps.translations.content import apply_translations, localize_quiz

from .models import Quiz, QuizAttempt
from .services import (
    QuizError,
    attempt_questions,
    due_review_items,
    grade_attempt,
    schedule_review_items,
    start_attempt,
)


def _lesson_quiz(course_slug, lesson_slug):
    quiz = (
        Quiz.objects.filter(
            lesson__course__slug=course_slug,
            lesson__slug=lesson_slug,
            lesson__is_published=True,
            is_published=True,
        )
        .select_related("lesson", "lesson__course")
        .prefetch_related("questions__answers")
        .first()
    )
    if not quiz:
        raise Http404("Test topilmadi.")
    return quiz


@login_required
@require_http_methods(["GET", "POST"])
def review_queue(request):
    from django.utils import timezone

    from .models import ReviewItem

    if request.method == "POST":
        item = (
            ReviewItem.objects.filter(
                pk=request.POST.get("item_id"),
                user_uuid=request.user.uuid,
            )
            .select_related("question")
            .first()
        )
        if not item:
            messages.error(request, _("Takrorlash savoli topilmadi."))
            return redirect("quizzes:review")
        selected_id = request.POST.get("answer_id") or ""
        correct = item.question.answers.filter(pk=selected_id, is_correct=True).exists() if selected_id else False
        schedule_review_items(
            request.user.uuid,
            [{"question": item.question, "is_correct": correct}],
            now=timezone.now(),
        )
        if correct:
            messages.success(request, _("To‘g‘ri! Keyingi takrorlash uzoqroq muddatga belgilandi."))
        else:
            messages.warning(request, _("Noto‘g‘ri. Bu savol ertaga yana takrorlanadi."))
        return redirect("quizzes:review")

    items = list(due_review_items(request.user.uuid)[:20])
    language_code = request.LANGUAGE_CODE
    rows = []
    for item in items:
        question = item.question
        apply_translations(question, ["text", "explanation"], language_code)
        answers = list(question.answers.all())
        for answer in answers:
            apply_translations(answer, ["text"], language_code)
        rows.append({"item": item, "question": question, "answers": answers})
    return render(request, "quizzes/review.html", {"rows": rows})


@login_required
@require_http_methods(["GET", "POST"])
def take_quiz(request, course_slug: str, lesson_slug: str):
    quiz = _lesson_quiz(course_slug, lesson_slug)
    lesson = quiz.lesson
    language_code = request.LANGUAGE_CODE
    localize_quiz(quiz, language_code)
    apply_translations(lesson, ["title", "summary"], language_code)
    apply_translations(lesson.course, ["title", "subtitle", "description"], language_code)
    if not is_lesson_unlocked(request.user.uuid, lesson):
        messages.warning(request, _("Avval oldingi darsni yakunlang."))
        return redirect("core:course_detail", slug=lesson.course.slug)
    progress = get_or_create_progress(request.user.uuid, lesson)
    if not progress.theory_completed:
        messages.warning(request, _("Testdan oldin dars nazariyasini yakunlang."))
        return redirect("lessons:detail", course_slug=lesson.course.slug, lesson_slug=lesson.slug)

    if request.method == "POST":
        attempt_id = request.POST.get("attempt_id")
        attempt = QuizAttempt.objects.filter(pk=attempt_id, user_uuid=request.user.uuid, quiz=quiz).first()
        if not attempt:
            messages.error(request, _("Test urinishi topilmadi. Qayta boshlang."))
            return redirect("quizzes:take", course_slug=course_slug, lesson_slug=lesson_slug)
        selected = {
            str(question_id).replace("q_", ""): request.POST.get(str(question_id), "")
            for question_id in request.POST
            if str(question_id).startswith("q_")
        }
        try:
            result = grade_attempt(request.user.uuid, attempt, selected)
        except QuizError as exc:
            messages.error(request, _(str(exc)))
            return redirect("quizzes:take", course_slug=course_slug, lesson_slug=lesson_slug)
        if result["passed"]:
            messages.success(
                request,
                _("Ajoyib! Natija: %(score)s/%(total)s.")
                % {"score": result["score"], "total": result["total"]},
            )
        else:
            messages.warning(
                request,
                _("Natija: %(score)s/%(total)s. Qayta urinib ko‘ring.")
                % {"score": result["score"], "total": result["total"]},
            )
        return render(
            request,
            "quizzes/result.html",
            {
                "quiz": quiz,
                "lesson": lesson,
                "attempt": result["attempt"],
                "result": result,
                "detail": result["detail"],
            },
        )

    latest = (
        QuizAttempt.objects.filter(
            user_uuid=request.user.uuid, quiz=quiz, completed_at__isnull=False
        )
        .order_by("-created_at")
        .first()
    )
    show_result = latest is not None and request.GET.get("retake") != "1"
    if show_result:
        from .services import result_payload

        result = result_payload(latest)
        return render(
            request,
            "quizzes/result.html",
            {
                "quiz": quiz,
                "lesson": lesson,
                "attempt": latest,
                "result": result,
                "detail": result["detail"],
            },
        )
    attempt = (
        QuizAttempt.objects.filter(
            user_uuid=request.user.uuid, quiz=quiz, completed_at__isnull=True
        )
        .order_by("-created_at")
        .first()
    )
    if not attempt:
        try:
            attempt = start_attempt(request.user.uuid, quiz)
        except QuizError as exc:
            messages.error(request, _(str(exc)))
            return redirect("lessons:detail", course_slug=lesson.course.slug, lesson_slug=lesson.slug)
    questions = attempt_questions(attempt)
    for row in questions:
        apply_translations(row["question"], ["text", "explanation"], language_code)
        for answer in row["answers"]:
            apply_translations(answer, ["text"], language_code)
    return render(
        request,
        "quizzes/take.html",
        {
            "quiz": quiz,
            "lesson": lesson,
            "attempt": attempt,
            "questions": questions,
            "progress": progress,
        },
    )
