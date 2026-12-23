from __future__ import annotations

from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.coding.models import CodingTask
from apps.courses.models import Course
from apps.quizzes.models import Quiz
from apps.translations.content import source_language
from apps.translations.models import TranslationEntry

NAMESPACES = (
    "courses.course",
    "courses.module",
    "lessons.lesson",
    "quizzes.quiz",
    "quizzes.question",
    "quizzes.answer",
    "coding.codingtask",
)


class Command(BaseCommand):
    help = "Audit English/Russian/Uzbek curriculum translation coverage and code-fence parity."

    def add_arguments(self, parser):
        parser.add_argument(
            "--language",
            action="append",
            choices=[code for code, _label in settings.LANGUAGES],
            help="Target language to audit; repeatable. Defaults to all languages.",
        )
        parser.add_argument("--course", help="Limit audit to one course slug.")
        parser.add_argument(
            "--allow-missing",
            action="store_true",
            help="Report missing fields without failing the command.",
        )

    def handle(self, *args, **options):
        supported = [code for code, _label in settings.LANGUAGES]
        language_filter = set(options["language"] or [])
        courses = list(
            Course.objects.prefetch_related("modules", "lessons").order_by(
                "category", "order", "title"
            )
        )
        if options["course"]:
            courses = [course for course in courses if course.slug == options["course"]]
            if not courses:
                raise CommandError(f"Course {options['course']!r} not found.")

        existing_by_language = {}
        for code in supported:
            existing_by_language[code] = {
                (namespace, key): value
                for namespace, key, value in TranslationEntry.objects.filter(
                    language__code=code,
                    namespace__in=NAMESPACES,
                    is_published=True,
                ).values_list("namespace", "key", "value")
            }

        failures: list[str] = []
        checked_by_language = defaultdict(lambda: {"courses": 0, "fields": 0, "missing": [], "fence": []})

        for course in courses:
            source = source_language(course)
            expected: list[tuple[str, str, str, str]] = []

            def add(namespace: str, key: str, value, kind: str = "scalar") -> None:
                text = str(value or "")
                if not text.strip():
                    return
                expected.append((namespace, key, text, kind))

            add("courses.course", f"{course.pk}.title", course.title)
            add("courses.course", f"{course.pk}.subtitle", course.subtitle)
            add("courses.course", f"{course.pk}.description", course.description)
            for module in course.modules.all():
                add("courses.module", f"{module.pk}.title", module.title)
                add("courses.module", f"{module.pk}.description", module.description)

            lessons = list(course.lessons.all())
            for lesson in lessons:
                add("lessons.lesson", f"{lesson.pk}.title", lesson.title)
                add("lessons.lesson", f"{lesson.pk}.summary", lesson.summary)
                add("lessons.lesson", f"{lesson.pk}.content", lesson.content, "lesson_content")
                for field_name in ("objectives", "key_points", "common_mistakes"):
                    for index, item in enumerate(getattr(lesson, field_name) or []):
                        add(
                            "lessons.lesson",
                            f"{lesson.pk}.{field_name}.{index}",
                            item,
                        )

            quizzes = {
                quiz.lesson_id: quiz
                for quiz in Quiz.objects.filter(lesson__course=course).prefetch_related(
                    "questions__answers"
                )
            }
            for lesson in lessons:
                quiz = quizzes.get(lesson.pk)
                if quiz is None:
                    continue
                add("quizzes.quiz", f"{quiz.pk}.title", quiz.title)
                add("quizzes.quiz", f"{quiz.pk}.instructions", quiz.instructions)
                for question in quiz.questions.all():
                    add("quizzes.question", f"{question.pk}.text", question.text)
                    add("quizzes.question", f"{question.pk}.explanation", question.explanation)
                    for answer in question.answers.all():
                        add("quizzes.answer", f"{answer.pk}.text", answer.text)

            tasks_by_lesson = defaultdict(list)
            for task in CodingTask.objects.filter(lesson__course=course):
                tasks_by_lesson[task.lesson_id].append(task)
            for lesson in lessons:
                for task in tasks_by_lesson.get(lesson.pk, []):
                    add("coding.codingtask", f"{task.pk}.title", task.title)
                    add("coding.codingtask", f"{task.pk}.description", task.description)
                    for index, hint in enumerate(task.hints or []):
                        add("coding.codingtask", f"{task.pk}.hints.{index}", hint)

            for target in supported:
                if target == source:
                    continue
                if language_filter and target not in language_filter:
                    continue
                stats = checked_by_language[target]
                stats["courses"] += 1
                stats["fields"] += len(expected)
                existing = existing_by_language.get(target, {})
                for namespace, key, source_text, kind in expected:
                    value = str(existing.get((namespace, key), "") or "").strip()
                    if not value:
                        stats["missing"].append(f"{course.slug}: {namespace}:{key}")
                        continue
                    if kind == "lesson_content" and value.count("```") != source_text.count("```"):
                        stats["fence"].append(
                            f"{course.slug}: {namespace}:{key} "
                            f"({source_text.count('```')} vs {value.count('```')} fences)"
                        )

        for target in supported:
            stats = checked_by_language.get(target)
            if not stats:
                continue
            missing_count = len(stats["missing"])
            fence_count = len(stats["fence"])
            self.stdout.write(
                f"{target}: courses={stats['courses']} fields={stats['fields']} "
                f"missing={missing_count} fence_mismatches={fence_count}"
            )
            for line in stats["missing"][:20]:
                self.stdout.write(self.style.WARNING(f"  missing {line}"))
            if missing_count > 20:
                self.stdout.write(self.style.WARNING(f"  ... and {missing_count - 20} more missing fields"))
            for line in stats["fence"][:20]:
                self.stdout.write(self.style.WARNING(f"  fence {line}"))
            if missing_count or fence_count:
                failures.append(
                    f"{target}: {missing_count} missing, {fence_count} fence mismatches"
                )

        if failures and not options["allow_missing"]:
            raise CommandError("Translation audit failed: " + "; ".join(failures))
        self.stdout.write(self.style.SUCCESS("Translation audit complete."))
