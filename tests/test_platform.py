from __future__ import annotations

import tempfile
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.services import RateLimitError, check_login_rate_limit, register_failed_login
from apps.certificates.models import Certificate
from apps.certificates.services import build_certificate_pdf, issue_certificate
from apps.chat.models import ChatRoom, Message
from apps.chat.services import ChatError, ensure_global_rooms, get_or_create_private_room, send_message, send_message_request, respond_message_request
from apps.coding.models import CodingTask
from apps.core.models import Report
from apps.core.services import render_markdown
from apps.courses.models import Course, CourseTranslation
from apps.gamification.activity import retention_cutoff
from apps.gamification.models import DailyActivity, Rank, UserXP, XPTransaction
from apps.gamification.services import award_xp
from apps.games.models import Game, GameLevel, GameResult
from apps.games.services import submit_level
from apps.leaderboard.services import build_leaderboard
from apps.lessons.models import Enrollment
from apps.translations.services import localize_course, localize_lesson
from apps.notifications.models import Notification
from apps.notifications.services import mark_all_read

from .base import DualDBTestCase, make_course, make_lesson, make_user

User = get_user_model()


class RoutingAndHealthTests(DualDBTestCase):
    def test_homepage_explains_platform_without_admin_references(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        for text in (
            "Virus-Coding haqida",
            "Qanday ishlaydi?",
            "Platforma imkoniyatlari",
            "Natijangiz",
            "Yordam markazi",
        ):
            self.assertContains(response, text)
        html = response.content.decode().lower()
        self.assertNotIn("admin", html)
        self.assertNotIn("control panel", html)

    def test_practice_and_community_nav_require_login(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'data-auth-nav="practice"')
        self.assertNotContains(response, 'data-auth-nav="community"')
        self.assertNotContains(response, 'href="/editor/"')

        user = make_user(username="nav_member")
        self.client.force_login(user)
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-auth-nav="practice"')
        self.assertContains(response, 'data-auth-nav="community"')
        self.assertContains(response, 'href="/editor/"')

    def test_database_router_separates_identity_and_content(self):
        from django.db import router

        self.assertEqual(router.db_for_read(User), "auth")
        self.assertEqual(router.db_for_read(Course), "default")
        self.assertFalse(router.allow_migrate("auth", "courses"))
        self.assertFalse(router.allow_migrate("default", "accounts"))
        user = make_user()
        profile = user.profile
        self.assertTrue(router.allow_relation(user, profile))
        self.assertFalse(router.allow_relation(user, make_course()))
        self.assertEqual(user.uuid, user.pk)

    def test_health_endpoints(self):
        up = {
            "required_ok": True,
            "databases": {"default": "up", "auth": "up"},
            "checked_at": timezone.now().isoformat(),
            "error_codes": {},
            "monotonic": 1,
        }
        with patch("apps.monitoring.health.check_databases", return_value=up), patch(
            "apps.monitoring.health.check_redis", return_value="up"
        ):
            for name in ("core:health_live", "core:health_ready", "core:health"):
                response = self.client.get(reverse(name))
                self.assertIn(response.status_code, {200, 503})
                self.assertIn("status", response.json())

    @override_settings(STRICT_DATABASE_MODE=True)
    def test_database_outage_returns_503_maintenance_page(self):
        down = {
            "required_ok": False,
            "databases": {"default": "down", "auth": "up"},
            "checked_at": timezone.now().isoformat(),
            "error_codes": {"default": "OperationalError"},
            "monotonic": 0,
        }
        with patch("apps.monitoring.middleware.cached_snapshot", return_value=down):
            response = self.client.get("/")
            self.assertEqual(response.status_code, 503)
            self.assertIn("Texnik xizmat", response.content.decode())
            self.assertEqual(response["Retry-After"], "10")
            live = self.client.get(reverse("core:health_live"))
            self.assertEqual(live.status_code, 200)

    def test_database_outage_readiness_returns_503(self):
        down = {
            "required_ok": False,
            "databases": {"default": "down", "auth": "down"},
            "checked_at": timezone.now().isoformat(),
            "error_codes": {},
            "monotonic": 0,
        }
        with patch("apps.monitoring.health.check_databases", return_value=down):
            response = self.client.get(reverse("core:health_ready"))
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["status"], "unavailable")


class LeaderboardAndGameTests(DualDBTestCase):
    def test_leaderboard_visibility_order_and_weekly_period(self):
        rank = Rank.objects.create(slug="test-rank", name="Test Rank", min_xp=0)
        users = [make_user(username=f"leader{i}") for i in range(4)]
        for index, user in enumerate(users):
            UserXP.objects.create(user_uuid=user.uuid, total_xp=100 * (4 - index), rank=rank)
        hidden = users[-1]
        profile = hidden.profile
        profile.public_leaderboard = False
        profile.save()
        staff = make_user(username="staff_leader")
        staff.is_staff = True
        staff.save(using="auth")
        UserXP.objects.create(user_uuid=staff.uuid, total_xp=9999, rank=rank)
        leaderboard = build_leaderboard("global", "all", current_user=users[0])
        names = [entry["username"] for entry in leaderboard["entries"]]
        self.assertIn(users[0].username, names)
        self.assertNotIn(hidden.username, names)
        self.assertNotIn(staff.username, names)
        self.assertGreaterEqual(leaderboard["entries"][0]["xp"], leaderboard["entries"][-1]["xp"])
        self.assertIsNotNone(leaderboard["current_entry"])

        award_xp(users[1].uuid, 60, XPTransaction.Reason.GAME, uuid.uuid4(), "Weekly boost", evaluate=False)
        weekly = build_leaderboard("weekly", "weekly", current_user=users[1])
        self.assertEqual(weekly["entries"][0]["username"], users[1].username)

    def test_game_scoring_is_backend_validated_and_xp_is_idempotent(self):
        user = make_user(username="game_user")
        rank = Rank.objects.create(slug="game-rank", name="Game Rank", min_xp=0)
        game = Game.objects.create(
            slug="test-game",
            title="Test Game",
            description="Test",
            category="javascript",
            engine="choice",
            difficulty="easy",
            xp_reward=30,
            order=1,
        )
        level1 = GameLevel.objects.create(
            game=game,
            level_number=1,
            title="Level 1",
            prompt="Pick A",
            challenge={"options": ["A", "B"]},
            correct_answer="A",
            points=100,
        )
        cache.clear()
        result = submit_level(user.uuid, level1, {"value": "A"}, duration_seconds=3)
        self.assertTrue(result["passed"])
        self.assertTrue(result["game_completed"])
        self.assertEqual(result["xp_awarded"], 30)
        xp = UserXP.objects.get(user_uuid=user.uuid)
        self.assertEqual(xp.total_xp, 30)
        second = submit_level(user.uuid, level1, {"value": "A"}, duration_seconds=2)
        xp.refresh_from_db()
        self.assertEqual(xp.total_xp, 30)
        self.assertEqual(second["total_score"] if "total_score" in second else second["progress"]["total_best"], 100)
        self.assertGreaterEqual(GameResult.objects.filter(user_uuid=user.uuid).count(), 2)

    def test_wrong_game_answer_does_not_pass(self):
        user = make_user()
        game = Game.objects.create(
            slug="wrong-game", title="Wrong Game", description="d", category="css",
            engine="fill", difficulty="easy", xp_reward=10, order=1,
        )
        level = GameLevel.objects.create(
            game=game, level_number=1, title="Fill", prompt="CSS property",
            challenge={"before": "color: ", "after": ";"}, correct_answer=["red"], points=50,
        )
        result = submit_level(user.uuid, level, {"value": "blue"})
        self.assertFalse(result["passed"])
        self.assertFalse(result["correct"])


class ActivityHeatmapTests(DualDBTestCase):
    def test_profile_heatmap_window_and_old_activity_purge(self):
        user = make_user(username="activity_user")
        today = timezone.localdate()
        DailyActivity.objects.create(
            user_uuid=user.uuid,
            date=today,
            lessons_completed=2,
            quizzes_completed=1,
            minutes_active=30,
        )
        recent = today - timedelta(days=10)
        DailyActivity.objects.create(
            user_uuid=user.uuid, date=recent, tasks_completed=1
        )
        old_date = today - timedelta(days=220)
        DailyActivity.objects.create(
            user_uuid=user.uuid, date=old_date, games_completed=1
        )

        response = self.client.get(reverse("dashboard:profile", args=[user.username]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "heatmap-grid")
        self.assertContains(response, "level-3")
        activity = response.context["activity"]
        self.assertEqual(activity["total"], 4)
        self.assertEqual(activity["total_minutes"], 30)
        self.assertEqual(activity["active_days"], 2)
        self.assertEqual(activity["start"], retention_cutoff(today))
        self.assertEqual(activity["end"], today)
        self.assertTrue(all(len(week["days"]) == 7 for week in activity["weeks"]))
        self.assertGreaterEqual(len(activity["weeks"]), 20)

        call_command("purge_activity", verbosity=0)
        self.assertTrue(DailyActivity.objects.filter(date=today).exists())
        self.assertTrue(DailyActivity.objects.filter(date=recent).exists())
        self.assertFalse(DailyActivity.objects.filter(date=old_date).exists())


class CertificateAndAdminTests(DualDBTestCase):
    def test_certificate_pdf_and_public_verification(self):
        user = make_user(username="certified_user")
        course = make_course(slug="certificate-course", title="Certificate Course")
        Enrollment.objects.create(user_uuid=user.uuid, course=course, is_completed=True, completed_at=timezone.now())
        media_root = tempfile.mkdtemp()
        with self.settings(MEDIA_ROOT=media_root):
            certificate = issue_certificate(user, course)
            self.assertIsNotNone(certificate)
            self.assertTrue(certificate.pdf_file)
            self.assertTrue(certificate.pdf_file.name.endswith(".pdf"))
            self.assertTrue(certificate.verification_url().endswith(str(certificate.certificate_id) + "/"))
        response = self.client.get(reverse("certificates:verify", args=[certificate.certificate_id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, user.username)
        self.assertContains(response, course.title)
        self.assertContains(response, "t.me/share/url")
        self.assertContains(response, "linkedin.com/sharing")
        self.client.force_login(user)
        listing = self.client.get(reverse("certificates:list"))
        self.assertEqual(listing.status_code, 200)
        self.assertContains(listing, certificate.course_title)
        self.assertContains(listing, "t.me/share/url")
        response = self.client.get(reverse("certificates:verify", args=[uuid.uuid4()]))
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "topilmadi", status_code=404)

    def test_certificate_uses_holder_name_issue_date_and_unicode_fonts(self):
        user = make_user(
            username="cert_holder",
            first_name="Abdurrahmon",
            last_name="Majidov Akmalovich",
        )
        course = make_course(slug="certificate-holder-course", title="Certificate Holder Course")
        Enrollment.objects.create(user_uuid=user.uuid, course=course, is_completed=True)
        media_root = tempfile.mkdtemp()
        with self.settings(MEDIA_ROOT=media_root):
            certificate = issue_certificate(user, course)
            self.assertIsNotNone(certificate)
            self.assertEqual(certificate.username, "Abdurrahmon Majidov Akmalovich")
            self.assertIsNotNone(certificate.issued_at)
            with certificate.pdf_file.open("rb") as pdf_file:
                self.assertEqual(pdf_file.read(5), b"%PDF-")
            pdf = build_certificate_pdf(certificate, "Абдурахмон Мажидов", "Основы Python")
            self.assertTrue(pdf.startswith(b"%PDF-"))
            self.assertGreater(len(pdf), 100_000)

    def test_control_panel_permissions_are_server_side(self):
        student = make_user(username="student_panel", role="student")
        client = Client()
        client.force_login(student)
        response = client.get("/control-panel/")
        self.assertEqual(response.status_code, 403)
        admin = make_user(username="admin_panel", role="administrator")
        admin.is_staff = True
        admin.save(using="auth")
        client.force_login(admin)
        response = client.get("/control-panel/")
        self.assertEqual(response.status_code, 200)
        response = client.get("/control-panel/content/courses/")
        self.assertEqual(response.status_code, 200)


class PrivacyAndSecurityTests(DualDBTestCase):
    def test_public_profile_contact_visibility_toggle(self):
        user = make_user(username="public_user", email="private@example.com")
        profile = user.profile
        profile.phone = "+998 90 123 45 67"
        profile.skills = "Python, Django, SQL"
        profile.country = "Uzbekistan"
        profile.date_of_birth = timezone.localdate() - timedelta(days=365 * 30)
        profile.bio = "Public bio"
        profile.show_contact_info = True
        profile.save()
        course = make_course(title="Profile Course")
        Enrollment.objects.create(user_uuid=user.uuid, course=course, is_completed=True)
        certificate = Certificate.objects.create(
            certificate_code="VC-2026-PROFILETEST",
            user_uuid=user.uuid,
            username=user.username,
            course=course,
            course_title=course.title,
        )
        response = self.client.get(reverse("dashboard:profile", args=[user.username]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "private@example.com")
        self.assertContains(response, profile.phone)
        self.assertContains(response, profile.country)
        self.assertContains(response, profile.public_birth_date)
        self.assertContains(response, "Python")
        self.assertContains(response, course.title)
        self.assertContains(response, certificate.certificate_code)
        self.assertContains(response, profile.bio)

        profile.show_contact_info = False
        profile.save()
        response = self.client.get(reverse("dashboard:profile", args=[user.username]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "private@example.com")
        self.assertNotContains(response, profile.phone)
        self.assertNotContains(response, profile.public_birth_date)
        self.assertContains(response, profile.country)
        self.assertContains(response, "Python")

    def test_markdown_xss_and_dangerous_urls_are_sanitized(self):
        rendered = render_markdown('[click](javascript:alert(1))\n\n<script>alert(1)</script>\n\n<img src=x onerror=alert(2)>')
        self.assertNotIn("<script>", rendered)
        self.assertNotIn("onerror", rendered)
        self.assertNotIn("javascript:", rendered)

    def test_csrf_is_enforced_for_unsafe_requests(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("core:contact"), {"name": "x", "email": "x@example.com", "subject": "x", "message": "x"})
        self.assertEqual(response.status_code, 403)

    def test_security_headers_are_present(self):
        response = self.client.get("/")
        csp = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("Permissions-Policy", response.headers)

    def test_login_rate_limit_locks_after_failures(self):
        cache.clear()
        for _ in range(5):
            register_failed_login("brute@example.com", "203.0.113.4")
        with self.assertRaises(RateLimitError):
            check_login_rate_limit("brute@example.com", "203.0.113.4")

    def test_notifications_mark_all_read(self):
        user = make_user()
        Notification.objects.create(recipient_uuid=user.uuid, kind="announcement", title="A")
        Notification.objects.create(recipient_uuid=user.uuid, kind="achievement", title="B")
        self.assertEqual(mark_all_read(user.uuid), 2)
        self.assertEqual(Notification.objects.filter(recipient_uuid=user.uuid, is_read=False).count(), 0)


class RedisFallbackCacheTests(SimpleTestCase):
    def test_cache_operations_fall_back_to_local_memory_when_redis_fails(self):
        from unittest.mock import patch

        from django.core.cache.backends.redis import RedisCache

        from apps.core.cache_backend import RedisFallbackCache

        backend = RedisFallbackCache("redis://127.0.0.1:1/0", {"TIMEOUT": 60})
        with patch.object(RedisCache, "set", side_effect=ConnectionError("redis down")):
            backend.set("fallback-key", "fallback-value", 60)
        with patch.object(RedisCache, "get", side_effect=ConnectionError("redis down")):
            self.assertEqual(backend.get("fallback-key"), "fallback-value")
            self.assertEqual(backend.get_many(["fallback-key"]), {"fallback-key": "fallback-value"})
        with patch.object(RedisCache, "delete", side_effect=ConnectionError("redis down")):
            self.assertTrue(backend.delete("fallback-key"))
        with patch.object(RedisCache, "get", side_effect=ConnectionError("redis down")):
            self.assertIsNone(backend.get("fallback-key"))


class FullStackCurriculumTests(DualDBTestCase):
    def test_fullstack_course_translations_are_seeded_for_english_and_russian(self):
        from django.core.cache import cache

        from apps.coding.models import CodingTask
        from apps.core.management.commands.seed_platform import Command
        from apps.core.seed_builders import render_lesson_markdown
        from apps.core.seed_curriculum import FULLSTACK
        from apps.core.seed_fullstack_i18n import (
            get_course_translation,
            get_localized_lessons,
        )
        from apps.courses.models import Course, CourseTranslation, Module
        from apps.lessons.models import Lesson
        from apps.quizzes.models import Quiz
        from apps.translations.content import localize_quiz, localize_task
        from apps.translations.models import TranslationEntry
        from apps.translations.services import localize_course, localize_lesson

        course_data = FULLSTACK[0]
        command = Command()
        course = Course.objects.create(
            slug=course_data.slug,
            title=course_data.title,
            subtitle=course_data.subtitle,
            description=course_data.description,
            category=course_data.category,
            level=course_data.level,
            language_code="uz",
            icon=course_data.icon,
            accent=course_data.accent,
            duration_minutes=len(course_data.lessons) * 30,
        )
        module = Module.objects.create(
            course=course,
            title="Asosiy o‘quv yo‘li",
            description=f"{course_data.title} bo‘yicha ketma-ket amaliy darslar.",
            order=1,
        )
        lessons = []
        for index, lesson_data in enumerate(course_data.lessons, start=1):
            lesson = Lesson.objects.create(
                course=course,
                module=module,
                slug=f"{index:02d}-fullstack-lesson",
                title=lesson_data.title,
                summary=lesson_data.summary,
                content=render_lesson_markdown(course_data, lesson_data),
                objectives=lesson_data.points,
                key_points=lesson_data.points,
                common_mistakes=[lesson_data.mistake],
                estimated_minutes=25,
                xp_reward=20,
                order=index,
                is_published=True,
            )
            command._seed_quiz(lesson, lesson_data, course_data.lessons)
            command._seed_tasks(course, course_data, lesson, lesson_data, index)
            lessons.append(lesson)
        for code in ("en", "ru"):
            meta = get_course_translation(course.slug, code)
            CourseTranslation.objects.create(
                course=course,
                language_code=code,
                title=meta["title"],
                subtitle=meta["subtitle"],
                description=meta["description"],
            )
        command._seed_course_translations(course, course_data, module)
        command._seed_capstone_translations(course, course_data)
        cache.clear()

        expected_en = get_localized_lessons(course_data, "en")
        expected_ru = get_localized_lessons(course_data, "ru")
        first_lesson = lessons[0]
        capstone = CodingTask.objects.get(lesson=lessons[-1], slug="capstone")
        self.assertFalse(capstone.is_required)
        for code, expected in (("en", expected_en), ("ru", expected_ru)):
            with self.subTest(language=code):
                self.assertTrue(
                    TranslationEntry.objects.filter(
                        language__code=code,
                        namespace="coding.codingtask",
                        key=f"{capstone.pk}.title",
                    ).exists()
                )
                localized_course = localize_course(course, code)
                self.assertEqual(localized_course.title, get_course_translation(course.slug, code)["title"])
                localized_lesson = localize_lesson(first_lesson, code)
                self.assertEqual(localized_lesson.title, expected[0].title)
                self.assertEqual(localized_lesson.summary, expected[0].summary)
                self.assertIn(expected[0].title, localized_lesson.content)
                self.assertEqual(
                    TranslationEntry.objects.filter(
                        language__code=code,
                        namespace="lessons.lesson",
                        key=f"{first_lesson.pk}.objectives.0",
                    ).values_list("value", flat=True).first(),
                    expected[0].points[0],
                )
                quiz = Quiz.objects.prefetch_related("questions__answers").get(lesson=first_lesson)
                localize_quiz(quiz, code)
                self.assertIn(expected[0].title, quiz.title)
                self.assertTrue(quiz.questions.all()[0].text.startswith("Which" if code == "en" else "К какой"))
                self.assertTrue(quiz.questions.all()[0].answers.all()[0].text)
                task = CodingTask.objects.get(lesson=first_lesson, slug="easy")
                original_description = task.description
                localize_task(task, code)
                self.assertIn(expected[0].title, task.title)
                self.assertNotEqual(task.description, original_description)
                self.assertEqual(len(task.hints), 2)

        entry_count = TranslationEntry.objects.filter(language__code__in=["en", "ru"]).count()
        command._seed_course_translations(course, course_data, module)
        command._seed_capstone_translations(course, course_data)
        self.assertEqual(
            TranslationEntry.objects.filter(language__code__in=["en", "ru"]).count(),
            entry_count,
        )

    def test_all_course_capstone_reference_solutions_pass(self):
        from apps.coding.executor import execute_raw
        from apps.core.seed_builders import build_capstone_payload
        from apps.core.seed_curriculum import COURSES

        for course in COURSES:
            payload = build_capstone_payload(course)
            self.assertEqual(payload["slug"], "capstone", course.slug)
            self.assertFalse(payload["is_required"])
            for test_case in payload["tests"]:
                if payload["language"] == "sql":
                    expected, fixture = test_case
                    result = execute_raw(
                        "sql", payload["solution_code"], fixture_sql=fixture
                    )
                else:
                    fixture, expected = test_case
                    result = execute_raw(
                        payload["language"], payload["solution_code"], stdin_data=fixture
                    )
                self.assertEqual(result.exit_code, 0, (course.slug, result.stderr))
                actual = "\n".join(
                    line.rstrip()
                    for line in result.stdout.replace("\r\n", "\n").strip().splitlines()
                )
                wanted = "\n".join(
                    line.rstrip()
                    for line in str(expected).replace("\r\n", "\n").strip().splitlines()
                )
                self.assertEqual(actual, wanted, (course.slug, fixture))

    def test_fullstack_curriculum_and_roadmap_levels(self):
        from collections import Counter

        from apps.core.seed_builders import build_quiz_payload, build_task_payloads, render_lesson_markdown
        from apps.core.seed_curriculum import FULLSTACK
        from apps.core.seed_fullstack_i18n import get_localized_lessons

        self.assertEqual(len(FULLSTACK), 10)
        self.assertEqual(
            Counter(course.level for course in FULLSTACK),
            {"beginner": 3, "intermediate": 3, "advanced": 4},
        )
        self.assertEqual(len({course.slug for course in FULLSTACK}), 10)
        for course in FULLSTACK:
            self.assertEqual(course.category, "fullstack")
            self.assertEqual(len(course.lessons), 5)
            for language_code in ("en", "ru"):
                localized = get_localized_lessons(course, language_code)
                self.assertEqual(len(localized), 5)
                self.assertTrue(all(lesson.title and lesson.summary and len(lesson.points) == 3 for lesson in localized))
            first_lesson = course.lessons[0]
            self.assertIn(first_lesson.title, render_lesson_markdown(course, first_lesson))
            self.assertEqual(len(build_quiz_payload(first_lesson, course.lessons)), 5)
            self.assertEqual(len(build_task_payloads(course, first_lesson, 1)), 3)

        sample_courses = {
            level: make_course(
                title=f"Full Stack {level} kursi",
                category="fullstack",
                level=level,
            )
            for level in ("beginner", "intermediate", "advanced")
        }
        user = make_user(username="roadmap_progress_user")
        Enrollment.objects.create(
            user_uuid=user.uuid,
            course=sample_courses["advanced"],
            is_completed=True,
            completed_at=timezone.now(),
        )
        Enrollment.objects.create(
            user_uuid=user.uuid,
            course=sample_courses["beginner"],
            is_completed=False,
        )
        self.client.force_login(user)
        response = self.client.get(reverse("core:roadmap", args=["fullstack"]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Full Stack Roadmap")
        self.assertContains(response, "Yakunlangan")
        self.assertContains(response, "Boshlangan")
        for level, course in sample_courses.items():
            self.assertContains(response, course.title)
            self.assertIn(course, response.context["grouped"][level])
            grouped_course = next(
                item for item in response.context["grouped"][level] if item.pk == course.pk
            )
            if level == "advanced":
                self.assertTrue(grouped_course.is_completed_by_user)
            if level == "beginner":
                self.assertTrue(grouped_course.is_started_by_user)
            if level == "intermediate":
                self.assertFalse(grouped_course.is_completed_by_user)
                self.assertFalse(grouped_course.is_started_by_user)

class TranslationAndResponsiveTests(DualDBTestCase):
    def test_default_is_uzbek_and_browser_language_is_suggested(self):
        response = self.client.get("/", HTTP_ACCEPT_LANGUAGE="ru")
        self.assertContains(response, "Kurslar")
        self.assertContains(response, "Brauzeringiz tili aniqlandi")
        self.assertIn("\u0420\u0443\u0441\u0441\u043a\u0438\u0439", response.content.decode("utf-8"))
        self.assertContains(response, 'lang="uz"')

    def test_navigation_translation_for_supported_languages(self):
        self.client.cookies["virus_language"] = "en"
        response = self.client.get("/")
        self.assertContains(response, "Courses")
        self.assertContains(response, 'dir="ltr"')
        self.client.cookies["virus_language"] = "ru"
        response = self.client.get("/")
        self.assertContains(response, "Курсы")
        self.assertContains(response, 'dir="ltr"')
        from django.conf import settings as django_settings

        self.assertEqual(len(django_settings.LANGUAGES), 3)

    def test_course_translation_and_untranslated_lesson_flag(self):
        course = make_course()
        lesson = make_lesson(course)
        CourseTranslation.objects.create(
            course=course, language_code="en", title="English title", subtitle="English subtitle", description="English description"
        )
        localized = localize_course(course, "en")
        self.assertTrue(localized.is_translated)
        self.assertEqual(localized.title, "English title")
        lesson_localized = localize_lesson(lesson, "en")
        self.assertFalse(lesson_localized.is_translated)
        self.assertEqual(lesson_localized.title, lesson.title)

    def test_responsive_and_accessibility_css_contract(self):
        from django.conf import settings
        from pathlib import Path

        css = (Path(settings.BASE_DIR) / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 720px)", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn(":focus-visible", css)
        self.assertIn(".nav-dropdown-panel", css)
        self.assertIn("top: 100%", css)
        # The panel is attached directly to the trigger so there is no hover gap.
        self.assertNotIn("top: calc(100% + 10px)", css)
        base_html = (Path(settings.BASE_DIR) / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertIn("closeTimer", base_html)
        self.assertIn('@mouseleave="hide()"', base_html)
        response = self.client.get("/")
        self.assertContains(response, 'name="viewport"')
        self.assertContains(response, "skip-link")


class ChatSecurityTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.user_a = make_user(username="chat_a")
        self.user_b = make_user(username="chat_b")
        self.user_b.profile.allow_private_messages = True
        self.user_b.profile.save()
        ensure_global_rooms()
        self.announcements = ChatRoom.objects.get(slug="announcements")
        self.general = ChatRoom.objects.get(slug="general")

    def test_announcements_are_read_only_for_students(self):
        with self.assertRaises(ChatError):
            send_message(self.user_a, self.announcements, "Hello")

    def test_private_room_access_requires_membership(self):
        user_c = make_user(username="chat_c")
        room = get_or_create_private_room(self.user_a.uuid, self.user_b.uuid)
        self.assertTrue(room.pk)
        with self.assertRaises(ChatError):
            # user_c is deliberately not a member of this private room.
            send_message(user_c, room, "Unauthorized")

    def test_message_request_accept_creates_private_room(self):
        request = send_message_request(self.user_a, self.user_b.uuid, "Salom")
        self.assertEqual(request.status, "pending")
        room, request = respond_message_request(self.user_b, request.pk, True)
        self.assertIsNotNone(room)
        self.assertEqual(room.kind, ChatRoom.Kind.PRIVATE)
        self.assertTrue(room.memberships.filter(user_uuid=self.user_a.uuid).exists())
        self.assertTrue(room.memberships.filter(user_uuid=self.user_b.uuid).exists())

    def test_minor_cold_messaging_is_blocked(self):
        self.user_b.profile.date_of_birth = timezone.localdate() - timedelta(days=365 * 15)
        self.user_b.profile.save()
        with self.assertRaises(ChatError):
            send_message_request(self.user_a, self.user_b.uuid, "Salom")

    def test_message_output_is_escaped_in_html(self):
        send_message(self.user_a, self.general, "<script>alert(1)</script>")
        self.client.force_login(self.user_a)
        response = self.client.get(reverse("chat:room", args=[self.general.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("<script>alert(1)</script>", response.content.decode())
        self.assertIn("&lt;script&gt;", response.content.decode())

    def test_private_room_unauthenticated_and_unauthorized_http(self):
        private = ChatRoom.objects.create(slug="private-test", name="Private", kind=ChatRoom.Kind.PRIVATE)
        self.client.force_login(self.user_a)
        response = self.client.get(reverse("chat:room", args=[private.pk]))
        self.assertEqual(response.status_code, 404)
