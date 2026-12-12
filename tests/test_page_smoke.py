from __future__ import annotations

from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from apps.chat.services import ensure_global_rooms
from apps.coding.models import CodingTask
from apps.games.models import Game, GameLevel
from apps.lessons.models import UserProgress

from .base import DualDBTestCase, make_course, make_lesson, make_user


def make_game(slug="smoke-game"):
    game = Game.objects.create(
        slug=slug,
        title="Smoke Game",
        description="Smoke test game.",
        category="javascript",
        engine="choice",
        difficulty="easy",
        xp_reward=10,
        order=1,
    )
    GameLevel.objects.create(
        game=game,
        level_number=1,
        title="Level 1",
        prompt="Pick A",
        challenge={"options": ["A", "B"]},
        correct_answer="A",
        points=10,
    )
    return game


class PublicPageSmokeTests(DualDBTestCase):
    def test_public_pages_and_auth_entries_load(self):
        course = make_course(slug="smoke-public-course", title="Smoke Public Course")
        make_lesson(course, slug="smoke-public-lesson")
        game = make_game("smoke-public-game")

        urls = [
            reverse("core:home"),
            reverse("core:about"),
            reverse("core:roadmap", args=["frontend"]),
            reverse("core:roadmap", args=["backend"]),
            reverse("core:roadmap", args=["fullstack"]),
            reverse("core:courses"),
            reverse("core:course_detail", args=[course.slug]),
            reverse("core:help"),
            reverse("core:contact"),
            reverse("core:privacy"),
            reverse("core:terms"),
            reverse("core:search") + "?q=Smoke",
            reverse("games:list"),
            reverse("accounts:login"),
            reverse("accounts:register"),
            reverse("accounts:password_reset"),
            reverse("accounts:password_reset_done"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, url)

        self.assertEqual(
            self.client.get(reverse("accounts:teacher_apply")).status_code, 302
        )
        self.assertEqual(self.client.get(reverse("chat:index")).status_code, 302)
        self.assertEqual(
            self.client.get(reverse("games:detail", args=[game.slug])).status_code,
            302,
        )
        self.assertEqual(self.client.get("/missing-smoke-page/").status_code, 404)


class AuthenticatedPageSmokeTests(DualDBTestCase):
    def test_member_pages_load(self):
        user = make_user(username="smoke_member")
        self.client.force_login(user)
        course = make_course(slug="smoke-member-course", title="Smoke Member Course")
        lesson = make_lesson(course, slug="smoke-member-lesson")
        task = CodingTask.objects.create(
            lesson=lesson,
            slug="smoke-member-task",
            title="Smoke task",
            description="Implement it.",
            difficulty="easy",
            language="python",
            starter_code="",
            solution_code="print(1)\n",
            fixture_sql="",
            time_limit_seconds=5,
        )
        game = make_game("smoke-member-game")
        ensure_global_rooms()
        UserProgress.objects.create(
            user_uuid=user.uuid,
            lesson=lesson,
            theory_completed=True,
            quiz_passed=True,
        )

        urls = [
            reverse("dashboard:home"),
            reverse("dashboard:profile", args=[user.username]),
            reverse("dashboard:settings") + "?tab=profile",
            reverse("dashboard:settings") + "?tab=preferences",
            reverse("dashboard:settings") + "?tab=security",
            reverse("dashboard:sessions"),
            reverse("gamification:achievements"),
            reverse("certificates:list"),
            reverse("notifications:list"),
            reverse("chat:index"),
            reverse("chat:requests"),
            reverse("community:list"),
            reverse("community:ask"),
            reverse("coding:challenges"),
            reverse("coding:playground"),
            reverse("coding:editor", args=[task.pk]),
            reverse("games:list"),
            reverse("games:detail", args=[game.slug]),
            reverse("accounts:teacher_apply"),
            reverse("accounts:login_history"),
            reverse("accounts:export"),
            reverse("accounts:delete"),
            reverse("accounts:two_factor_setup"),
            reverse("lessons:detail", args=[course.slug, lesson.slug]),
            reverse("lessons:tasks", args=[course.slug, lesson.slug]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, url)

        self.assertEqual(
            self.client.get(reverse("accounts:two_factor_disable")).status_code,
            302,
        )
        self.assertEqual(
            self.client.get(reverse("accounts:two_factor_recovery_codes")).status_code,
            302,
        )

        self.assertEqual(
            self.client.get(reverse("control_panel:overview")).status_code, 403
        )
        self.assertEqual(
            self.client.get(reverse("teacher:dashboard")).status_code, 404
        )


class ControlPanelPageSmokeTests(DualDBTestCase):
    def test_every_control_panel_page_loads(self):
        admin = make_user(username="smoke_admin", role="administrator")
        admin.is_staff = True
        admin.save(using="auth")
        self.client.force_login(admin)
        course = make_course(slug="smoke-panel-course", title="Smoke Panel Course")

        up = {
            "required_ok": True,
            "databases": {"default": "up", "auth": "up"},
            "checked_at": timezone.now().isoformat(),
            "error_codes": {},
            "monotonic": 1,
        }
        urls = [
            reverse("control_panel:overview"),
            reverse("control_panel:users"),
            reverse("control_panel:teacher_applications"),
            reverse("control_panel:submissions"),
            reverse("control_panel:content_list", args=["courses"]),
            reverse("control_panel:content_create", args=["courses"]),
            reverse("control_panel:language_content_list", args=["languages"]),
            reverse("control_panel:translation_courses"),
            reverse("control_panel:translation_editor", args=[course.pk]),
            reverse("control_panel:reports"),
            reverse("control_panel:monitoring"),
            reverse("control_panel:analytics"),
            reverse("control_panel:backups"),
            reverse("control_panel:announcements"),
            reverse("control_panel:teachers"),
            reverse("control_panel:classes"),
            reverse("control_panel:chat_moderation"),
            reverse("control_panel:qa"),
            reverse("control_panel:support"),
            reverse("control_panel:certificates"),
            reverse("control_panel:notifications"),
            reverse("control_panel:settings"),
            reverse("control_panel:service_mode"),
            reverse("control_panel:email"),
            reverse("control_panel:security"),
            reverse("control_panel:xp"),
            "/database-maintenance/",
        ]
        with patch("apps.control_panel.views.fresh_snapshot", return_value=up), patch(
            "apps.control_panel.views.check_redis", return_value="up"
        ), patch(
            "apps.control_panel.maintenance.fresh_snapshot", return_value=up
        ), patch(
            "apps.control_panel.maintenance.check_redis", return_value="up"
        ):
            for url in urls:
                with self.subTest(url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200, url)

        from apps.control_panel.registry import CONTENT_REGISTRY

        for slug, config in CONTENT_REGISTRY.items():
            if config.get("module") == "content":
                list_url = reverse("control_panel:content_list", args=[slug])
                create_url = reverse("control_panel:content_create", args=[slug])
            elif config.get("module") == "languages":
                list_url = reverse("control_panel:language_content_list", args=[slug])
                create_url = reverse("control_panel:language_content_create", args=[slug])
            else:
                continue
            with self.subTest(url=list_url):
                response = self.client.get(list_url)
                self.assertEqual(response.status_code, 200, list_url)
            with self.subTest(url=create_url):
                response = self.client.get(create_url)
                self.assertEqual(response.status_code, 200, create_url)
