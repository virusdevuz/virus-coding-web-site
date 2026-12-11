from __future__ import annotations

import json
import tempfile
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.backups.models import BackupRun
from apps.backups.services import BackupError, run_backup
from apps.classrooms.models import Assignment, AssignmentSubmission, ClassGroup, ClassMembership
from apps.core.models import Announcement, Report
from apps.monitoring.models import ServerMetric
from apps.monitoring.metrics import collect_server_metrics
from apps.presence.services import reset_presence_state

from .base import DualDBTestCase, make_course, make_lesson, make_user


class BackupServiceTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "backups"
        self.root.mkdir()
        self.media = Path(self.temp.name) / "media"
        self.private = Path(self.temp.name) / "private"
        self.media.mkdir()
        self.private.mkdir()
        (self.media / "avatar.txt").write_text("public", encoding="utf-8")
        (self.private / "passport.txt").write_text("private", encoding="utf-8")
        self.overrides = override_settings(
            BACKUP_ROOT=self.root,
            MEDIA_ROOT=self.media,
            PRIVATE_MEDIA_ROOT=self.private,
            BACKUP_MIN_FREE_BYTES=0,
            BACKUP_ENCRYPTION_KEY="",
        )
        self.overrides.enable()

    def tearDown(self):
        self.overrides.disable()
        self.temp.cleanup()
        super().tearDown()

    def test_dry_run_does_not_create_archive_or_run(self):
        result = run_backup(execute=False, include_databases=False)
        self.assertTrue(result["dry_run"])
        self.assertFalse(BackupRun.objects.exists())
        self.assertEqual(list(self.root.glob("*.zip")), [])

    def test_execute_creates_private_archive_manifest_and_checksum(self):
        result = run_backup(execute=True, include_databases=False)
        run = BackupRun.objects.get(pk=result["run_id"])
        archive = Path(run.archive_path)
        self.assertTrue(archive.exists())
        self.assertTrue(archive.is_relative_to(self.root))
        self.assertEqual(run.status, BackupRun.Status.SUCCESS)
        self.assertEqual(run.checksum, result["checksum"])
        import hashlib

        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), run.checksum)
        with zipfile.ZipFile(archive) as handle:
            self.assertIn("manifest.json", handle.namelist())
            self.assertIn("media/avatar.txt", handle.namelist())
            self.assertIn("private_media/passport.txt", handle.namelist())

    def test_backup_refuses_when_disk_threshold_is_too_high(self):
        with override_settings(BACKUP_MIN_FREE_BYTES=10**18):
            with self.assertRaises(BackupError):
                run_backup(execute=False)

    def test_dry_run_management_command_is_safe(self):
        call_command("run_backup", "--skip-databases", verbosity=0)
        self.assertFalse(BackupRun.objects.exists())


class ClassroomTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.teacher = make_user(username="class_teacher", role="teacher")
        self.other_teacher = make_user(username="class_other_teacher", role="teacher")
        self.student = make_user(username="class_student", role="student")

    def _make_class(self, teacher=None):
        teacher = teacher or self.teacher
        from apps.classrooms.models import generate_invite_code

        return ClassGroup.objects.create(
            teacher_uuid=teacher.uuid,
            teacher_username=teacher.username,
            name="Python sinfi",
            invite_code=generate_invite_code(),
        )

    def test_teacher_creates_class_and_student_joins_by_code(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("classrooms:teacher_class_create"),
            {"name": "Backend 101", "description": "Django", "course": ""},
        )
        self.assertEqual(response.status_code, 302)
        class_group = ClassGroup.objects.get(teacher_uuid=self.teacher.uuid)
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("classrooms:student_join"),
            {"invite_code": class_group.invite_code},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            ClassMembership.objects.filter(
                class_group=class_group, student_uuid=self.student.uuid
            ).exists()
        )

    def test_teacher_cannot_access_another_teachers_class(self):
        class_group = self._make_class()
        self.client.force_login(self.other_teacher)
        response = self.client.get(
            reverse("classrooms:teacher_class_detail", args=[class_group.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_student_cannot_access_class_without_membership(self):
        class_group = self._make_class()
        self.client.force_login(self.student)
        response = self.client.get(
            reverse("classrooms:student_class_detail", args=[class_group.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_assignment_submission_grading_and_csv_export(self):
        class_group = self._make_class()
        membership = ClassMembership.objects.create(
            class_group=class_group,
            student_uuid=self.student.uuid,
            student_username=self.student.username,
        )
        assignment = Assignment.objects.create(
            class_group=class_group,
            teacher_uuid=self.teacher.uuid,
            title="Django view",
            kind=Assignment.Kind.CUSTOM,
            instructions="Write a view",
            due_at=timezone.now() + timedelta(days=1),
            max_score=100,
        )
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("classrooms:student_assignment", args=[assignment.pk]),
            {"answer_text": "class MyView: pass"},
        )
        self.assertEqual(response.status_code, 302)
        submission = AssignmentSubmission.objects.get(
            assignment=assignment, student_uuid=self.student.uuid
        )
        self.assertEqual(submission.status, AssignmentSubmission.Status.SUBMITTED)

        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("classrooms:teacher_grade", args=[submission.pk]),
            {"score": "90", "teacher_comment": "Yaxshi"},
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.score, 90)
        self.assertEqual(submission.status, AssignmentSubmission.Status.GRADED)

        csv_response = self.client.get(
            reverse("classrooms:teacher_export", args=[class_group.pk])
        )
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("text/csv", csv_response["Content-Type"])
        self.assertIn(self.student.username.encode(), csv_response.content)

    def test_account_delete_cleans_class_membership_and_results(self):
        class_group = self._make_class()
        ClassMembership.objects.create(
            class_group=class_group,
            student_uuid=self.student.uuid,
            student_username=self.student.username,
        )
        AssignmentSubmission.objects.create(
            assignment=Assignment.objects.create(
                class_group=class_group,
                teacher_uuid=self.teacher.uuid,
                title="Delete test",
                kind=Assignment.Kind.CUSTOM,
            ),
            student_uuid=self.student.uuid,
            student_username=self.student.username,
        )
        from apps.core.services import anonymize_deleted_user

        anonymize_deleted_user(self.student.uuid)
        self.student.delete(using="auth")
        self.assertFalse(ClassMembership.objects.filter(student_uuid=self.student.uuid).exists())
        self.assertFalse(AssignmentSubmission.objects.filter(student_uuid=self.student.uuid).exists())


class MonitoringTests(DualDBTestCase):
    def test_metrics_collection_and_persistence(self):
        with patch("apps.monitoring.metrics.fresh_snapshot", return_value={"required_ok": True}), \
             patch("apps.monitoring.metrics.check_redis", return_value="up"), \
             patch("apps.monitoring.metrics._celery_worker_status", return_value="up"), \
             patch("apps.monitoring.metrics._celery_beat_status", return_value="up"):
            data = collect_server_metrics(force=True)
        self.assertIn("cpu", data)
        self.assertIn("memory", data)
        self.assertIn("disk", data)
        self.assertIn("history", data)
        self.assertTrue(ServerMetric.objects.exists())


class PwaTests(DualDBTestCase):
    def test_pyodide_asset_has_no_dangling_source_map(self):
        source = Path("static/runner/vendor/pyodide/pyodide.js").read_text(encoding="utf-8")
        self.assertNotIn("sourceMappingURL=pyodide.js.map", source)
        self.assertTrue(Path("static/images/logo.png").exists())
        self.assertTrue(Path("static/images/favicon.png").exists())

    def test_manifest_icons_and_service_worker_are_public(self):
        response = self.client.get("/service-worker.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response["Content-Type"])
        body = response.content.decode()
        self.assertIn("PRIVATE_PREFIXES", body)
        self.assertIn("/control-panel/", body)
        self.assertIn("/auth/", body)
        self.assertIn("CLEAR_PRIVATE_CACHES", body)
        offline = self.client.get("/offline/")
        self.assertEqual(offline.status_code, 200)
        self.assertContains(offline, "noindex")
        for name in ("static/manifest.webmanifest", "static/icons/icon-192.png", "static/icons/icon-512.png"):
            self.assertTrue(Path(name).exists(), name)


class AnnouncementTests(DualDBTestCase):
    def test_public_announcement_renders_and_can_be_dismissed(self):
        announcement = Announcement.objects.create(
            title="Yangi kurs",
            body="Yangi kurs qo‘shildi.",
            kind=Announcement.Kind.NEW_COURSE,
            audience=Announcement.Audience.ALL,
            is_published=True,
        )
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "Yangi kurs")
        dismiss = self.client.post(
            reverse("core:announcement_dismiss", args=[announcement.pk]),
            {"next": "/"},
        )
        self.assertEqual(dismiss.status_code, 302)
        response = self.client.get(reverse("core:home"))
        self.assertNotContains(response, "Yangi kurs")

    def test_teacher_announcement_is_hidden_from_guest(self):
        Announcement.objects.create(
            title="Faqat o‘qituvchilar",
            body="Teacher only",
            audience=Announcement.Audience.TEACHERS,
            is_published=True,
        )
        response = self.client.get(reverse("core:home"))
        self.assertNotContains(response, "Faqat o‘qituvchilar")

class ReportIntegrationTests(DualDBTestCase):
    def test_lesson_error_report_severity_filter_and_reporter_notification(self):
        from apps.notifications.models import Notification

        reporter = make_user(username="report_reporter")
        admin = make_user(
            username="report_admin",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )
        target_uuid = uuid.uuid4()
        self.client.force_login(reporter)
        course = make_course()
        lesson = make_lesson(course)
        page = self.client.get(
            reverse("lessons:detail", args=[course.slug, lesson.slug])
        )
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'name="target_type" value="lesson"')
        self.assertContains(page, f'name="target_id" value="{lesson.pk}"')
        response = self.client.post(
            reverse("community:report"),
            {
                "target_type": Report.TargetType.LESSON,
                "target_id": str(target_uuid),
                "reason": Report.Reason.ERROR,
                "details": "Darsda imlo xatosi bor",
                "next": "https://evil.example/phish",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("community:list"))
        report = Report.objects.get(target_uuid=target_uuid)
        self.assertEqual(report.severity, "low")
        self.assertEqual(report.status, Report.Status.PENDING)

        self.client.force_login(admin)
        response = self.client.get(
            reverse("control_panel:reports"),
            {"severity": "low", "q": "imlo xatosi"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Darsda imlo xatosi bor")
        response = self.client.post(
            reverse("control_panel:resolve_report", args=[report.pk]),
            {"status": Report.Status.RESOLVED, "note": "Tuzatildi"},
        )
        self.assertEqual(response.status_code, 302)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.RESOLVED)
        self.assertEqual(report.resolution_note, "Tuzatildi")
        self.assertTrue(
            Notification.objects.filter(
                recipient_uuid=reporter.uuid,
                title__icontains="Shikoyat",
            ).exists()
        )


class AccountDeletionChatTests(DualDBTestCase):
    def test_warning_mentions_chat_and_messages_are_deleted(self):
        from apps.chat.models import ChatRoom, Message, MessageRequest
        from apps.core.models import Announcement, AuditLog, Report
        from apps.core.services import DELETED_USER_UUID

        user = make_user(username="delete_chat_user")
        room = ChatRoom.objects.create(slug="delete-chat-room", name="Delete room", kind=ChatRoom.Kind.CHANNEL)
        Message.objects.create(room=room, sender_uuid=user.uuid, sender_username=user.username, content="private chat text")
        MessageRequest.objects.create(
            from_user_uuid=user.uuid,
            to_user_uuid=uuid.uuid4(),
            message="private request text",
        )
        AuditLog.objects.create(
            actor_uuid=user.uuid,
            actor_username=user.username,
            action=AuditLog.Action.LOGIN,
            ip_address="127.0.0.1",
        )
        announcement = Announcement.objects.create(
            title="Deleted author announcement",
            body="Body",
            created_by_uuid=user.uuid,
            created_by_username=user.username,
        )
        report = Report.objects.create(
            reporter_uuid=user.uuid,
            reporter_username=user.username,
            target_type=Report.TargetType.SITE,
            target_uuid=uuid.uuid4(),
            reason=Report.Reason.TECHNICAL,
        )
        self.client.force_login(user)
        page = self.client.get(reverse("accounts:delete"))
        self.assertContains(page, "ortga qaytarish mumkin emas")
        self.assertContains(page, "chat xabarlari")
        from apps.core.services import anonymize_deleted_user

        anonymize_deleted_user(user.uuid)
        user.delete(using="auth")
        self.assertFalse(Message.objects.filter(sender_uuid=user.uuid).exists())
        self.assertFalse(MessageRequest.objects.filter(from_user_uuid=user.uuid).exists())
        audit_log = AuditLog.objects.get(action=AuditLog.Action.LOGIN)
        self.assertEqual(audit_log.actor_uuid, DELETED_USER_UUID)
        self.assertEqual(audit_log.actor_username, "O‘chirilgan foydalanuvchi")
        self.assertIsNone(audit_log.ip_address)
        announcement.refresh_from_db()
        self.assertIsNone(announcement.created_by_uuid)
        self.assertEqual(announcement.created_by_username, "O‘chirilgan foydalanuvchi")
        report.refresh_from_db()
        self.assertEqual(report.reporter_uuid, DELETED_USER_UUID)
        self.assertEqual(report.reporter_username, "O‘chirilgan foydalanuvchi")


class ChatMuteTests(DualDBTestCase):
    def test_admin_mute_stores_reason_and_student_sees_countdown(self):
        from apps.chat.models import ChatMembership, ChatRoom

        admin = make_user(username="mute_admin", role="administrator", is_staff=True)
        student = make_user(username="mute_student")
        room = ChatRoom.objects.create(slug="mute-room", name="Mute room", kind=ChatRoom.Kind.CHANNEL)
        self.client.force_login(admin)
        response = self.client.post(
            reverse("control_panel:mute_user"),
            {"room": str(room.pk), "username": student.username, "minutes": "5", "reason": "Spam"},
        )
        self.assertEqual(response.status_code, 302)
        membership = ChatMembership.objects.get(room=room, user_uuid=student.uuid)
        self.assertEqual(membership.mute_reason, "Spam")
        self.assertIsNotNone(membership.muted_until)
        self.client.force_login(student)
        response = self.client.get(reverse("chat:room", args=[room.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-mute-countdown")
        self.assertContains(response, "Spam")
        membership.muted_until = timezone.now() - timedelta(seconds=1)
        membership.save(update_fields=["muted_until"])
        response = self.client.get(reverse("chat:room", args=[room.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "data-mute-countdown")
        self.assertContains(response, "message-form")
