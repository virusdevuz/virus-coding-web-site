from __future__ import annotations

from django import forms

from apps.certificates.models import Certificate
from apps.chat.models import ChatMembership
from apps.coding.models import CodeSubmission, CodingTask, TestCase
from apps.community.models import QuestionAnswer, QuestionPost
from apps.core.models import ContactMessage, FAQ, Report, SiteSettings
from apps.courses.models import Course, CourseTranslation, Module
from apps.games.models import Game, GameLevel
from apps.gamification.models import Achievement, Rank, UserXP, XPTransaction
from apps.lessons.models import Lesson, LessonTranslation
from apps.quizzes.models import Answer, Question, Quiz
from apps.translations.models import Language, TranslationEntry


CONTENT_REGISTRY = {
    "courses": {
        "model": Course,
        "module": "content",
        "title": "Kurslar",
        "fields": [
            "slug", "title", "subtitle", "description", "language_code", "category", "level", "icon", "accent",
            "duration_minutes", "xp_reward", "order", "is_published", "is_featured", "instructor_name",
        ],
        "search": ["title", "slug", "description"],
        "list_display": ["title", "language_code", "category", "level", "is_published", "order"],
    },
    "modules": {
        "model": Module,
        "module": "content",
        "title": "Modullar",
        "fields": ["course", "title", "description", "order"],
        "search": ["title", "course__title"],
        "list_display": ["title", "course", "order"],
    },
    "lessons": {
        "model": Lesson,
        "module": "content",
        "title": "Darslar",
        "fields": [
            "course", "module", "slug", "title", "summary", "content", "objectives", "key_points",
            "common_mistakes", "estimated_minutes", "xp_reward", "order", "is_published", "video_url",
        ],
        "search": ["title", "slug", "summary", "course__title"],
        "list_display": ["title", "course", "order", "is_published"],
    },
    "quizzes": {
        "model": Quiz,
        "module": "content",
        "title": "Testlar",
        "fields": ["lesson", "title", "instructions", "pass_score", "total_questions", "xp_reward", "is_published"],
        "search": ["title", "lesson__title"],
        "list_display": ["title", "lesson", "total_questions", "is_published"],
    },
    "questions": {
        "model": Question,
        "module": "content",
        "title": "Quiz savollari",
        "fields": ["quiz", "text", "explanation", "order", "points"],
        "search": ["text", "quiz__title"],
        "list_display": ["text", "quiz", "order"],
    },
    "answers": {
        "model": Answer,
        "module": "content",
        "title": "Javob variantlari",
        "fields": ["question", "text", "is_correct", "order"],
        "search": ["text", "question__text"],
        "list_display": ["text", "question", "is_correct"],
    },
    "coding-tasks": {
        "model": CodingTask,
        "module": "content",
        "title": "Coding vazifalar",
        "fields": [
            "lesson", "slug", "title", "description", "difficulty", "language", "starter_code",
            "solution_code", "hints", "xp_reward", "order", "is_required", "is_published",
            "time_limit_seconds", "memory_limit_mb", "fixture_sql",
        ],
        "search": ["title", "slug", "description"],
        "list_display": ["title", "lesson", "difficulty", "language", "is_published"],
    },
    "test-cases": {
        "model": TestCase,
        "module": "content",
        "title": "Test case’lar",
        "fields": ["task", "name", "input_data", "expected_output", "is_hidden", "match_type", "order"],
        "search": ["name", "task__title"],
        "list_display": ["name", "task", "is_hidden", "match_type"],
    },
    "games": {
        "model": Game,
        "module": "content",
        "title": "O‘yinlar",
        "fields": [
            "slug", "title", "description", "category", "engine", "difficulty", "icon", "accent",
            "xp_reward", "time_limit_seconds", "order", "is_published",
        ],
        "search": ["title", "slug", "description"],
        "list_display": ["title", "category", "engine", "is_published"],
    },
    "game-levels": {
        "model": GameLevel,
        "module": "content",
        "title": "Game levellari",
        "fields": [
            "game", "level_number", "title", "prompt", "challenge", "correct_answer", "hints",
            "explanation", "points", "time_limit_seconds",
        ],
        "search": ["title", "game__title", "prompt"],
        "list_display": ["title", "game", "level_number", "points"],
    },
    "achievements": {
        "model": Achievement,
        "module": "content",
        "title": "Achievementlar",
        "fields": [
            "slug", "title", "description", "icon", "color", "condition_type", "threshold",
            "condition_value", "xp_reward", "is_secret", "order",
        ],
        "search": ["title", "slug", "description"],
        "list_display": ["title", "condition_type", "threshold", "xp_reward"],
    },
    "ranks": {
        "model": Rank,
        "module": "content",
        "title": "Ranks",
        "fields": ["slug", "name", "min_xp", "max_xp", "color", "icon", "badge", "order"],
        "search": ["name", "slug"],
        "list_display": ["name", "min_xp", "max_xp", "order"],
    },
    "course-translations": {
        "model": CourseTranslation,
        "module": "languages",
        "title": "Kurs tarjimalari",
        "fields": ["course", "language_code", "title", "subtitle", "description"],
        "search": ["title", "course__title", "language_code"],
        "list_display": ["course", "language_code", "title"],
    },
    "lesson-translations": {
        "model": LessonTranslation,
        "module": "languages",
        "title": "Dars tarjimalari",
        "fields": ["lesson", "language_code", "title", "summary", "content", "objectives", "key_points"],
        "search": ["title", "lesson__title", "language_code"],
        "list_display": ["lesson", "language_code", "title"],
    },
    "languages": {
        "model": Language,
        "module": "languages",
        "title": "Tillar",
        "fields": ["code", "native_name", "english_name", "is_active", "order"],
        "search": ["code", "native_name", "english_name"],
        "list_display": ["native_name", "code", "is_active", "order"],
    },
    "translation-entries": {
        "model": TranslationEntry,
        "module": "languages",
        "title": "Tarjima yozuvlari",
        "fields": ["language", "namespace", "key", "value", "is_published"],
        "search": ["key", "value", "namespace"],
        "list_display": ["key", "language", "namespace", "is_published"],
    },
}


def get_content_form(model, fields):
    form_class = forms.modelform_factory(model, fields=fields)

    class StyledContentForm(form_class):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            for field in self.fields.values():
                if isinstance(field.widget, forms.CheckboxInput):
                    field.widget.attrs.setdefault("class", "glass-checkbox")
                elif isinstance(field.widget, forms.Select):
                    field.widget.attrs.setdefault("class", "glass-input glass-select")
                elif isinstance(field.widget, forms.Textarea):
                    field.widget.attrs.setdefault("class", "glass-input")
                    field.widget.attrs.setdefault("rows", 7)
                else:
                    field.widget.attrs.setdefault("class", "glass-input")

    StyledContentForm.__name__ = f"{model.__name__}AdminForm"
    return StyledContentForm
