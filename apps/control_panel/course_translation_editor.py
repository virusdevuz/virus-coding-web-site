from __future__ import annotations

from dataclasses import dataclass, field as dataclass_field

from django.core.cache import cache
from django.db import transaction
from django.db.models import Prefetch
from django.utils.translation import gettext as _

from apps.coding.models import CodingTask
from apps.courses.models import Course, CourseTranslation
from apps.lessons.models import Lesson, LessonTranslation
from apps.quizzes.models import Answer, Question, Quiz
from apps.translations.content import source_language
from apps.translations.models import Language, TranslationEntry

TARGET_LANGUAGES = ("uz", "ru", "en")
LANGUAGE_LABELS = {"uz": "O‘zbekcha", "ru": "Русский", "en": "English"}
DEFAULT_TARGET_LANGUAGE = "en"
COURSE_SOURCE_FIELDS = ("title", "subtitle", "description")


@dataclass
class TranslationField:
    key: str
    namespace: str
    entry_key: str
    label: str
    source: str
    value: str
    multiline: bool = False
    rows: int = 3
    max_length: int | None = None
    field_name: str = ""
    index: int | None = None


@dataclass
class ModuleBlock:
    obj: object
    fields: list[TranslationField] = dataclass_field(default_factory=list)


@dataclass
class LessonBlock:
    obj: Lesson
    fields: list[TranslationField] = dataclass_field(default_factory=list)
    translation: object | None = None


@dataclass
class AnswerBlock:
    obj: Answer
    fields: list[TranslationField] = dataclass_field(default_factory=list)


@dataclass
class QuestionBlock:
    obj: Question
    fields: list[TranslationField] = dataclass_field(default_factory=list)
    answers: list[AnswerBlock] = dataclass_field(default_factory=list)


@dataclass
class QuizBlock:
    obj: Quiz
    lesson: Lesson
    fields: list[TranslationField] = dataclass_field(default_factory=list)
    questions: list[QuestionBlock] = dataclass_field(default_factory=list)


@dataclass
class TaskBlock:
    obj: CodingTask
    lesson: Lesson
    fields: list[TranslationField] = dataclass_field(default_factory=list)


def _make_field(
    *,
    key: str,
    namespace: str,
    entry_key: str,
    label: str,
    source: str,
    value: str,
    multiline: bool = False,
    rows: int = 3,
    max_length: int | None = None,
    field_name: str = "",
    index: int | None = None,
) -> TranslationField:
    return TranslationField(
        key=key,
        namespace=namespace,
        entry_key=entry_key,
        label=label,
        source=source,
        value=value,
        multiline=multiline,
        rows=rows,
        max_length=max_length,
        field_name=field_name,
        index=index,
    )


def normalize_target_language(language_code: str | None, default: str = DEFAULT_TARGET_LANGUAGE) -> str:
    value = str(language_code or "").strip()
    if value in TARGET_LANGUAGES:
        return value
    return default if default in TARGET_LANGUAGES else DEFAULT_TARGET_LANGUAGE


def annotate_course_translation_statuses(courses, language_code: str) -> list:
    """Attach lightweight per-course translation status for the admin language tabs."""
    course_list = list(courses or [])
    if not course_list:
        return course_list
    language_code = normalize_target_language(language_code)
    course_ids = [course.pk for course in course_list]

    translations = {
        row.course_id: row
        for row in CourseTranslation.objects.filter(
            course_id__in=course_ids,
            language_code=language_code,
        )
    }
    entry_keys = []
    for course in course_list:
        for field_name in COURSE_SOURCE_FIELDS:
            if str(getattr(course, field_name, "") or "").strip():
                entry_keys.append(f"{course.pk}.{field_name}")
    entry_values = {}
    if entry_keys:
        entry_values = {
            key: value
            for key, value in TranslationEntry.objects.filter(
                language__code=language_code,
                namespace="courses.course",
                key__in=entry_keys,
                is_published=True,
            ).values_list("key", "value")
        }
    translated_lesson_courses = set(
        LessonTranslation.objects.filter(
            lesson__course_id__in=course_ids,
            language_code=language_code,
        ).values_list("lesson__course_id", flat=True)
    )

    for course in course_list:
        course.original_title = course.title
        if language_code == source_language(course):
            course.translation_state = "source"
            course.translation_badge = "cyan"
            course.translation_status_label = _("Asl nusxa")
            course.translation_action_label = _("Ko‘rish")
            course.translation_display_title = course.title
            course.translation_title_translated = False
            continue
        source_fields = [
            field_name
            for field_name in COURSE_SOURCE_FIELDS
            if str(getattr(course, field_name, "") or "").strip()
        ]
        translation = translations.get(course.pk)
        translated_count = 0
        translated_title = ""
        for field_name in source_fields:
            stored = (getattr(translation, field_name, "") or "") if translation else ""
            if field_name == "title":
                translated_title = stored.strip() or str(
                    entry_values.get(f"{course.pk}.title", "") or ""
                ).strip()
            if stored.strip() or str(entry_values.get(f"{course.pk}.{field_name}", "") or "").strip():
                translated_count += 1
        course.translation_display_title = translated_title or course.title
        course.translation_title_translated = bool(translated_title)
        if source_fields and translated_count >= len(source_fields):
            course.translation_state = "complete"
            course.translation_badge = "green"
            course.translation_status_label = _("Tarjima qilingan")
            course.translation_action_label = _("Tahrirlash")
        elif translated_count > 0 or course.pk in translated_lesson_courses:
            course.translation_state = "partial"
            course.translation_badge = "purple"
            course.translation_status_label = _("Qisman tarjima")
            course.translation_action_label = _("Davom ettirish")
        else:
            course.translation_state = "missing"
            course.translation_badge = "amber"
            course.translation_status_label = _("Tarjima qilinmagan")
            course.translation_action_label = _("Tarjima qilish")
    return course_list


def build_course_translation_editor(course: Course, language_code: str) -> dict:
    """Build a complete, editable translation tree for one course and language."""
    language_code = normalize_target_language(language_code)
    if language_code == source_language(course):
        return {
            "course": course,
            "language": language_code,
            "is_source_language": True,
            "course_fields": [],
            "modules": [],
            "lessons": [],
            "quizzes": [],
            "tasks": [],
            "all_fields": [],
            "translated_count": 0,
            "total_count": 0,
            "percent": 100,
        }
    course_translation = course.translations.filter(language_code=language_code).first()

    course_fields: list[TranslationField] = []
    course_specs = (
        ("title", _("Kurs nomi"), False, 0, 200),
        ("subtitle", _("Qisqa tavsif"), False, 0, 300),
        ("description", _("To‘liq tavsif"), True, 4, None),
    )
    for field_name, label, multiline, rows, max_length in course_specs:
        source = (getattr(course, field_name) or "").strip()
        if not source:
            continue
        course_fields.append(
            _make_field(
                key=f"course_{field_name}",
                namespace="courses.course",
                entry_key=f"{course.pk}.{field_name}",
                label=label,
                source=source,
                value="",
                multiline=multiline,
                rows=rows or 3,
                max_length=max_length,
                field_name=field_name,
            )
        )

    modules: list[ModuleBlock] = []
    for module in course.modules.order_by("order", "title"):
        fields: list[TranslationField] = []
        for field_name, label, multiline, rows, max_length in (
            ("title", _("Modul nomi"), False, 0, 200),
            ("description", _("Modul tavsifi"), True, 3, None),
        ):
            source = (getattr(module, field_name) or "").strip()
            if not source:
                continue
            fields.append(
                _make_field(
                    key=f"module_{module.pk}_{field_name}",
                    namespace="courses.module",
                    entry_key=f"{module.pk}.{field_name}",
                    label=label,
                    source=source,
                    value="",
                    multiline=multiline,
                    rows=rows or 3,
                    max_length=max_length,
                    field_name=field_name,
                )
            )
        modules.append(ModuleBlock(obj=module, fields=fields))

    lessons: list[LessonBlock] = []
    quizzes: list[QuizBlock] = []
    tasks: list[TaskBlock] = []

    question_queryset = Question.objects.order_by("order").prefetch_related(
        Prefetch("answers", queryset=Answer.objects.order_by("order"))
    )
    lesson_queryset = (
        course.lessons.select_related("module", "quiz")
        .prefetch_related(
            "translations",
            Prefetch("coding_tasks", queryset=CodingTask.objects.order_by("order", "title")),
            Prefetch("quiz__questions", queryset=question_queryset),
        )
        .order_by("order", "title")
    )
    for lesson in lesson_queryset:
        lesson_translation = next(
            (row for row in lesson.translations.all() if row.language_code == language_code),
            None,
        )
        fields = []
        for field_name, label, multiline, rows, max_length in (
            ("title", _("Dars nomi"), False, 0, 220),
            ("summary", _("Qisqa mazmun"), False, 0, 400),
            ("content", _("Dars matni"), True, 14, None),
        ):
            source = (getattr(lesson, field_name) or "").strip()
            if not source:
                continue
            fields.append(
                _make_field(
                    key=f"lesson_{lesson.pk}_{field_name}",
                    namespace="lessons.lesson",
                    entry_key=f"{lesson.pk}.{field_name}",
                    label=label,
                    source=source,
                    value="",
                    multiline=multiline,
                    rows=rows or 3,
                    max_length=max_length,
                    field_name=field_name,
                )
            )
        for list_name, label in (
            ("objectives", _("Maqsad")),
            ("key_points", _("Asosiy fikr")),
            ("common_mistakes", _("Ko‘p uchraydigan xato")),
        ):
            for index, item in enumerate(getattr(lesson, list_name) or []):
                source = str(item or "").strip()
                if not source:
                    continue
                if list_name == "common_mistakes":
                    value = ""
                else:
                    value = ""
                fields.append(
                    _make_field(
                        key=f"lesson_{lesson.pk}_{list_name}_{index}",
                        namespace="lessons.lesson",
                        entry_key=f"{lesson.pk}.{list_name}.{index}",
                        label=f"{label} #{index + 1}",
                        source=source,
                        value=value,
                        multiline=False,
                        max_length=None,
                        field_name=list_name,
                        index=index,
                    )
                )
        lessons.append(LessonBlock(obj=lesson, fields=fields, translation=lesson_translation))

        quiz = getattr(lesson, "quiz", None)
        if quiz is not None:
            quiz_fields = []
            for field_name, label, multiline, rows, max_length in (
                ("title", _("Test nomi"), False, 0, 220),
                ("instructions", _("Ko‘rsatmalar"), True, 3, None),
            ):
                source = (getattr(quiz, field_name) or "").strip()
                if not source:
                    continue
                quiz_fields.append(
                    _make_field(
                        key=f"quiz_{quiz.pk}_{field_name}",
                        namespace="quizzes.quiz",
                        entry_key=f"{quiz.pk}.{field_name}",
                        label=label,
                        source=source,
                        value="",
                        multiline=multiline,
                        rows=rows or 3,
                        max_length=max_length,
                        field_name=field_name,
                    )
                )
            question_blocks = []
            for question in quiz.questions.all():
                question_fields = []
                for field_name, label, multiline, rows in (
                    ("text", _("Savol matni"), True, 3),
                    ("explanation", _("Tushuntirish"), True, 2),
                ):
                    source = (getattr(question, field_name) or "").strip()
                    if not source:
                        continue
                    question_fields.append(
                        _make_field(
                            key=f"question_{question.pk}_{field_name}",
                            namespace="quizzes.question",
                            entry_key=f"{question.pk}.{field_name}",
                            label=label,
                            source=source,
                            value="",
                            multiline=multiline,
                            rows=rows,
                            field_name=field_name,
                        )
                    )
                answer_blocks = []
                for answer in question.answers.all():
                    source = (answer.text or "").strip()
                    if not source:
                        continue
                    answer_fields = [
                        _make_field(
                            key=f"answer_{answer.pk}_text",
                            namespace="quizzes.answer",
                            entry_key=f"{answer.pk}.text",
                            label=_("Javob varianti"),
                            source=source,
                            value="",
                            field_name="text",
                        )
                    ]
                    answer_blocks.append(AnswerBlock(obj=answer, fields=answer_fields))
                question_blocks.append(
                    QuestionBlock(obj=question, fields=question_fields, answers=answer_blocks)
                )
            quizzes.append(
                QuizBlock(obj=quiz, lesson=lesson, fields=quiz_fields, questions=question_blocks)
            )

        for task in lesson.coding_tasks.all():
            task_fields = []
            for field_name, label, multiline, rows, max_length in (
                ("title", _("Vazifa nomi"), False, 0, 220),
                ("description", _("Vazifa tavsifi"), True, 4, None),
            ):
                source = (getattr(task, field_name) or "").strip()
                if not source:
                    continue
                task_fields.append(
                    _make_field(
                        key=f"task_{task.pk}_{field_name}",
                        namespace="coding.codingtask",
                        entry_key=f"{task.pk}.{field_name}",
                        label=label,
                        source=source,
                        value="",
                        multiline=multiline,
                        rows=rows or 3,
                        max_length=max_length,
                        field_name=field_name,
                    )
                )
            for index, hint in enumerate(task.hints or []):
                source = str(hint or "").strip()
                if not source:
                    continue
                task_fields.append(
                    _make_field(
                        key=f"task_{task.pk}_hints_{index}",
                        namespace="coding.codingtask",
                        entry_key=f"{task.pk}.hints.{index}",
                        label=f"{_('Maslahat')} #{index + 1}",
                        source=source,
                        value="",
                        multiline=True,
                        rows=2,
                        field_name="hints",
                        index=index,
                    )
                )
            tasks.append(TaskBlock(obj=task, lesson=lesson, fields=task_fields))

    all_fields = list(course_fields)
    for block in modules:
        all_fields.extend(block.fields)
    for block in lessons:
        all_fields.extend(block.fields)
    for block in quizzes:
        all_fields.extend(block.fields)
        for question in block.questions:
            all_fields.extend(question.fields)
            for answer in question.answers:
                all_fields.extend(answer.fields)
    for block in tasks:
        all_fields.extend(block.fields)

    if all_fields:
        entry_values = {
            (namespace, key): value
            for namespace, key, value in TranslationEntry.objects.filter(
                language__code=language_code,
                namespace__in={item.namespace for item in all_fields},
                key__in=[item.entry_key for item in all_fields],
                is_published=True,
            ).values_list("namespace", "key", "value")
        }
        for item in all_fields:
            item.value = entry_values.get((item.namespace, item.entry_key), "")

    if course_translation is not None:
        for item in course_fields:
            stored = getattr(course_translation, item.field_name, "") or ""
            if stored:
                item.value = str(stored)

    for block in lessons:
        translation = block.translation
        if translation is None:
            continue
        for item in block.fields:
            if item.field_name in {"title", "summary", "content"}:
                stored = getattr(translation, item.field_name, "") or ""
                if stored:
                    item.value = str(stored)
            elif item.field_name in {"objectives", "key_points"} and item.index is not None:
                values = getattr(translation, item.field_name) or []
                if item.index < len(values) and values[item.index]:
                    item.value = str(values[item.index])

    translated_count = sum(1 for item in all_fields if item.value.strip())
    return {
        "course": course,
        "language": language_code,
        "is_source_language": False,
        "course_fields": course_fields,
        "modules": modules,
        "lessons": lessons,
        "quizzes": quizzes,
        "tasks": tasks,
        "all_fields": all_fields,
        "translated_count": translated_count,
        "total_count": len(all_fields),
        "percent": round(translated_count * 100 / len(all_fields)) if all_fields else 100,
    }


def save_course_translation_editor(course: Course, language_code: str, editor: dict, post) -> int:
    """Persist all posted values and keep legacy translation models in sync."""
    language_code = normalize_target_language(language_code)
    if language_code == source_language(course):
        return 0
    language, _created = Language.objects.get_or_create(
        code=language_code,
        defaults={
            "native_name": LANGUAGE_LABELS.get(language_code, language_code),
            "english_name": LANGUAGE_LABELS.get(language_code, language_code),
            "is_active": True,
        },
    )
    values = {
        item.key: (post.get(item.key) or "").strip()
        for item in editor["all_fields"]
    }
    namespaces = {item.namespace for item in editor["all_fields"]}
    entry_keys = [item.entry_key for item in editor["all_fields"]]

    entries = [
        TranslationEntry(
            language=language,
            namespace=item.namespace,
            key=item.entry_key,
            value=values[item.key],
            is_published=True,
        )
        for item in editor["all_fields"]
        if values[item.key]
    ]

    with transaction.atomic(using="default"):
        if namespaces and entry_keys:
            TranslationEntry.objects.filter(
                language=language,
                namespace__in=namespaces,
                key__in=entry_keys,
            ).delete()
        if entries:
            TranslationEntry.objects.bulk_create(entries, batch_size=200)

        course_values = {
            item.field_name: values[item.key]
            for item in editor["course_fields"]
            if item.field_name
        }
        if course_values.get("title"):
            CourseTranslation.objects.update_or_create(
                course=course,
                language_code=language_code,
                defaults={
                    "title": course_values.get("title", ""),
                    "subtitle": course_values.get("subtitle", ""),
                    "description": course_values.get("description", ""),
                },
            )
        else:
            CourseTranslation.objects.filter(
                course=course, language_code=language_code
            ).delete()

        # LessonTranslation takes priority at render time. Rebuild only complete
        # rows; partial translations stay in TranslationEntry and fall back
        # field-by-field to the Uzbek source.
        LessonTranslation.objects.filter(
            lesson__course=course, language_code=language_code
        ).delete()
        for block in editor["lessons"]:
            block_values = {
                item.field_name: values[item.key]
                for item in block.fields
                if item.field_name
            }
            title = block_values.get("title", "")
            if not title:
                continue
            list_fields = [
                item
                for item in block.fields
                if item.field_name in {"objectives", "key_points"}
            ]
            if any(not values[item.key] for item in list_fields):
                continue
            objectives = [
                values[item.key]
                for item in block.fields
                if item.field_name == "objectives"
            ]
            key_points = [
                values[item.key]
                for item in block.fields
                if item.field_name == "key_points"
            ]
            LessonTranslation.objects.create(
                lesson=block.obj,
                language_code=language_code,
                title=title,
                summary=block_values.get("summary", ""),
                content=block_values.get("content", ""),
                objectives=objectives,
                key_points=key_points,
            )

    try:
        cache.clear()
    except Exception:  # noqa: BLE001
        pass
    return len(entries)
