from __future__ import annotations

import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.certificates.models import Certificate
from apps.coding.models import CodeSubmission, CodingTask
from apps.gamification.models import Rank, UserXP, XPTransaction
from apps.gamification.services import award_xp
from apps.lessons.models import Enrollment, UserProgress
from apps.lessons.services import (
    get_or_create_progress,
    is_lesson_unlocked,
    mark_theory_complete,
    update_coding_progress,
)
from apps.quizzes.models import Answer, Question, Quiz
from apps.quizzes.services import QuizError, grade_attempt, start_attempt

from .base import DualDBTestCase, make_course, make_lesson, make_user

User = get_user_model()


def build_quiz(lesson, correct_count=5):
    quiz = Quiz.objects.create(
        lesson=lesson,
        title=f"Quiz {lesson.pk}",
        pass_score=4,
        total_questions=5,
        xp_reward=50,
    )
    questions = []
    correct_map = {}
    for index in range(1, 6):
        question = Question.objects.create(
            quiz=quiz,
            text=f"Question {index}?",
            explanation=f"Explanation {index}",
            order=index,
        )
        questions.append(question)
        answers = []
        for answer_index in range(4):
            is_correct = answer_index == 0
            answers.append(Answer(question=question, text=f"Q{index} answer {answer_index}", is_correct=is_correct, order=answer_index))
        Answer.objects.bulk_create(answers)
        correct_map[str(question.pk)] = str(question.answers.get(is_correct=True).pk)
    return quiz, correct_map


class QuizAndProgressionTests(DualDBTestCase):
    def _prepare(self):
        user = make_user(username="progress_user")
        course = make_course(slug="progress-course")
        lesson1 = make_lesson(course, title="First", order=1)
        lesson2 = make_lesson(course, title="Second", order=2)
        quiz, correct = build_quiz(lesson1)
        return user, course, lesson1, lesson2, quiz, correct

    def test_quiz_passes_with_four_correct_and_answers_are_not_exposed_before_submit(self):
        user, course, lesson1, lesson2, quiz, correct = self._prepare()
        self.assertFalse(is_lesson_unlocked(user.uuid, lesson2))
        self.client.force_login(user)
        mark_theory_complete(user.uuid, lesson1)
        attempt = start_attempt(user.uuid, quiz)
        response = self.client.get(reverse("quizzes:take", args=[course.slug, lesson1.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "is_correct")
        selected = dict(list(correct.items())[:3])
        # Since start_attempt created a different shuffled attempt, grade that one.
        wrong_attempt = attempt
        attempt = start_attempt(user.uuid, quiz)
        selected = {str(q.pk): str(q.answers.get(is_correct=True).pk) for q in quiz.questions.prefetch_related("answers")}
        # Remove one correct answer to test 4/5 threshold.
        first_key = next(iter(selected))
        selected[first_key] = str(quiz.questions.get(pk=first_key).answers.filter(is_correct=False).first().pk)
        result = grade_attempt(user.uuid, attempt, selected)
        self.assertEqual(result["score"], 4)
        self.assertTrue(result["passed"])
        progress = UserProgress.objects.get(user_uuid=user.uuid, lesson=lesson1)
        self.assertTrue(progress.quiz_passed)
        # Coding tasks are now available, but the next lesson still requires
        # completion of all required coding tasks.
        self.assertFalse(is_lesson_unlocked(user.uuid, lesson2))
        xp = UserXP.objects.get(user_uuid=user.uuid)
        self.assertEqual(xp.total_xp, 50)

    def test_failed_quiz_does_not_unlock_coding_and_can_retry_without_duplicate_xp(self):
        user, course, lesson1, lesson2, quiz, correct = self._prepare()
        mark_theory_complete(user.uuid, lesson1)
        attempt = start_attempt(user.uuid, quiz)
        selected = {str(q.pk): str(q.answers.filter(is_correct=True).first().pk) for q in quiz.questions.prefetch_related("answers")}
        selected[next(iter(selected))] = str(quiz.questions.first().answers.filter(is_correct=False).first().pk)
        selected[list(selected)[1]] = str(quiz.questions.order_by("order")[1].answers.filter(is_correct=False).first().pk)
        result = grade_attempt(user.uuid, attempt, selected)
        self.assertFalse(result["passed"])
        progress = UserProgress.objects.get(user_uuid=user.uuid, lesson=lesson1)
        self.assertFalse(progress.quiz_passed)

        mark_theory_complete(user.uuid, lesson1)
        retry = start_attempt(user.uuid, quiz)
        all_correct = {str(q.pk): str(q.answers.get(is_correct=True).pk) for q in quiz.questions.prefetch_related("answers")}
        result = grade_attempt(user.uuid, retry, all_correct)
        self.assertTrue(result["passed"])
        self.assertEqual(result["score"], 5)
        xp = UserXP.objects.get(user_uuid=user.uuid)
        self.assertEqual(xp.total_xp, 75)  # pass + perfect bonus
        retry2 = start_attempt(user.uuid, quiz)
        grade_attempt(user.uuid, retry2, all_correct)
        xp.refresh_from_db()
        self.assertEqual(xp.total_xp, 75)

    @override_settings(CODE_EXECUTION_MODE="local")
    def test_lesson_completion_requires_all_tasks_and_awards_once(self):
        user, course, lesson1, lesson2, quiz, correct = self._prepare()
        mark_theory_complete(user.uuid, lesson1)
        attempt = start_attempt(user.uuid, quiz)
        all_correct = {str(q.pk): str(q.answers.get(is_correct=True).pk) for q in quiz.questions.prefetch_related("answers")}
        grade_attempt(user.uuid, attempt, all_correct)
        tasks = []
        for index in range(3):
            task = CodingTask.objects.create(
                lesson=lesson1,
                slug=f"task-{index}",
                title=f"Task {index}",
                description="Test task",
                difficulty=["easy", "medium", "hard"][index],
                language="python",
                starter_code="print(1)",
                solution_code="print(1)",
                xp_reward=[50, 100, 200][index],
                order=index + 1,
            )
            tasks.append(task)
        for task in tasks:
            CodeSubmission.objects.create(
                user_uuid=user.uuid,
                task=task,
                code="print(1)",
                language="python",
                status=CodeSubmission.Status.PASSED,
                passed_count=1,
                total_count=1,
            )
        # Mark the second lesson complete only for course-completion setup.
        UserProgress.objects.create(
            user_uuid=user.uuid,
            lesson=lesson2,
            theory_completed=True,
            quiz_passed=True,
            coding_completed=True,
            completed_at=timezone.now(),
        )
        with self.settings(MEDIA_ROOT=tempfile.mkdtemp()):
            progress = update_coding_progress(user.uuid, lesson1)
            progress.refresh_from_db()
            self.assertIsNotNone(progress.completed_at)
            self.assertTrue(progress.is_complete)
            self.assertTrue(is_lesson_unlocked(user.uuid, lesson2))
            self.assertTrue(Enrollment.objects.filter(user_uuid=user.uuid, course=course, is_completed=True).exists())
            self.assertTrue(Certificate.objects.filter(user_uuid=user.uuid, course=course).exists())
        xp = UserXP.objects.get(user_uuid=user.uuid)
        self.assertEqual(xp.total_xp, 75 + 20 + 500)

    def test_lesson_bookmark_and_note_persist_on_dashboard(self):
        user = make_user(username="bookmark_user")
        course = make_course(title="Bookmark Course")
        lesson = make_lesson(course, title="Bookmark Lesson")
        self.client.force_login(user)

        response = self.client.post(
            reverse("lessons:toggle_bookmark", args=[course.slug, lesson.slug])
        )
        self.assertEqual(response.status_code, 302)
        progress = UserProgress.objects.get(user_uuid=user.uuid, lesson=lesson)
        self.assertTrue(progress.is_bookmarked)

        response = self.client.post(
            reverse("lessons:save_note", args=[course.slug, lesson.slug]),
            {"note": "Muhim eslatma"},
        )
        self.assertEqual(response.status_code, 302)
        progress.refresh_from_db()
        self.assertEqual(progress.note, "Muhim eslatma")

        detail = self.client.get(reverse("lessons:detail", args=[course.slug, lesson.slug]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Muhim eslatma")
        self.assertContains(detail, "Saqlangan")

        dashboard = self.client.get(reverse("dashboard:home"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "Saqlangan darslar")
        self.assertEqual(
            [row.lesson_id for row in dashboard.context["bookmarked_lessons"]],
            [lesson.pk],
        )

        response = self.client.post(
            reverse("lessons:toggle_bookmark", args=[course.slug, lesson.slug])
        )
        self.assertEqual(response.status_code, 302)
        progress.refresh_from_db()
        self.assertFalse(progress.is_bookmarked)
        dashboard = self.client.get(reverse("dashboard:home"))
        self.assertEqual(list(dashboard.context["bookmarked_lessons"]), [])

    def test_xp_transaction_is_idempotent(self):
        user = make_user(username="xp_user")
        rank1 = Rank.objects.create(slug="r1", name="Rank 1", min_xp=0, order=1)
        rank2 = Rank.objects.create(slug="r2", name="Rank 2", min_xp=100, order=2)
        reference = CodingTask.objects.create(
            lesson=make_lesson(make_course()), slug="ref-task", title="Ref", description="x",
            difficulty="easy", language="python", xp_reward=50, order=1,
        ).pk
        first = award_xp(user.uuid, 50, XPTransaction.Reason.CODING_EASY, reference, "First")
        second = award_xp(user.uuid, 50, XPTransaction.Reason.CODING_EASY, reference, "Second")
        self.assertTrue(first.awarded)
        self.assertFalse(second.awarded)
        xp = UserXP.objects.get(user_uuid=user.uuid)
        self.assertEqual(xp.total_xp, 50)
        self.assertEqual(XPTransaction.objects.filter(user_uuid=user.uuid, reference_id=reference).count(), 1)
        # Admin adjustment can move the balance; it still uses the backend service.
        award_xp(user.uuid, 80, XPTransaction.Reason.ADMIN_ADJUSTMENT, reference, "Adjustment", evaluate=False)
        xp.refresh_from_db()
        self.assertEqual(xp.total_xp, 130)
        self.assertEqual(xp.rank, rank2)
