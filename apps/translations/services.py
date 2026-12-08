from __future__ import annotations

from dataclasses import dataclass

from .content import get_value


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
    if language_code == DEFAULT_CONTENT_LANGUAGE:
        return LocalizedCourse(course.title, course.subtitle, course.description, True, DEFAULT_CONTENT_LANGUAGE)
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
        language_code if translated else DEFAULT_CONTENT_LANGUAGE,
    )


def localize_lesson(lesson, language_code: str) -> LocalizedLesson:
    if language_code == DEFAULT_CONTENT_LANGUAGE:
        return LocalizedLesson(
            lesson.title,
            lesson.summary,
            lesson.content,
            lesson.objectives,
            lesson.key_points,
            lesson.common_mistakes,
            True,
            DEFAULT_CONTENT_LANGUAGE,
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
        language_code if translated else DEFAULT_CONTENT_LANGUAGE,
    )
