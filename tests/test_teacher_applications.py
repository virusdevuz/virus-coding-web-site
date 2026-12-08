from __future__ import annotations

import io
import tempfile
from datetime import timedelta
from pathlib import Path

from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.models import TeacherApplication
from apps.notifications.models import Notification

from .base import DualDBTestCase, make_user


def make_passport_image(name: str = "passport.png") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (12, 12), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def application_payload(**overrides):
    payload = {
        "first_name": "Ali",
        "last_name": "Valiyev",
        "birth_date": "2000-05-17",
        "subject": "backend",
        "subject_other": "",
        "experience_years": "3",
        "qualification": "Python, Django, SQL va 4 yillik o‘qitish tajribasi.",
        "motivation": "Yosh avlodga dasturlashni o‘rgatishni va amaliy loyihalar bilan ishlashni xohlayman.",
        "passport_front": make_passport_image("front.png"),
        "passport_back": make_passport_image("back.png"),
    }
    payload.update(overrides)
    return payload


class TeacherApplicationTests(DualDBTestCase):
    def _submit(self, user, **overrides):
        self.client.force_login(user)
        return self.client.post(
            reverse("accounts:teacher_apply"), application_payload(**overrides)
        )

    def test_application_requires_login_and_pending_blocks_duplicate(self):
        response = self.client.get(reverse("accounts:teacher_apply"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

        user = make_user(username="future_teacher")
        self.client.force_login(user)
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'href="/teacher/apply/"')

        response = self.client.post(reverse("accounts:teacher_apply"), application_payload())
        self.assertEqual(response.status_code, 302)
        application = TeacherApplication.objects.get(user=user)
        self.assertEqual(application.status, TeacherApplication.Status.PENDING)
        self.assertEqual(application.first_name, "Ali")
        self.assertEqual(application.last_name, "Valiyev")
        self.assertEqual(application.subject, TeacherApplication.Subject.BACKEND)
        self.assertTrue(application.passport_front.name)
        self.assertTrue(application.passport_back.name)

        response = self.client.get(reverse("accounts:teacher_apply"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Anketangiz qabul qilindi")
        self.assertContains(response, "Javob kelguncha yangi anketa yuborib bo‘lmaydi")

        profile_response = self.client.get(
            reverse("dashboard:profile", args=[user.username])
        )
        self.assertContains(profile_response, "Ustoz bo‘lish anketasi")
        self.assertContains(profile_response, "Ko‘rib chiqilmoqda")

        other = make_user(username="profile_other")
        self.client.force_login(other)
        other_profile = self.client.get(
            reverse("dashboard:profile", args=[user.username])
        )
        self.assertNotContains(other_profile, "Ustoz bo‘lish anketasi")
        self.assertNotContains(other_profile, "Pasport old tomoni")

        self.client.force_login(user)
        response = self._submit(user)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TeacherApplication.objects.filter(user=user).count(), 1)

    def test_student_cannot_open_teacher_candidates_page(self):
        user = make_user(username="curious_student")
        self.client.force_login(user)
        response = self.client.get(reverse("control_panel:teacher_applications"))
        self.assertEqual(response.status_code, 403)

    def test_admin_accept_grants_teacher_role_and_notifies_user(self):
        user = make_user(username="teacher_candidate")
        self._submit(user)
        application = TeacherApplication.objects.get(user=user)

        admin = make_user(username="teacher_admin", role="administrator")
        self.client.force_login(admin)
        response = self.client.get(reverse("control_panel:teacher_applications"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ali Valiyev")
        self.assertContains(response, "Qabul qilish")

        response = self.client.post(
            reverse("control_panel:accept_teacher_application", args=[application.pk])
        )
        self.assertEqual(response.status_code, 302)
        application.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(application.status, TeacherApplication.Status.ACCEPTED)
        self.assertIsNotNone(application.reviewed_at)
        self.assertEqual(user.role, user.Role.TEACHER)
        self.assertTrue(
            Notification.objects.filter(
                recipient_uuid=user.uuid, title__icontains="tasdiqlandi"
            ).exists()
        )
        self.client.force_login(user)
        home = self.client.get(reverse("core:home"))
        self.assertNotContains(home, 'href="/teacher/apply/"')
        self.assertContains(home, reverse("teacher:dashboard"))

    def test_reject_requires_reason_and_allows_reapply(self):
        user = make_user(username="rejected_candidate")
        self._submit(user)
        application = TeacherApplication.objects.get(user=user)
        admin = make_user(username="review_admin", role="administrator")
        self.client.force_login(admin)
        url = reverse("control_panel:reject_teacher_application", args=[application.pk])

        response = self.client.post(url, {"reason": ""})
        self.assertEqual(response.status_code, 302)
        application.refresh_from_db()
        self.assertEqual(application.status, TeacherApplication.Status.PENDING)

        response = self.client.post(url, {"reason": "Tajriba yetarli emas."})
        self.assertEqual(response.status_code, 302)
        application.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(application.status, TeacherApplication.Status.REJECTED)
        self.assertEqual(application.rejection_reason, "Tajriba yetarli emas.")
        self.assertEqual(user.role, user.Role.STUDENT)
        self.assertTrue(
            Notification.objects.filter(
                recipient_uuid=user.uuid, title__icontains="rad etildi"
            ).exists()
        )

        response = self._submit(user, motivation="Endi tajribamni oshirdim va qayta topshiraman.")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TeacherApplication.objects.filter(user=user).count(), 2)
        self.assertEqual(
            TeacherApplication.objects.filter(
                user=user, status=TeacherApplication.Status.PENDING
            ).count(),
            1,
        )

    def test_passport_documents_are_private_to_owner_and_admins(self):
        user = make_user(username="document_owner")
        self._submit(user)
        application = TeacherApplication.objects.get(user=user)
        front_url = reverse(
            "accounts:teacher_application_document",
            args=[application.pk, "front"],
        )

        response = self.client.get(front_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")

        other = make_user(username="document_other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(front_url).status_code, 403)

        admin = make_user(username="document_admin", role="administrator")
        self.client.force_login(admin)
        self.assertEqual(self.client.get(front_url).status_code, 200)

        self.client.logout()
        response = self.client.get(front_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_three_month_purge_removes_application_and_files(self):
        user = make_user(username="expiring_candidate")
        with tempfile.TemporaryDirectory() as temp_dir, override_settings(
            PRIVATE_MEDIA_ROOT=Path(temp_dir)
        ):
            self._submit(user)
            application = TeacherApplication.objects.get(user=user)
            storage = application.passport_front.storage
            front_name = application.passport_front.name
            back_name = application.passport_back.name
            self.assertTrue(storage.exists(front_name))
            self.assertTrue(storage.exists(back_name))

            TeacherApplication.objects.filter(pk=application.pk).update(
                created_at=timezone.now() - timedelta(days=91)
            )
            call_command("purge_teacher_applications", verbosity=0)
            self.assertFalse(
                TeacherApplication.objects.filter(pk=application.pk).exists()
            )
            self.assertFalse(storage.exists(front_name))
            self.assertFalse(storage.exists(back_name))
