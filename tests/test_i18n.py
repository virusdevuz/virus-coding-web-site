from __future__ import annotations

from html import unescape
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext

from .base import DualDBTestCase, make_user


class AllLanguageCoverageTests(DualDBTestCase):
    """Every supported language must render a translated shell."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def test_each_language_renders_shell_and_direction(self):
        for code, name in settings.LANGUAGES:
            with self.subTest(language=code):
                client = Client()
                client.cookies[settings.LANGUAGE_COOKIE_NAME] = code
                with translation.override(code):
                    expected_courses = gettext("Kurslar")
                    expected_help = gettext("Yordam")
                    expected_hero = gettext("Kelajakni kod bilan qur.")
                response = client.get(reverse("core:home"))
                self.assertEqual(response.status_code, 200)
                html = unescape(response.content.decode())
                self.assertIn(f'<html lang="{code}"', html)
                expected_dir = "ltr"
                self.assertIn(f'dir="{expected_dir}"', html)
                header = html.split("<header", 1)[1].split("</header>", 1)[0]
                self.assertIn(expected_courses, header)
                self.assertIn(expected_help, header)
                self.assertIn(expected_hero, html)
                if code != "uz":
                    self.assertNotIn("bosh sahifa", header.lower())
                self.assertGreaterEqual(html.count("<option value="), 3)
                self.assertIn(f'<option value="{code}" selected', html)

    def test_language_switch_persists_cookie_for_every_language(self):
        for code, name in settings.LANGUAGES:
            with self.subTest(language=code):
                client = Client()
                response = client.post(
                    reverse("core:set_language"),
                    {"language": code, "next": reverse("core:courses")},
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("core:courses"))
                self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, code)
                page = client.get(reverse("core:courses"))
                self.assertIn(f'<html lang="{code}"', page.content.decode())

    def test_browser_language_is_suggested_without_changing_default(self):
        client = Client()
        response = client.get(reverse("core:home"), HTTP_ACCEPT_LANGUAGE="ru,en;q=0.8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("<html lang=\"uz\"", response.content.decode())
        suggestion = response.context.get("language_suggestion")
        self.assertIsNotNone(suggestion)
        self.assertEqual(suggestion["code"], "ru")
        self.assertEqual(suggestion["name"], "Русский")

    @override_settings(STRICT_DATABASE_MODE=True)
    def test_maintenance_page_honors_language_and_direction(self):
        down = {
            "required_ok": False,
            "databases": {"default": "down", "auth": "up"},
            "checked_at": "2026-12-06T00:00:00+00:00",
            "error_codes": {"default": "OperationalError"},
            "monotonic": 0,
        }
        for code, expected_dir in (("en", "ltr"), ("ru", "ltr")):
            with self.subTest(language=code):
                client = Client()
                client.cookies[settings.LANGUAGE_COOKIE_NAME] = code
                with patch("apps.monitoring.middleware.cached_snapshot", return_value=down):
                    response = client.get(reverse("core:home"))
                self.assertEqual(response.status_code, 503)
                html = response.content.decode()
                self.assertIn(f'<html lang="{code}"', html)
                self.assertIn(f'dir="{expected_dir}"', html)
                self.assertNotIn("Texnik xizmat rejimi", html)


class AuthenticatedLanguageTests(DualDBTestCase):
    """The signed-in shell must stay localized in every supported language."""

    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.client.force_login(self.user)
        from apps.chat.services import ensure_global_rooms

        ensure_global_rooms()
        self.pages = [
            (reverse("dashboard:home"), "Xush kelibsiz"),
            (reverse("dashboard:settings"), "Sozlamalar"),
            (reverse("coding:playground"), "Interactive Code Editor"),
            (reverse("games:list"), "Programming Games"),
            (reverse("chat:index"), "Global Chat"),
        ]

    def test_authenticated_pages_render_in_every_language(self):
        for code, name in settings.LANGUAGES:
            with self.subTest(language=code):
                self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = code
                with translation.override(code):
                    expected = [(url, gettext(key)) for url, key in self.pages]
                for url, marker in expected:
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200)
                    html = unescape(response.content.decode())
                    self.assertIn(f'<html lang="{code}"', html)
                    self.assertIn(marker, html)
                    expected_dir = "ltr"
                    self.assertIn(f'dir="{expected_dir}"', html)

    def test_preferences_form_saves_language_and_native_labels(self):
        response = self.client.post(
            reverse("dashboard:settings"),
            {
                "form_name": "preferences",
                "language": "ru",
                "theme": "dark",
                "daily_goal_minutes": "30",
                "email_notifications": "on",
                "public_leaderboard": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "ru")
        self.user.refresh_from_db(using="auth")
        self.assertEqual(self.user.language, "ru")
        page = self.client.get(reverse("dashboard:settings") + "?tab=preferences")
        html = unescape(page.content.decode())
        self.assertIn('<option value="ru" selected', html)
        self.assertIn("Русский", html)
        self.assertIn('dir="ltr"', html)
