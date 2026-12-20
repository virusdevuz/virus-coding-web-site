from __future__ import annotations

from dataclasses import dataclass

from .content import get_value, source_language


DEFAULT_CONTENT_LANGUAGE = "uz"


@dataclass
class LocalizedCourse:
    title: str
    subtitle: str
    description: str
    is_translated: bool
    language: str


@dataclass
class LocalizedLesson:
    title: str
    summary: str
    content: str
    objectives: list
    key_points: list
    common_mistakes: list
    is_translated: bool
    language: str


def _translated_lists(lesson, language_code: str, field: str) -> list | None:
    values = []
    changed = False
    for index, item in enumerate(getattr(lesson, field) or []):
        translated = get_value(lesson, f"{field}.{index}", language_code)
        if translated is not None:
            values.append(translated)
            changed = True
        else:
            values.append(item)
    return values if changed else None


def localize_course(course, language_code: str) -> LocalizedCourse:
    source = source_language(course)
    if language_code == source:
        return LocalizedCourse(course.title, course.subtitle, course.description, True, source)
    translation = course.translations.filter(language_code=language_code).first()
    if translation:
        return LocalizedCourse(
            translation.title or course.title,
            translation.subtitle or course.subtitle,
            translation.description or course.description,
            True,
            language_code,
        )
    title = get_value(course, "title", language_code)
    subtitle = get_value(course, "subtitle", language_code)
    description = get_value(course, "description", language_code)
    translated = any(value is not None for value in (title, subtitle, description))
    return LocalizedCourse(
        title or course.title,
        subtitle or course.subtitle,
        description or course.description,
        translated,
        language_code if translated else source,
    )


def mark_course_translation_status(courses, language_code: str):
    """Attach ``translation_missing`` with bulk queries per course listing."""
    course_list = list(courses or [])
    if not course_list:
        return course_list
    from apps.courses.models import CourseTranslation

    from .models import TranslationEntry

    candidates = {}
    for course in course_list:
        if source_language(course) == language_code:
            course.translation_missing = False
        else:
            candidates[course.pk] = course
            course.translation_missing = True
    if not candidates:
        return course_list

    translated_ids = set(
        CourseTranslation.objects.filter(
            course_id__in=candidates,
            language_code=language_code,
        ).values_list("course_id", flat=True)
    )
    entry_keys = []
    for course in candidates.values():
        for field_name in ("title", "subtitle", "description"):
            if str(getattr(course, field_name, "") or "").strip():
                entry_keys.append(f"{course.pk}.{field_name}")
    if entry_keys:
        by_string = {str(pk): pk for pk in candidates}
        for key, value in TranslationEntry.objects.filter(
            language__code=language_code,
            namespace="courses.course",
            key__in=entry_keys,
            is_published=True,
        ).values_list("key", "value"):
            if str(value or "").strip():
                course_id = by_string.get(key.split(".", 1)[0])
                if course_id is not None:
                    translated_ids.add(course_id)
    for pk in translated_ids:
        if pk in candidates:
            candidates[pk].translation_missing = False
    return course_list


def localize_lesson(lesson, language_code: str) -> LocalizedLesson:
    source = source_language(lesson)
    if language_code == source:
        return LocalizedLesson(
            lesson.title,
            lesson.summary,
            lesson.content,
            lesson.objectives,
            lesson.key_points,
            lesson.common_mistakes,
            True,
            source,
        )
    translation = lesson.translations.filter(language_code=language_code).first()
    if translation:
        return LocalizedLesson(
            translation.title or lesson.title,
            translation.summary or lesson.summary,
            translation.content or lesson.content,
            translation.objectives or lesson.objectives,
            translation.key_points or lesson.key_points,
            _translated_lists(lesson, language_code, "common_mistakes") or lesson.common_mistakes,
            True,
            language_code,
        )
    title = get_value(lesson, "title", language_code)
    summary = get_value(lesson, "summary", language_code)
    content = get_value(lesson, "content", language_code)
    objectives = _translated_lists(lesson, language_code, "objectives")
    key_points = _translated_lists(lesson, language_code, "key_points")
    common_mistakes = _translated_lists(lesson, language_code, "common_mistakes")
    translated = any(value is not None for value in (title, summary, content, objectives, key_points, common_mistakes))
    return LocalizedLesson(
        title or lesson.title,
        summary or lesson.summary,
        content or lesson.content,
        objectives or lesson.objectives,
        key_points or lesson.key_points,
        common_mistakes or lesson.common_mistakes,
        translated,
        language_code if translated else source,
    )
