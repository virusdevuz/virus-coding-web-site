from __future__ import annotations

import time
from dataclasses import dataclass

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.models import FAQ
from apps.courses.models import Course, Module
from apps.games.models import Game, GameLevel
from apps.gamification.models import Achievement, Rank
from apps.lessons.models import Lesson
from apps.quizzes.models import Answer, Question, Quiz
from apps.coding.models import CodingTask
from apps.translations.machine import translate_many
from apps.translations.models import Language, TranslationEntry


@dataclass
class Task:
    namespace: str
    key: str
    text: str


class Command(BaseCommand):
    help = "Translate database curriculum into English and Russian and cache it in TranslationEntry."

    def add_arguments(self, parser):
        parser.add_argument(
            "--language",
            action="append",
            choices=["en", "ru"],
            help="Target language; repeat for both. Defaults to en and ru.",
        )
        parser.add_argument(
            "--group",
            action="append",
            choices=["courses", "modules", "lessons", "quizzes", "questions", "answers", "tasks", "games", "faqs", "ranks", "achievements"],
            help="Limit to a content group; repeatable.",
        )
        parser.add_argument("--workers", type=int, default=4)
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--limit", type=int, default=0, help="Development limit per group.")

    def _task(self, namespace: str, obj, field: str, value: str | None = None) -> Task | None:
        text = getattr(obj, field, "") if value is None else value
        if text is None:
            return None
        text = str(text)
        if not text.strip():
            return None
        return Task(namespace, f"{obj.pk}.{field}", text)

    def _append_scalar(self, tasks: list[Task], namespace: str, objects, fields: list[str]):
        for obj in objects:
            for field in fields:
                task = self._task(namespace, obj, field)
                if task:
                    tasks.append(task)

    def _append_list(self, tasks: list[Task], namespace: str, objects, field: str):
        for obj in objects:
            for index, item in enumerate(getattr(obj, field, []) or []):
                task = self._task(namespace, obj, f"{field}.{index}", item)
                if task:
                    tasks.append(task)

    def _groups(self):
        yield "courses", self._course_tasks()
        yield "modules", self._module_tasks()
        yield "lessons", self._lesson_tasks()
        yield "quizzes", self._quiz_tasks()
        yield "questions", self._question_tasks()
        yield "answers", self._answer_tasks()
        yield "tasks", self._coding_tasks()
        yield "games", self._game_tasks()
        yield "faqs", self._faq_tasks()
        yield "ranks", self._rank_tasks()
        yield "achievements", self._achievement_tasks()

    def _course_tasks(self):
        tasks = []
        self._append_scalar(tasks, "courses.course", Course.objects.all(), ["title", "subtitle", "description"])
        return tasks

    def _module_tasks(self):
        tasks = []
        self._append_scalar(tasks, "courses.module", Module.objects.all(), ["title", "description"])
        return tasks

    def _lesson_tasks(self):
        tasks = []
        lessons = Lesson.objects.all()
        self._append_scalar(tasks, "lessons.lesson", lessons, ["title", "summary", "content"])
        self._append_list(tasks, "lessons.lesson", lessons, "objectives")
        self._append_list(tasks, "lessons.lesson", lessons, "key_points")
        self._append_list(tasks, "lessons.lesson", lessons, "common_mistakes")
        return tasks

    def _quiz_tasks(self):
        tasks = []
        self._append_scalar(tasks, "quizzes.quiz", Quiz.objects.all(), ["title", "instructions"])
        return tasks

    def _question_tasks(self):
        tasks = []
        self._append_scalar(tasks, "quizzes.question", Question.objects.all(), ["text", "explanation"])
        return tasks

    def _answer_tasks(self):
        tasks = []
        self._append_scalar(tasks, "quizzes.answer", Answer.objects.all(), ["text"])
        return tasks

    def _coding_tasks(self):
        tasks = []
        task_objects = CodingTask.objects.all()
        self._append_scalar(tasks, "coding.codingtask", task_objects, ["title", "description"])
        self._append_list(tasks, "coding.codingtask", task_objects, "hints")
        return tasks

    def _game_tasks(self):
        tasks = []
        self._append_scalar(tasks, "games.game", Game.objects.all(), ["title", "description"])
        levels = GameLevel.objects.all()
        self._append_scalar(tasks, "games.gamelevel", levels, ["title", "prompt", "explanation"])
        self._append_list(tasks, "games.gamelevel", levels, "hints")
        return tasks

    def _faq_tasks(self):
        tasks = []
        self._append_scalar(tasks, "core.faq", FAQ.objects.all(), ["question", "answer"])
        return tasks

    def _rank_tasks(self):
        tasks = []
        self._append_scalar(tasks, "gamification.rank", Rank.objects.all(), ["name", "description"])
        return tasks

    def _achievement_tasks(self):
        tasks = []
        self._append_scalar(tasks, "gamification.achievement", Achievement.objects.all(), ["title", "description"])
        return tasks

    def handle(self, *args, **options):
        languages = options["language"] or ["en", "ru"]
        selected_groups = set(options["group"] or [])
        workers = max(1, min(int(options["workers"]), 8))
        limit = max(0, int(options["limit"]))
        force = bool(options["force"])

        for code in languages:
            language = Language.objects.filter(code=code).first()
            if language is None:
                raise CommandError(f"Language {code!r} is not seeded.")
            for group_name, tasks in self._groups():
                if selected_groups and group_name not in selected_groups:
                    continue
                if limit:
                    tasks = tasks[:limit]
                if not tasks:
                    self.stdout.write(f"{code} {group_name}: no tasks")
                    continue
                namespaces = {task.namespace for task in tasks}
                existing = set()
                if not force:
                    existing = set(
                        TranslationEntry.objects.filter(
                            language=language,
                            namespace__in=namespaces,
                            key__in=[task.key for task in tasks],
                        ).values_list("namespace", "key")
                    )
                pending = [task for task in tasks if (task.namespace, task.key) not in existing]
                if not pending:
                    self.stdout.write(f"{code} {group_name}: already translated ({len(tasks)})")
                    continue
                started = time.monotonic()
                self.stdout.write(
                    f"{code} {group_name}: translating {len(pending)}/{len(tasks)} "
                    f"({sum(len(task.text) for task in pending):,} chars)..."
                )
                translated = translate_many([task.text for task in pending], code, workers=workers)
                rows = [
                    TranslationEntry(
                        language=language,
                        namespace=task.namespace,
                        key=task.key,
                        value=value,
                        is_published=True,
                    )
                    for task, value in zip(pending, translated)
                ]
                if force:
                    for row in rows:
                        TranslationEntry.objects.update_or_create(
                            language=language,
                            namespace=row.namespace,
                            key=row.key,
                            defaults={"value": row.value, "is_published": True},
                        )
                else:
                    with transaction.atomic(using="default"):
                        TranslationEntry.objects.bulk_create(rows, ignore_conflicts=True)
                elapsed = time.monotonic() - started
                self.stdout.write(
                    self.style.SUCCESS(f"{code} {group_name}: saved {len(rows)} in {elapsed:.1f}s")
                )
        try:
            # RedisCache does not expose delete_pattern; clearing the small
            # content cache is safe and also drops any cached "missing" values.
            cache.clear()
        except Exception:  # noqa: BLE001
            pass
