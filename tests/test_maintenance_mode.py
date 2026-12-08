from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.core.models import SiteSettings

from .base import DualDBTestCase, make_user


class ManualMaintenanceModeTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.admin = make_user(role="administrator")
        self.student = make_user(role="student")
        self.site = SiteSettings.load()
        self._reset()

    def tearDown(self):
        self._reset()
        super().tearDown()

    def _reset(self):
        site = SiteSettings.load()
        site.maintenance_enabled = False
        site.maintenance_starts_at = None
        site.maintenance_ends_at = None
        site.save()
        cache.delete("site-settings")

    def _enable(self, start_delta=timedelta(seconds=-30), end_delta=timedelta(hours=1)):
        now = timezone.now()
        site = SiteSettings.load()
        site.maintenance_enabled = True
        site.maintenance_starts_at = now + start_delta
        site.maintenance_ends_at = now + end_delta
        site.save()
        cache.delete("site-settings")

    def test_active_maintenance_blocks_visitors_but_not_admin(self):
        self._enable()
        visitor = Client()
        response = visitor.get(reverse("core:home"))
        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "Virus-Coding tanaffusda", status_code=503)

        admin_client = Client()
        admin_client.force_login(self.admin)
        self.assertEqual(admin_client.get(reverse("core:home")).status_code, 200)

    def test_future_and_expired_maintenance_do_not_close_the_site(self):
        self._enable(start_delta=timedelta(hours=1), end_delta=timedelta(hours=2))
        response = Client().get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)

        now = timezone.now()
        site = SiteSettings.load()
        site.maintenance_enabled = True
        site.maintenance_starts_at = now - timedelta(hours=2)
        site.maintenance_ends_at = now - timedelta(hours=1)
        site.save()
        cache.delete("site-settings")
        self.assertEqual(Client().get(reverse("core:home")).status_code, 200)

    def test_admin_form_enables_and_disables_maintenance(self):
        admin_client = Client()
        admin_client.force_login(self.admin)
        start = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
        response = admin_client.post(
            reverse("control_panel:service_mode"),
            {
                "maintenance_enabled": "on",
                "maintenance_message": "Rejalashtirilgan yangilanish.",
                "maintenance_starts_at": start,
                "maintenance_ends_at": "",
                "duration_minutes": "15",
            },
        )
        self.assertEqual(response.status_code, 302)
        site = SiteSettings.load()
        self.assertTrue(site.maintenance_enabled)
        self.assertIsNotNone(site.maintenance_starts_at)
        self.assertIsNotNone(site.maintenance_ends_at)
        self.assertGreaterEqual(
            site.maintenance_ends_at - site.maintenance_starts_at,
            timedelta(minutes=14),
        )
        self.assertEqual(Client().get(reverse("core:home")).status_code, 503)

        response = admin_client.post(
            reverse("control_panel:service_mode"),
            {
                "maintenance_enabled": "",
                "maintenance_message": "Rejalashtirilgan yangilanish.",
                "maintenance_starts_at": start,
                "maintenance_ends_at": "",
                "duration_minutes": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        site = SiteSettings.load()
        self.assertFalse(site.maintenance_enabled)
        self.assertIsNone(site.maintenance_starts_at)
        self.assertIsNone(site.maintenance_ends_at)
