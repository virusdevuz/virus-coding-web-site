from __future__ import annotations

import json
import math
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.courses.models import Course, CourseSubmission, Module
from apps.lessons.models import Lesson
from apps.quizzes.models import Answer, Question, Quiz

MIN_QUESTIONS_PER_TOPIC = 3
MIN_OPTIONS_PER_QUESTION = 2


class SubmissionError(Exception):
    pass


def parse_payload(raw) -> dict:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except ValueError as exc:
            raise SubmissionError("Mavzular ma’lumoti noto‘g‘ri formatda.") from exc
    if not isinstance(raw, dict):
        raise SubmissionError("Mavzular ma’lumoti topilmadi.")
    topics = raw.get("topics")
    if not isinstance(topics, list) or not topics:
        raise SubmissionError("Kamida bitta mavzu kiriting.")
    cleaned_topics = []
    for index, topic in enumerate(topics, 1):
        if not isinstance(topic, dict):
            raise SubmissionError(f"{index}-mavzu noto‘g‘ri formatda.")
        title = str(topic.get("title", "")).strip()
        content = str(topic.get("content", "")).strip()
        if not title or len(title) > 200:
            raise SubmissionError(f"{index}-mavzu nomi 1–200 belgi bo‘lishi kerak.")
        if len(content) < 20:
            raise SubmissionError(f"{index}-mavzu matni kamida 20 belgi bo‘lishi kerak.")
        questions = topic.get("questions")
        if not isinstance(questions, list) or len(questions) < MIN_QUESTIONS_PER_TOPIC:
            raise SubmissionError(f"{index}-mavzuda kamida {MIN_QUESTIONS_PER_TOPIC} ta test bo‘lishi kerak.")
        cleaned_questions = []
        for q_index, question in enumerate(questions, 1):
            if not isinstance(question, dict):
                raise SubmissionError(f"{index}-mavzu {q_index}-testi noto‘g‘ri.")
            text = str(question.get("text", "")).strip()
            if not text:
                raise SubmissionError(f"{index}-mavzu {q_index}-testi matni bo‘sh.")
            options = question.get("options")
            if not isinstance(options, list):
                raise SubmissionError(f"{index}-mavzu {q_index}-testi variantlari topilmadi.")
            cleaned_options = [str(option).strip() for option in options]
            nonempty = [option for option in cleaned_options if option]
            if len(nonempty) < MIN_OPTIONS_PER_QUESTION:
                raise SubmissionError(f"{index}-mavzu {q_index}-testida kamida 2 ta variant bo‘lishi kerak.")
            try:
                correct = int(question.get("correct", -1))
            except (TypeError, ValueError) as exc:
                raise SubmissionError(f"{index}-mavzu {q_index}-testida to‘g‘ri javob tanlanmagan.") from exc
            if correct < 0 or correct >= len(cleaned_options) or not cleaned_options[correct]:
                raise SubmissionError(f"{index}-mavzu {q_index}-testida to‘g‘ri javob noto‘g‘ri.")
            cleaned_questions.append(
                {
                    "text": text,
                    "options": cleaned_options,
                    "correct": correct,
                    "explanation": str(question.get("explanation", "")).strip(),
                }
            )
        cleaned_topics.append({"title": title, "content": content, "questions": cleaned_questions})
    return {"topics": cleaned_topics}


def _unique_slug(title: str) -> str:
    base = slugify(title)[:150] or "teacher-course"
    slug = base
    while Course.objects.filter(slug=slug).exists():
        slug = f"{base}-{uuid.uuid4().hex[:6]}"
    return slug


def _normalize_language(language_code: str | None) -> str:
    value = str(language_code or Course.Language.UZBEK).strip()
    return value if value in dict(Course.Language.choices) else Course.Language.UZBEK


def create_submission(
    teacher,
    *,
    title,
    goal,
    total_hours,
    category,
    level,
    payload,
    language_code="uz",
) -> CourseSubmission:
    cleaned = parse_payload(payload)
    return CourseSubmission.objects.create(
        teacher_uuid=teacher.uuid,
        teacher_username=teacher.username,
        title=title.strip(),
        goal=goal.strip(),
        total_hours=total_hours,
        language_code=_normalize_language(language_code),
        category=category,
        level=level,
        payload=cleaned,
    )


def update_submission(
    submission: CourseSubmission,
    *,
    title,
    goal,
    total_hours,
    category,
    level,
    payload,
    language_code=None,
) -> CourseSubmission:
    if submission.status == CourseSubmission.Status.APPROVED:
        raise SubmissionError("Tasdiqlangan kursni bu yerdan o‘zgartirib bo‘lmaydi.")
    submission.title = title.strip()
    submission.goal = goal.strip()
    submission.total_hours = total_hours
    submission.language_code = _normalize_language(
        language_code if language_code is not None else submission.language_code
    )
    submission.category = category
    submission.level = level
    submission.payload = parse_payload(payload)
    submission.status = CourseSubmission.Status.PENDING
    submission.admin_note = ""
    submission.reviewed_by_uuid = None
    submission.reviewed_at = None
    submission.save()
    return submission


def notify_teacher(submission: CourseSubmission, title: str, body: str, url: str) -> None:
    try:
        from apps.notifications.services import create_notification

        create_notification(submission.teacher_uuid, "course", title, body, url)
    except Exception:
        pass


def approve_submission(submission: CourseSubmission, reviewer) -> Course:
    if submission.status == CourseSubmission.Status.APPROVED and submission.course_id:
        return submission.course
    payload = parse_payload(submission.payload)
    with transaction.atomic(using="default"):
        course = Course.objects.create(
            slug=_unique_slug(submission.title),
            title=submission.title,
            subtitle=submission.goal[:300],
            description=submission.goal,
            language_code=_normalize_language(submission.language_code),
            category=submission.category,
            level=submission.level,
            duration_minutes=submission.total_hours * 60,
            xp_reward=500,
            is_published=True,
            instructor_uuid=submission.teacher_uuid,
            instructor_name=submission.teacher_username,
        )
        module = Module.objects.create(course=course, title="Asosiy mavzular", description=submission.goal, order=1)
        topic_count = len(payload["topics"])
        minutes = max(5, (submission.total_hours * 60) // topic_count)
        for topic_index, topic in enumerate(payload["topics"], 1):
            lesson = Lesson.objects.create(
                course=course,
                module=module,
                title=topic["title"],
                summary=topic["content"][:400],
                content=topic["content"],
                objectives=[topic["title"]],
                key_points=[],
                common_mistakes=[],
                estimated_minutes=minutes,
                xp_reward=20,
                order=topic_index,
                is_published=True,
            )
            questions = topic["questions"]
            quiz = Quiz.objects.create(
                lesson=lesson,
                title=f"{topic['title']} — test",
                instructions="Mavzu bo‘yicha bilimingizni sinang.",
                pass_score=max(1, math.ceil(len(questions) * 0.8)),
                total_questions=len(questions),
                xp_reward=30,
                is_published=True,
            )
            for order, question in enumerate(questions, 1):
                item = Question.objects.create(
                    quiz=quiz,
                    text=question["text"],
                    explanation=question.get("explanation", ""),
                    order=order,
                )
                for option_order, option in enumerate(question["options"], 1):
                    if not option:
                        continue
                    Answer.objects.create(
                        question=item,
                        text=option,
                        is_correct=(option_order - 1 == question["correct"]),
                        order=option_order,
                    )
        submission.status = CourseSubmission.Status.APPROVED
        submission.course = course
        submission.reviewed_by_uuid = reviewer.uuid
        submission.reviewed_at = timezone.now()
        submission.admin_note = ""
        submission.save()
    notify_teacher(
        submission,
        "Kursingiz tasdiqlandi",
        f"{submission.title} kursi admin tomonidan tasdiqlandi va saytda e’lon qilindi.",
        f"/courses/{course.slug}/",
    )
    return course


def reject_submission(submission: CourseSubmission, reviewer, note: str = "", *, changes: bool = False) -> None:
    submission.status = (
        CourseSubmission.Status.CHANGES_REQUESTED if changes else CourseSubmission.Status.REJECTED
    )
    submission.admin_note = note.strip()
    submission.reviewed_by_uuid = reviewer.uuid
    submission.reviewed_at = timezone.now()
    submission.save()
    action = "o‘zgartirish uchun qaytarildi" if changes else "rad etildi"
    notify_teacher(
        submission,
        "Kurs ko‘rib chiqildi",
        f"{submission.title} kursi {action}. {note}".strip(),
        "/teacher/",
    )
