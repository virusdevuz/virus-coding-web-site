from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, Max

from apps.coding.executor import ExecutionError
from apps.coding.executor import run_against_tests
from apps.coding.models import CodingTask
from apps.courses.models import Course
from apps.games.models import Game
from apps.gamification.models import Achievement, Rank
from apps.lessons.models import Lesson
from apps.quizzes.models import Quiz
from apps.translations.models import Language


class Command(BaseCommand):
    help = "Audit seeded curriculum integrity and optionally execute every reference solution."

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute-solutions",
            action="store_true",
            help="Run every coding task reference solution against its test cases (slow).",
        )

    def handle(self, *args, **options):
        failures: list[str] = []
        courses = Course.objects.count()
        lessons = Lesson.objects.count()
        quizzes = Quiz.objects.count()
        tasks = CodingTask.objects.count()
        self.stdout.write(
            f"Courses={courses} Lessons={lessons} Quizzes={quizzes} CodingTasks={tasks} "
            f"Games={Game.objects.count()} Languages={Language.objects.count()} "
            f"Ranks={Rank.objects.count()} Achievements={Achievement.objects.count()}"
        )
        if courses < 20:
            failures.append("At least 20 courses expected.")
        if lessons < 100:
            failures.append("At least 100 lessons expected.")
        if Game.objects.count() < 15:
            failures.append("At least 15 games expected.")
        if Rank.objects.count() < 13:
            failures.append("At least 13 ranks expected.")
        if Achievement.objects.count() < 15:
            failures.append("At least 15 achievements expected.")

        for lesson in Lesson.objects.prefetch_related("quiz__questions__answers", "coding_tasks__test_cases"):
            quiz = getattr(lesson, "quiz", None)
            if not quiz:
                failures.append(f"Lesson {lesson.pk} has no quiz")
                continue
            questions = list(quiz.questions.all())
            if len(questions) != 5:
                failures.append(f"Quiz {quiz.pk} has {len(questions)} questions, expected 5")
            for question in questions:
                correct = question.answers.filter(is_correct=True).count()
                if correct != 1:
                    failures.append(f"Question {question.pk} has {correct} correct answers")
                if question.answers.count() < 2:
                    failures.append(f"Question {question.pk} has too few answers")
            lesson_tasks = list(lesson.coding_tasks.all())
            if len(lesson_tasks) < 3:
                failures.append(f"Lesson {lesson.pk} has {len(lesson_tasks)} coding tasks, expected 3")
            else:
                difficulties = {task.difficulty for task in lesson_tasks}
                if not {"easy", "medium", "hard"}.issubset(difficulties):
                    failures.append(f"Lesson {lesson.pk} lacks Easy/Medium/Hard tasks")
            for task in lesson_tasks:
                if not task.test_cases.exists():
                    failures.append(f"Task {task.pk} has no test cases")

        if options["execute_solutions"]:
            self.stdout.write("Executing reference solutions for every task...")
            failed_solutions = 0
            for index, task in enumerate(CodingTask.objects.select_related("lesson").iterator(chunk_size=20), start=1):
                if not task.solution_code.strip():
                    failures.append(f"Task {task.pk} has no reference solution")
                    continue
                try:
                    result = run_against_tests(task, task.solution_code)
                    if result["status"] != "passed":
                        failed_solutions += 1
                        failures.append(
                            f"Task {task.pk} ({task.language}/{task.difficulty}) solution failed "
                            f"{result['passed_count']}/{result['total_count']}"
                        )
                except (ExecutionError, Exception) as exc:  # noqa: BLE001
                    failed_solutions += 1
                    failures.append(f"Task {task.pk} execution error: {type(exc).__name__}")
                if index % 25 == 0:
                    self.stdout.write(f"  checked {index}/{tasks}")
            self.stdout.write(f"Reference solution failures: {failed_solutions}")

        if failures:
            for failure in failures[:80]:
                self.stderr.write(self.style.ERROR(failure))
            raise CommandError(f"Content audit failed with {len(failures)} issue(s).")
        self.stdout.write(self.style.SUCCESS("Content audit passed."))
