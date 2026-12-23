from __future__ import annotations

import uuid

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.chat.models import Message
from apps.chat.services import ensure_global_rooms
from apps.coding.models import CodingTask, TestCase
from apps.core.models import FAQ, SiteSettings
from apps.core.seed_builders import (
    build_capstone_payload,
    build_quiz_payload,
    build_task_payloads,
    render_lesson_markdown,
)
from apps.core.seed_curriculum import COURSES
from apps.core.seed_fullstack_i18n import (
    MODULE_DESCRIPTIONS,
    MODULE_TITLES,
    QUIZ_COPY,
    get_course_translation,
    get_localized_lessons,
)
from apps.core.seed_games import GAMES
from apps.courses.models import Course, CourseTranslation, Module
from apps.games.models import Game, GameLevel
from apps.gamification.models import Achievement, Rank
from apps.lessons.models import Lesson
from apps.quizzes.models import Answer, Question, Quiz
from apps.translations.models import Language, TranslationEntry

RANKS = [
    ("newbie", "Newbie", 0, "#94A3B8", "seed"),
    ("code-rookie", "Code Rookie", 100, "#38BDF8", "code"),
    ("junior-coder", "Junior Coder", 300, "#22D3EE", "terminal"),
    ("code-explorer", "Code Explorer", 700, "#2DD4BF", "map"),
    ("developer", "Developer", 1500, "#34D399", "code"),
    ("skilled-developer", "Skilled Developer", 3000, "#4ADE80", "zap"),
    ("pro-developer", "Pro Developer", 5000, "#A3E635", "medal"),
    ("senior-developer", "Senior Developer", 8000, "#FACC15", "award"),
    ("code-master", "Code Master", 12000, "#FB923C", "flame"),
    ("code-architect", "Code Architect", 20000, "#F472B6", "layers"),
    ("code-legend", "Code Legend", 35000, "#C084FC", "trophy"),
    ("virus-elite", "Virus Elite", 50000, "#8B5CF6", "sparkles"),
    ("virus-emperor", "Virus Emperor", 100000, "#22D3EE", "crown"),
]

ACHIEVEMENTS = [
    ("first-lesson", "First Lesson", "Birinchi darsni muvaffaqiyatli tamomlang.", "first_lesson", 1, "", "", "book-open", "#38BDF8", 20),
    ("first-quiz", "First Quiz", "Birinchi testdan o‘ting.", "first_quiz", 1, "", "", "check-circle", "#22C55E", 30),
    ("perfect-score", "Perfect Score", "5/5 natija bilan testni yakunlang.", "perfect_quizzes", 1, "", "", "star", "#FACC15", 50),
    ("first-coding-task", "First Coding Task", "Birinchi coding vazifangizni muvaffaqiyatli topshiring.", "first_coding", 1, "", "", "code", "#8B5CF6", 40),
    ("html-master", "HTML Master", "HTML5 va Accessible Web kursini tamomlang.", "course_master", 1, "html5-va-accessible-web", "", "layout", "#F97316", 250),
    ("css-master", "CSS Master", "CSS3, Flexbox va Grid kursini tamomlang.", "course_master", 1, "css3-flexbox-grid", "", "layers", "#38BDF8", 250),
    ("javascript-master", "JavaScript Master", "JavaScript va DOM kursini tamomlang.", "course_master", 1, "javascript-va-dom", "", "zap", "#FACC15", 250),
    ("python-master", "Python Master", "Python Fundamentals kursini tamomlang.", "course_master", 1, "python-fundamentals", "", "terminal", "#3B82F6", 250),
    ("django-master", "Django Master", "Django va ORM kursini tamomlang.", "course_master", 1, "django-va-orm", "", "server", "#22C55E", 300),
    ("sql-master", "SQL Master", "SQL va PostgreSQL kursini tamomlang.", "course_master", 1, "sql-va-postgresql", "", "database", "#0EA5E9", 300),
    ("bug-hunter", "Bug Hunter", "Bug Hunter o‘yinida barcha levellarni yeching.", "bug_hunter", 1, "bug-hunter", "", "bug", "#EF4444", 150),
    ("game-champion", "Game Champion", "Jami 15 ta o‘yin levelini muvaffaqiyatli yakunlang.", "games_passed", 15, "", "", "trophy", "#F59E0B", 400),
    ("full-stack-developer", "Full Stack Developer", "Frontend, Backend va Full Stack yo‘nalishlarida kurs tamomlang.", "fullstack", 1, "", "", "layers", "#8B5CF6", 800),
    ("virus-legend", "Virus Legend", "50 000 XP to‘plang.", "xp_total", 50000, "", "", "sparkles", "#22D3EE", 1000),
    ("marathon-learner", "Marathon Learner", "50 ta darsni tamomlang.", "lessons_completed", 50, "", "", "target", "#F97316", 500),
]

FAQS = [
    ("Virus-Coding’da o‘qish qanday boshlanadi?", "Kurslar bo‘limidan yo‘nalishni tanlang, birinchi dars nazariyasini o‘qing, 5 savolli testdan o‘ting va coding vazifalarni bajaring. Har bir muvaffaqiyatli qadam XP beradi.", "Boshlash"),
    ("Darslar qanday ketma-ketlikda ochiladi?", "Darsni o‘rganish → 5 savolli test → 3 coding vazifa → natija. Testdan kamida 4 ta to‘g‘ri javob bilan o‘tmaguningizcha coding vazifalar va keyingi dars ochilmaydi.", "O‘quv jarayoni"),
    ("XP va darajalar qanday ishlaydi?", "XP faqat server tomonda hisoblanadi. Dars, test, coding vazifa, kurs va o‘yinlar uchun XP beriladi. Bir vazifa uchun XP faqat bir marta beriladi. Darajalar XP miqdoriga qarab oshadi.", "Gamifikatsiya"),
    ("Coding vazifa topshirgan kod xavfsizmi?", "Kod asosiy Django jarayonida bajarilmaydi. Lokal rejimda alohida cheklangan jarayon, productionda esa Judge0 yoki izolatsiyalangan sandbox ishlatiladi. SQL vazifalar vaqtinchalik in-memory bazada bajariladi.", "Xavfsizlik"),
    ("Sertifikat qanday olinadi?", "Kursning barcha darslari to‘liq yakunlanganda PDF sertifikat avtomatik yaratiladi. Har bir sertifikatda unikal ID va QR tekshiruv havolasi bo‘ladi.", "Sertifikatlar"),
    ("Google orqali kirish ishlaydimi?", "Google OAuth Django Allauth orqali ulangan. Google Client ID va Secret environment sozlamalari kiritilganda Google bilan kirish va ro‘yxatdan o‘tish faollashadi.", "Auth"),
    ("Ma’lumotlarim himoyalanganmi?", "Parollar Argon2 bilan xeshlanadi, sessiyalar HttpOnly cookie va CSRF himoyasi bilan ishlaydi. Email va telefon kabi maxfiy ma’lumotlar ommaviy profilda ko‘rsatilmaydi.", "Maxfiylik"),
    ("Shaxsiy xabarlar voyaga yetmaganlar uchun xavfsizmi?", "Yangi hisoblar uchun shaxsiy xabarlar yopiq. Foydalanuvchi ularni sozlamalarda yoqishi mumkin. Voyaga yetmaganlar bilan noma’lum foydalanuvchidan keladigan yangi shaxsiy suhbatlar bloklanadi.", "Hamjamiyat"),
]

LANGUAGES = [
    ("uz", "O‘zbekcha", "Uzbek"),
    ("en", "English", "English"),
    ("ru", "Русский", "Russian"),
]


class Command(BaseCommand):
    help = "Idempotently seed curriculum, quizzes, tasks, games, ranks, achievements and site content."

    def add_arguments(self, parser):
        parser.add_argument("--skip-games", action="store_true")
        parser.add_argument("--skip-content", action="store_true")

    def handle(self, *args, **options):
        start = timezone.now()
        self.stdout.write(self.style.MIGRATE_HEADING("Virus-Coding seed boshlanmoqda..."))
        self._seed_site()
        self._seed_ranks()
        self._seed_achievements()
        self._seed_faqs()
        self._seed_languages()
        self._seed_chat()
        if not options["skip_content"]:
            self._seed_curriculum()
        if not options["skip_games"]:
            self._seed_games()
        try:
            cache.clear()
        except Exception:  # noqa: BLE001
            pass
        duration = (timezone.now() - start).total_seconds()
        self.stdout.write(self.style.SUCCESS(f"Seed tugadi ({duration:.1f}s)."))
        self.stdout.write(
            f"Kurslar: {Course.objects.count()} | Darslar: {Lesson.objects.count()} | "
            f"Savollar: {Question.objects.count()} | Coding tasks: {CodingTask.objects.count()} | "
            f"Test cases: {TestCase.objects.count()} | O‘yinlar: {Game.objects.count()}"
        )

    def _seed_site(self):
        SiteSettings.load()
        try:
            Site.objects.update_or_create(
                pk=1,
                defaults={"domain": settings.ALLOWED_HOSTS[0] if settings.ALLOWED_HOSTS else "localhost:8000", "name": "Virus-Coding"},
            )
        except Exception:  # noqa: BLE001
            pass

    def _seed_ranks(self):
        for order, (slug, name, min_xp, color, icon) in enumerate(RANKS):
            next_min = RANKS[order + 1][2] if order + 1 < len(RANKS) else None
            Rank.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "min_xp": min_xp,
                    "max_xp": next_min - 1 if next_min else None,
                    "color": color,
                    "icon": icon,
                    "badge": name,
                    "order": order,
                },
            )
        self.stdout.write(f"  {len(RANKS)} rank tayyor.")

    def _seed_achievements(self):
        for order, data in enumerate(ACHIEVEMENTS):
            slug, title, description, condition, threshold, value, _x, icon, color, xp = data
            Achievement.objects.update_or_create(
                slug=slug,
                defaults={
                    "title": title,
                    "description": description,
                    "condition_type": condition,
                    "threshold": threshold,
                    "condition_value": value,
                    "icon": icon,
                    "color": color,
                    "xp_reward": xp,
                    "order": order,
                    "is_secret": slug == "virus-legend",
                },
            )
        self.stdout.write(f"  {len(ACHIEVEMENTS)} achievement tayyor.")

    def _seed_faqs(self):
        for order, (question, answer, category) in enumerate(FAQS):
            FAQ.objects.get_or_create(
                question=question,
                defaults={"answer": answer, "category": category, "order": order},
            )

    def _seed_languages(self):
        for order, (code, native, english) in enumerate(LANGUAGES):
            Language.objects.update_or_create(
                code=code,
                defaults={
                    "native_name": native,
                    "english_name": english,
                    "is_active": True,
                    "order": order,
                },
            )
        self.stdout.write(f"  {len(LANGUAGES)} til tayyor.")

    def _seed_chat(self):
        rooms = ensure_global_rooms()
        general = next((room for room in rooms if room.slug == "general"), None)
        if general and not general.messages.exists():
            Message.objects.create(
                room=general,
                sender_uuid=None,
                sender_username="Virus-Coding",
                message_type=Message.Type.SYSTEM,
                content="Hamjamiyatga xush kelibsiz! Savollaringizni odob bilan bering va bir-biringizga yordam qiling.",
            )

    def _seed_curriculum(self):
        category_orders = {"frontend": 0, "backend": 0, "fullstack": 0}
        for course_data in COURSES:
            category_orders[course_data.category] += 1
            order = category_orders[course_data.category]
            with transaction.atomic(using="default"):
                course, created = Course.objects.get_or_create(
                    slug=course_data.slug,
                    defaults={
                        "title": course_data.title,
                        "subtitle": course_data.subtitle,
                        "description": course_data.description,
                        "category": course_data.category,
                        "level": course_data.level,
                        "language_code": "uz",
                        "icon": course_data.icon,
                        "accent": course_data.accent,
                        "duration_minutes": len(course_data.lessons) * 30,
                        "xp_reward": 500,
                        "order": order,
                        "is_published": True,
                        "is_featured": order <= 3,
                        "instructor_name": "Virus-Coding Engineering Team",
                    },
                )
                if created:
                    CourseTranslation.objects.create(
                        course=course,
                        language_code="en",
                        title=course_data.title_en,
                        subtitle=course_data.subtitle_en,
                        description=course_data.description_en,
                    )
                else:
                    CourseTranslation.objects.get_or_create(
                        course=course,
                        language_code="en",
                        defaults={
                            "title": course_data.title_en,
                            "subtitle": course_data.subtitle_en,
                            "description": course_data.description_en,
                        },
                    )
                ru_translation = get_course_translation(course_data.slug, "ru")
                if ru_translation is not None:
                    CourseTranslation.objects.get_or_create(
                        course=course,
                        language_code="ru",
                        defaults={
                            "title": ru_translation["title"],
                            "subtitle": ru_translation["subtitle"],
                            "description": ru_translation["description"],
                        },
                    )
                module, _ = Module.objects.get_or_create(
                    course=course,
                    order=1,
                    defaults={
                        "title": "Asosiy o‘quv yo‘li",
                        "description": f"{course.title} bo‘yicha ketma-ket amaliy darslar.",
                    },
                )
                siblings = course_data.lessons
                for lesson_index, lesson_data in enumerate(course_data.lessons, start=1):
                    lesson_slug = f"{lesson_index:02d}-{slugify(lesson_data.title)[:120]}"
                    lesson, lesson_created = Lesson.objects.get_or_create(
                        course=course,
                        slug=lesson_slug,
                        defaults={
                            "module": module,
                            "title": lesson_data.title,
                            "summary": lesson_data.summary,
                            "content": render_lesson_markdown(course_data, lesson_data),
                            "objectives": lesson_data.points,
                            "key_points": lesson_data.points,
                            "common_mistakes": [lesson_data.mistake],
                            "estimated_minutes": 25,
                            "xp_reward": 20,
                            "order": lesson_index,
                            "is_published": True,
                        },
                    )
                    self._seed_quiz(lesson, lesson_data, siblings)
                    self._seed_tasks(course, course_data, lesson, lesson_data, lesson_index)
                self._seed_course_translations(course, course_data, module)
                self._seed_capstone_translations(course, course_data)
            self.stdout.write(f"  Kurs tayyor: {course.title}")

    def _seed_capstone_translations(self, course, course_data):
        capstone_task = CodingTask.objects.filter(
            lesson__course=course, slug="capstone"
        ).first()
        if capstone_task is None:
            return
        language_defaults = {
            "en": ("English", "English"),
            "ru": ("Русский", "Russian"),
        }
        entries = []
        for code in ("en", "ru"):
            native_name, english_name = language_defaults[code]
            language, _ = Language.objects.get_or_create(
                code=code,
                defaults={
                    "native_name": native_name,
                    "english_name": english_name,
                    "is_active": True,
                },
            )
            payload = build_capstone_payload(course_data, lang=code)
            entries.extend(
                [
                    TranslationEntry(
                        language=language,
                        namespace="coding.codingtask",
                        key=f"{capstone_task.pk}.title",
                        value=payload["title"][:220],
                        is_published=True,
                    ),
                    TranslationEntry(
                        language=language,
                        namespace="coding.codingtask",
                        key=f"{capstone_task.pk}.description",
                        value=payload["description"],
                        is_published=True,
                    ),
                ]
            )
            for hint_index, hint in enumerate(payload["hints"]):
                entries.append(
                    TranslationEntry(
                        language=language,
                        namespace="coding.codingtask",
                        key=f"{capstone_task.pk}.hints.{hint_index}",
                        value=hint,
                        is_published=True,
                    )
                )
        TranslationEntry.objects.bulk_create(
            entries, ignore_conflicts=True, batch_size=200
        )

    def _seed_course_translations(self, course, course_data, module):
        if not any(get_course_translation(course_data.slug, code) for code in ("en", "ru")):
            return
        lessons_by_order = {
            lesson.order: lesson for lesson in Lesson.objects.filter(course=course)
        }
        language_defaults = {
            "en": ("English", "English"),
            "ru": ("Русский", "Russian"),
        }
        for code in ("en", "ru"):
            meta = get_course_translation(course_data.slug, code)
            if meta is None:
                continue
            native_name, english_name = language_defaults[code]
            language, _ = Language.objects.get_or_create(
                code=code,
                defaults={
                    "native_name": native_name,
                    "english_name": english_name,
                    "is_active": True,
                },
            )
            localized_lessons = get_localized_lessons(course_data, code)
            entries = [
                TranslationEntry(
                    language=language,
                    namespace="courses.course",
                    key=f"{course.pk}.title",
                    value=meta["title"],
                    is_published=True,
                ),
                TranslationEntry(
                    language=language,
                    namespace="courses.course",
                    key=f"{course.pk}.subtitle",
                    value=meta["subtitle"],
                    is_published=True,
                ),
                TranslationEntry(
                    language=language,
                    namespace="courses.course",
                    key=f"{course.pk}.description",
                    value=meta["description"],
                    is_published=True,
                ),
                TranslationEntry(
                    language=language,
                    namespace="courses.module",
                    key=f"{module.pk}.title",
                    value=MODULE_TITLES[code],
                    is_published=True,
                ),
                TranslationEntry(
                    language=language,
                    namespace="courses.module",
                    key=f"{module.pk}.description",
                    value=MODULE_DESCRIPTIONS[code].format(title=meta["title"]),
                    is_published=True,
                ),
            ]
            quiz_copy = QUIZ_COPY[code]
            for lesson_index, (lesson_data, localized_lesson) in enumerate(
                zip(course_data.lessons, localized_lessons, strict=True), start=1
            ):
                lesson = lessons_by_order.get(lesson_index)
                if lesson is None:
                    continue
                content = render_lesson_markdown(course_data, localized_lesson, lang=code)
                entries.extend(
                    [
                        TranslationEntry(
                            language=language,
                            namespace="lessons.lesson",
                            key=f"{lesson.pk}.title",
                            value=localized_lesson.title,
                            is_published=True,
                        ),
                        TranslationEntry(
                            language=language,
                            namespace="lessons.lesson",
                            key=f"{lesson.pk}.summary",
                            value=localized_lesson.summary,
                            is_published=True,
                        ),
                        TranslationEntry(
                            language=language,
                            namespace="lessons.lesson",
                            key=f"{lesson.pk}.content",
                            value=content,
                            is_published=True,
                        ),
                    ]
                )
                for point_index, point in enumerate(localized_lesson.points):
                    for field_name in ("objectives", "key_points"):
                        entries.append(
                            TranslationEntry(
                                language=language,
                                namespace="lessons.lesson",
                                key=f"{lesson.pk}.{field_name}.{point_index}",
                                value=point,
                                is_published=True,
                            )
                        )
                entries.append(
                    TranslationEntry(
                        language=language,
                        namespace="lessons.lesson",
                        key=f"{lesson.pk}.common_mistakes.0",
                        value=localized_lesson.mistake,
                        is_published=True,
                    )
                )
                quiz = Quiz.objects.filter(lesson=lesson).first()
                if quiz is not None:
                    entries.extend(
                        [
                            TranslationEntry(
                                language=language,
                                namespace="quizzes.quiz",
                                key=f"{quiz.pk}.title",
                                value=quiz_copy["title"].format(lesson=localized_lesson.title),
                                is_published=True,
                            ),
                            TranslationEntry(
                                language=language,
                                namespace="quizzes.quiz",
                                key=f"{quiz.pk}.instructions",
                                value=quiz_copy["instructions"],
                                is_published=True,
                            ),
                        ]
                    )
                    payload = build_quiz_payload(
                        localized_lesson,
                        localized_lessons,
                        lang=code,
                        shuffle_key=lesson_data.title,
                    )
                    questions = list(Question.objects.filter(quiz=quiz).order_by("order"))
                    for question_index, question in enumerate(questions):
                        if question_index >= len(payload):
                            break
                        question_data = payload[question_index]
                        entries.extend(
                            [
                                TranslationEntry(
                                    language=language,
                                    namespace="quizzes.question",
                                    key=f"{question.pk}.text",
                                    value=question_data["text"],
                                    is_published=True,
                                ),
                                TranslationEntry(
                                    language=language,
                                    namespace="quizzes.question",
                                    key=f"{question.pk}.explanation",
                                    value=question_data["explanation"],
                                    is_published=True,
                                ),
                            ]
                        )
                        answers = list(Answer.objects.filter(question=question).order_by("order"))
                        for answer_index, answer in enumerate(answers):
                            if answer_index >= len(question_data["answers"]):
                                break
                            entries.append(
                                TranslationEntry(
                                    language=language,
                                    namespace="quizzes.answer",
                                    key=f"{answer.pk}.text",
                                    value=question_data["answers"][answer_index]["text"],
                                    is_published=True,
                                )
                            )
                task_payloads = build_task_payloads(
                    course_data, localized_lesson, lesson_index, lang=code
                )
                task_objects = {
                    task.slug: task for task in CodingTask.objects.filter(lesson=lesson)
                }
                for task_payload in task_payloads:
                    task = task_objects.get(task_payload["slug"])
                    if task is None:
                        continue
                    entries.extend(
                        [
                            TranslationEntry(
                                language=language,
                                namespace="coding.codingtask",
                                key=f"{task.pk}.title",
                                value=task_payload["title"][:220],
                                is_published=True,
                            ),
                            TranslationEntry(
                                language=language,
                                namespace="coding.codingtask",
                                key=f"{task.pk}.description",
                                value=task_payload["description"],
                                is_published=True,
                            ),
                        ]
                    )
                    for hint_index, hint in enumerate(task_payload["hints"]):
                        entries.append(
                            TranslationEntry(
                                language=language,
                                namespace="coding.codingtask",
                                key=f"{task.pk}.hints.{hint_index}",
                                value=hint,
                                is_published=True,
                            )
                        )
            TranslationEntry.objects.bulk_create(
                entries, ignore_conflicts=True, batch_size=500
            )

    def _seed_quiz(self, lesson, lesson_data, siblings):
        quiz, created = Quiz.objects.get_or_create(
            lesson=lesson,
            defaults={
                "title": f"{lesson_data.title} — bilim testi",
                "instructions": "5 ta savol. O‘tish uchun kamida 4 ta to‘g‘ri javob kerak.",
                "pass_score": 4,
                "total_questions": 5,
                "xp_reward": 50,
                "is_published": True,
            },
        )
        if not created and quiz.questions.count() == 5:
            return
        if quiz.questions.exists():
            # Only rebuild an incomplete auto-generated quiz; complete quizzes are
            # treated as admin-owned content.
            if quiz.questions.count() < 5:
                quiz.questions.all().delete()
            else:
                return
        payload = build_quiz_payload(lesson_data, siblings)
        question_objects = []
        for question_data in payload:
            question = Question(
                quiz=quiz,
                text=question_data["text"],
                explanation=question_data["explanation"],
                order=question_data["order"],
            )
            question_objects.append((question, question_data["answers"]))
        Question.objects.bulk_create([item[0] for item in question_objects])
        answers = []
        for question, answer_data in question_objects:
            for answer in answer_data:
                answers.append(
                    Answer(
                        question=question,
                        text=answer["text"],
                        is_correct=answer["is_correct"],
                        order=answer["order"],
                    )
                )
        Answer.objects.bulk_create(answers)

    def _seed_tasks(self, course, course_data, lesson, lesson_data, lesson_index):
        payloads = build_task_payloads(course_data, lesson_data, lesson_index)
        if lesson_index == len(course_data.lessons):
            payloads.append(build_capstone_payload(course_data, lang="uz"))
        existing = {
            task.slug: task for task in CodingTask.objects.filter(lesson=lesson)
        }
        created_tasks = []
        for payload in payloads:
            if payload["slug"] in existing:
                continue
            task = CodingTask(
                lesson=lesson,
                slug=payload["slug"],
                title=payload["title"][:220],
                description=payload["description"],
                difficulty=payload["difficulty"],
                language=payload["language"],
                starter_code=payload["starter_code"],
                solution_code=payload["solution_code"],
                hints=payload["hints"],
                xp_reward=payload["xp_reward"],
                order=payload.get(
                    "order",
                    {"easy": 1, "medium": 2, "hard": 3}[payload["difficulty"]],
                ),
                is_required=payload.get("is_required", True),
                is_published=True,
                time_limit_seconds=5,
                memory_limit_mb=128,
                fixture_sql=payload.get("fixture_sql", ""),
            )
            created_tasks.append((task, payload["tests"]))
        if created_tasks:
            CodingTask.objects.bulk_create([item[0] for item in created_tasks])
            test_objects = []
            for task, tests in created_tasks:
                for test_order, test in enumerate(tests, start=1):
                    if payload["language"] == "sql":
                        expected, fixture = test
                    else:
                        fixture, expected = test
                    test_objects.append(
                        TestCase(
                            task=task,
                            name="Namuna test" if test_order == 1 else f"Yashirin test {test_order - 1}",
                            input_data=fixture,
                            expected_output=expected,
                            is_hidden=test_order != 1,
                            match_type=TestCase.MatchType.NORMALIZED,
                            order=test_order,
                        )
                    )
            TestCase.objects.bulk_create(test_objects)
        # Repair partially created tasks from an interrupted previous attempt.
        for payload in payloads:
            task = existing.get(payload["slug"]) or CodingTask.objects.filter(lesson=lesson, slug=payload["slug"]).first()
            if task and not task.test_cases.exists():
                tests = payload["tests"]
                objects = []
                for test_order, test in enumerate(tests, start=1):
                    if payload["language"] == "sql":
                        expected, fixture = test
                    else:
                        fixture, expected = test
                    objects.append(
                        TestCase(
                            task=task,
                            name="Namuna test" if test_order == 1 else f"Yashirin test {test_order - 1}",
                            input_data=fixture,
                            expected_output=expected,
                            is_hidden=test_order != 1,
                            match_type=TestCase.MatchType.NORMALIZED,
                            order=test_order,
                        )
                    )
                TestCase.objects.bulk_create(objects)

    def _seed_games(self):
        for game_data in GAMES:
            game, _ = Game.objects.update_or_create(
                slug=game_data["slug"],
                defaults={
                    "title": game_data["title"],
                    "description": game_data["description"],
                    "category": game_data["category"],
                    "engine": game_data["engine"],
                    "difficulty": game_data["difficulty"],
                    "icon": game_data["icon"],
                    "accent": game_data["accent"],
                    "xp_reward": game_data["xp_reward"],
                    "time_limit_seconds": game_data.get("time_limit_seconds", 0),
                    "order": game_data["order"],
                    "is_published": True,
                },
            )
            for level_data in game_data["levels"]:
                GameLevel.objects.update_or_create(
                    game=game,
                    level_number=level_data["level_number"],
                    defaults={
                        "title": level_data["title"],
                        "prompt": level_data["prompt"],
                        "challenge": level_data["challenge"],
                        "correct_answer": level_data["correct_answer"],
                        "hints": level_data["hints"],
                        "explanation": level_data["explanation"],
                        "points": level_data["points"],
                        "time_limit_seconds": level_data.get("time_limit_seconds", 0),
                    },
                )
        self.stdout.write(f"  {len(GAMES)} o‘yin tayyor.")
