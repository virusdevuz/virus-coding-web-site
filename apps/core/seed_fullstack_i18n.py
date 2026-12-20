"""Helpers and localized data for fullstack seed translations."""
from __future__ import annotations

from apps.core.seed_curriculum import LessonSeed
from apps.core.seed_fullstack_en import TRANSLATIONS as EN_TRANSLATIONS
from apps.core.seed_fullstack_ru import TRANSLATIONS as RU_TRANSLATIONS

LANGUAGE_TRANSLATIONS = {"en": EN_TRANSLATIONS, "ru": RU_TRANSLATIONS}

TOOL_TRANSLATIONS = {
    "en": {"Brauzer DevTools": "Browser DevTools"},
    "ru": {"Brauzer DevTools": "Браузер DevTools"},
}

MODULE_TITLES = {
    "en": "Main learning path",
    "ru": "Основной учебный путь",
}

MODULE_DESCRIPTIONS = {
    "en": "Step-by-step practical lessons on {title}.",
    "ru": "Пошаговые практические уроки по курсу «{title}».",
}

QUIZ_COPY = {
    "en": {
        "title": "{lesson} — knowledge test",
        "instructions": "5 questions. At least 4 correct answers are required to pass.",
    },
    "ru": {
        "title": "{lesson} — тест знаний",
        "instructions": "5 вопросов. Для прохождения нужно не менее 4 правильных ответов.",
    },
}


def get_course_translation(slug: str, language_code: str) -> dict | None:
    return LANGUAGE_TRANSLATIONS.get(language_code, {}).get(slug)


def has_course_translation(slug: str, language_code: str) -> bool:
    return get_course_translation(slug, language_code) is not None


def get_localized_lessons(course_data, language_code: str) -> list[LessonSeed]:
    entry = get_course_translation(course_data.slug, language_code)
    if entry is None:
        raise ValueError(f"No {language_code} translation for course {course_data.slug}")
    translated_lessons = entry.get("lessons", [])
    if len(translated_lessons) != len(course_data.lessons):
        raise ValueError(
            f"Lesson translation count mismatch for {course_data.slug} ({language_code})"
        )
    tool_map = TOOL_TRANSLATIONS.get(language_code, {})
    localized: list[LessonSeed] = []
    for original, translated in zip(course_data.lessons, translated_lessons, strict=True):
        points = list(translated.get("points") or [])
        if len(points) != len(original.points):
            raise ValueError(
                f"Point translation count mismatch for {course_data.slug}/{original.title} ({language_code})"
            )
        localized.append(
            LessonSeed(
                title=translated["title"],
                summary=translated["summary"],
                points=points,
                mistake=translated["mistake"],
                tools=[tool_map.get(tool, tool) for tool in original.tools],
                code=original.code,
            )
        )
    return localized
