"""Localize database-backed curriculum objects from stored gettext-like entries.

The UI is translated with gettext. Authored curriculum content cannot live in
.po files, so `translate_content` stores its en/ru versions in TranslationEntry
using a stable namespace/key pair. Views apply these values to the in-memory
objects before rendering; templates keep using their normal attributes.
"""
from __future__ import annotations

import logging

from django.core.cache import cache

from .models import TranslationEntry

logger = logging.getLogger("apps.translations.content")

CACHE_PREFIX = "content-translation"


def _namespace(obj) -> str:
    return f"{obj._meta.app_label}.{obj._meta.model_name}"


def _cache_key(obj, field: str, language_code: str) -> str:
    return f"{CACHE_PREFIX}:{language_code}:{_namespace(obj)}:{obj.pk}:{field}"


def source_language(obj) -> str:
    """Return the authored language of a curriculum object (defaults to Uzbek)."""
    if obj is None:
        return "uz"
    cached = getattr(obj, "_content_source_language", None)
    if cached:
        return cached
    language = "uz"
    try:
        model_name = obj._meta.model_name
        if model_name == "course":
            language = getattr(obj, "language_code", "") or "uz"
        elif model_name == "module":
            language = source_language(obj.course)
        elif model_name == "lesson":
            language = source_language(obj.course)
        elif model_name == "quiz":
            language = source_language(obj.lesson.course)
        elif model_name == "question":
            language = source_language(obj.quiz.lesson.course)
        elif model_name == "answer":
            language = source_language(obj.question.quiz.lesson.course)
        elif model_name == "codingtask":
            language = source_language(obj.lesson.course)
    except Exception:  # noqa: BLE001
        language = "uz"
    if language not in {"uz", "en", "ru"}:
        language = "uz"
    try:
        obj._content_source_language = language
    except Exception:  # noqa: BLE001
        pass
    return language


def get_value(obj, field: str, language_code: str) -> str | None:
    if not obj or not getattr(obj, "pk", None):
        return None
    if language_code == source_language(obj):
        return None
    key = _cache_key(obj, field, language_code)
    try:
        cached = cache.get(key)
        if cached is not None:
            return cached or None
    except Exception:  # noqa: BLE001
        pass
    try:
        value = (
            TranslationEntry.objects.filter(
                language__code=language_code,
                namespace=_namespace(obj),
                key=f"{obj.pk}.{field}",
                is_published=True,
            )
            .values_list("value", flat=True)
            .first()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Content translation lookup failed: %s", type(exc).__name__)
        return None
    try:
        cache.set(key, value or "", 3600)
    except Exception:  # noqa: BLE001
        pass
    return value or None


def apply_translations(obj, fields: list[str], language_code: str):
    """Mutate one object with translated scalar and list fields."""
    if obj is None:
        return obj
    if language_code == source_language(obj):
        return obj
    for field in fields:
        try:
            original = getattr(obj, field)
        except AttributeError:
            continue
        if isinstance(original, list):
            values = []
            changed = False
            for index, item in enumerate(original):
                translated = get_value(obj, f"{field}.{index}", language_code)
                if translated is not None:
                    values.append(translated)
                    changed = True
                else:
                    values.append(item)
            if changed:
                setattr(obj, field, values)
        elif isinstance(original, str):
            translated = get_value(obj, field, language_code)
            if translated is not None:
                setattr(obj, field, translated)
    return obj


def apply_many(objects, fields: list[str], language_code: str):
    for obj in objects or []:
        apply_translations(obj, fields, language_code)
    return objects


def localize_quiz(quiz, language_code: str):
    if quiz is None:
        return quiz
    apply_translations(quiz, ["title", "instructions"], language_code)
    for question in quiz.questions.all():
        apply_translations(question, ["text", "explanation"], language_code)
        for answer in question.answers.all():
            apply_translations(answer, ["text"], language_code)
    return quiz


def localize_task(task, language_code: str):
    return apply_translations(task, ["title", "description", "hints"], language_code)


def localize_game(game, language_code: str):
    if game is None:
        return game
    apply_translations(game, ["title", "description"], language_code)
    for level in game.levels.all():
        apply_translations(level, ["title", "prompt", "explanation", "hints"], language_code)
    return game


def localize_faqs(faqs, language_code: str):
    return apply_many(faqs, ["question", "answer"], language_code)
