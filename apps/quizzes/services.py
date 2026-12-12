from __future__ import annotations

import logging

from django.db import transaction
from django.utils import timezone, translation

from apps.coding.models import CodeSubmission, CodingTask
from apps.gamification.models import XPTransaction
from apps.gamification.services import award_xp, record_activity
from apps.notifications.services import create_notification
from apps.lessons.models import Lesson, UserProgress
from apps.lessons.services import get_or_create_progress, is_lesson_unlocked, maybe_complete_lesson
from apps.translations.content import apply_translations

from .models import Answer, Question, Quiz, QuizAttempt, ReviewItem, random_attempt_orders

logger = logging.getLogger("apps.quizzes.services")


class QuizError(Exception):
    pass


def start_attempt(user_uuid, quiz: Quiz) -> QuizAttempt:
    if not quiz.is_published:
        raise QuizError("Test mavjud emas.")
    if not is_lesson_unlocked(user_uuid, quiz.lesson):
        raise QuizError("Avval oldingi darsni yakunlang.")
    progress = get_or_create_progress(user_uuid, quiz.lesson)
    if not progress.theory_completed:
        raise QuizError("Testni boshlashdan oldin dars nazariyasini yakunlang.")
    question_order, answer_orders = random_attempt_orders(quiz)
    if len(question_order) != 5:
        raise QuizError("Testda aynan 5 ta savol bo‘lishi kerak.")
    attempt = QuizAttempt.objects.create(
        user_uuid=user_uuid,
        quiz=quiz,
        question_order=question_order,
        answer_orders=answer_orders,
        total_questions=len(question_order),
        started_at=timezone.now(),
    )
    progress.last_accessed_at = timezone.now()
    progress.save(update_fields=["last_accessed_at", "updated_at"])
    return attempt


def attempt_questions(attempt: QuizAttempt):
    questions = {
        str(q.pk): q
        for q in Question.objects.filter(quiz=attempt.quiz).prefetch_related("answers")
    }
    ordered = []
    for qid in attempt.question_order:
        question = questions.get(str(qid))
        if not question:
            continue
        answers_map = {str(a.pk): a for a in question.answers.all()}
        answers = [answers_map[aid] for aid in attempt.answer_orders.get(str(qid), []) if aid in answers_map]
        ordered.append({"question": question, "answers": answers})
    return ordered


def schedule_review_items(user_uuid, detail, now=None):
    """Queue wrong answers for spaced repetition; extend intervals on success."""
    from datetime import timedelta

    now = now or timezone.now()
    for item in detail:
        question = item.get("question")
        if not question:
            continue
        review = ReviewItem.objects.filter(user_uuid=user_uuid, question=question).first()
        if item.get("is_correct"):
            if not review:
                continue
            review.interval_days = min(30, max(1, review.interval_days * 2))
            review.correct_streak += 1
            review.last_reviewed_at = now
            review.due_at = now + timedelta(days=review.interval_days)
            review.save(update_fields=["interval_days", "correct_streak", "last_reviewed_at", "due_at", "updated_at"])
        else:
            ReviewItem.objects.update_or_create(
                user_uuid=user_uuid,
                question=question,
                defaults={
                    "due_at": now + timedelta(days=1),
                    "interval_days": 1,
                    "correct_streak": 0,
                },
            )


def due_review_items(user_uuid):
    return (
        ReviewItem.objects.filter(user_uuid=user_uuid, due_at__lte=timezone.now())
        .select_related("question__quiz__lesson__course")
        .prefetch_related("question__answers")
        .order_by("due_at")
    )


def grade_attempt(user_uuid, attempt: QuizAttempt, selected: dict) -> dict:
    if attempt.user_uuid != user_uuid:
        raise QuizError("Bu test urinishi sizga tegishli emas.")
    if attempt.completed_at:
        return result_payload(attempt)
    questions = {str(q.pk): q for q in Question.objects.filter(quiz=attempt.quiz).prefetch_related("answers")}
    correct = 0
    detail = []
    selected_clean = {}
    language_code = translation.get_language() or "uz"
    for qid in attempt.question_order:
        question = questions.get(str(qid))
        if not question:
            continue
        apply_translations(question, ["text", "explanation"], language_code)
        for answer in question.answers.all():
            apply_translations(answer, ["text"], language_code)
        selected_id = str(selected.get(str(qid), "")).strip()
        allowed = set(attempt.answer_orders.get(str(qid), []))
        if selected_id and selected_id not in allowed:
            raise QuizError("Yuborilgan javob varianti ushbu savolga tegishli emas.")
        correct_answer = question.answers.filter(is_correct=True).first()
        is_correct = bool(selected_id and correct_answer and selected_id == str(correct_answer.pk))
        if is_correct:
            correct += 1
        selected_clean[str(qid)] = selected_id
        detail.append(
            {
                "question": question,
                "selected_id": selected_id,
                "correct_id": str(correct_answer.pk) if correct_answer else "",
                "is_correct": is_correct,
                "explanation": question.explanation,
            }
        )
    with transaction.atomic(using="default"):
        attempt = QuizAttempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt.completed_at:
            return result_payload(attempt)
        attempt.selected_answers = selected_clean
        attempt.score = correct
        attempt.passed = correct >= attempt.quiz.pass_score
        attempt.completed_at = timezone.now()
        attempt.duration_seconds = max(0, int((attempt.completed_at - attempt.started_at).total_seconds()))
        attempt.save(
            update_fields=[
                "selected_answers",
                "score",
                "passed",
                "completed_at",
                "duration_seconds",
                "updated_at",
            ]
        )
        progress = get_or_create_progress(user_uuid, attempt.quiz.lesson)
        progress.quiz_passed = progress.quiz_passed or attempt.passed
        progress.best_quiz_score = max(progress.best_quiz_score, correct)
        progress.save(update_fields=["quiz_passed", "best_quiz_score", "updated_at"])
        schedule_review_items(user_uuid, detail)
        if attempt.passed:
            xp_result = award_xp(
                user_uuid,
                attempt.quiz.xp_reward,
                XPTransaction.Reason.QUIZ_PASS,
                attempt.quiz.pk,
                f"Test o‘tildi: {attempt.quiz.title}",
            )
            if correct == attempt.total_questions:
                award_xp(
                    user_uuid,
                    25,
                    XPTransaction.Reason.QUIZ_PERFECT,
                    attempt.quiz.pk,
                    f"Perfect test: {attempt.quiz.title}",
                )
            attempt.xp_awarded = attempt.quiz.xp_reward + (25 if correct == attempt.total_questions else 0)
            attempt.save(update_fields=["xp_awarded", "updated_at"])
            record_activity(user_uuid, quizzes=1)
            create_notification(
                user_uuid,
                "quiz",
                "Test yakunlandi",
                f"{attempt.quiz.lesson.title}: {correct}/5 to‘g‘ri javob. Coding vazifalar ochildi.",
                f"/lessons/{attempt.quiz.lesson.course.slug}/{attempt.quiz.lesson.slug}/tasks/",
            )
            maybe_complete_lesson(user_uuid, attempt.quiz.lesson)
        else:
            create_notification(
                user_uuid,
                "quiz",
                "Test natijasi",
                f"{attempt.quiz.lesson.title}: {correct}/5. O‘tish uchun kamida 4 ta kerak.",
                f"/lessons/{attempt.quiz.lesson.course.slug}/{attempt.quiz.lesson.slug}/quiz/",
            )
        try:
            from apps.gamification.services import evaluate_achievements

            evaluate_achievements(user_uuid)
        except Exception:  # noqa: BLE001
            logger.exception("Achievement evaluation after quiz failed")
    payload = result_payload(attempt)
    payload["detail"] = detail
    return payload


def result_payload(attempt: QuizAttempt) -> dict:
    detail = []
    language_code = translation.get_language() or "uz"
    for qid in attempt.question_order:
        question = Question.objects.filter(pk=qid).prefetch_related("answers").first()
        if not question:
            continue
        apply_translations(question, ["text", "explanation"], language_code)
        for answer in question.answers.all():
            apply_translations(answer, ["text"], language_code)
        correct_answer = question.answers.filter(is_correct=True).first()
        selected_id = str(attempt.selected_answers.get(str(qid), ""))
        detail.append(
            {
                "question": question,
                "selected_id": selected_id,
                "correct_id": str(correct_answer.pk) if correct_answer else "",
                "is_correct": bool(correct_answer and selected_id == str(correct_answer.pk)),
                "explanation": question.explanation,
            }
        )
    return {
        "attempt": attempt,
        "score": attempt.score,
        "total": attempt.total_questions,
        "passed": attempt.passed,
        "percent": attempt.score_percent,
        "detail": detail,
    }
