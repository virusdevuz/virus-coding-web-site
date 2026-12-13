from __future__ import annotations

import json
import uuid
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.analytics.models import AnalyticsEvent
from apps.chat.models import ChatRoom, Message
from apps.chat.services import send_message
from apps.classrooms.models import (
    Assignment,
    AssignmentSubmission,
    AssignmentTemplate,
    Attendance,
    ClassGroup,
    ClassMembership,
)
from apps.coding.models import CodingTask
from apps.core.models import Report
from apps.core.reports import SITE_REPORT_UUID, ReportError, create_report
from apps.notifications.models import Notification
from apps.quizzes.models import Answer, Question, Quiz, ReviewItem
from apps.quizzes.services import schedule_review_items

from .base import DualDBTestCase, make_course, make_lesson, make_user


class SearchImprovementTests(DualDBTestCase):
    def test_search_includes_quizzes_coding_and_chat_for_signed_in_users(self):
        user = make_user(username="search_user")
        course = make_course()
        lesson = make_lesson(course)
        Quiz.objects.create(lesson=lesson, title="Searchable quiz")
        task = CodingTask.objects.create(
            lesson=lesson,
            title="Searchable coding task",
            description="Searchable coding description",
            difficulty=CodingTask.Difficulty.EASY,
            language=CodingTask.Language.PYTHON,
        )
        room = ChatRoom.objects.create(slug="search-room", name="Search room", kind=ChatRoom.Kind.CHANNEL)
        Message.objects.create(
            room=room,
            sender_uuid=user.uuid,
            sender_username=user.username,
            content="Searchable chat message",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("core:search"), {"q": "Searchable"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Searchable quiz")
        self.assertContains(response, "Searchable coding task")
        self.assertContains(response, "Searchable chat message")
        self.assertContains(response, reverse("quizzes:take", args=[course.slug, lesson.slug]))
        self.assertContains(response, reverse("coding:editor", args=[task.pk]))
        self.assertContains(response, reverse("chat:room", args=[room.pk]))

    def test_search_hides_chat_from_guests(self):
        room = ChatRoom.objects.create(slug="guest-hidden", name="Guest hidden", kind=ChatRoom.Kind.CHANNEL)
        Message.objects.create(room=room, sender_username="someone", content="Secret guest search term")
        response = self.client.get(reverse("core:search"), {"q": "Secret guest"})
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Secret guest search term")

    def test_language_query_and_hreflang_alternates(self):
        response = self.client.get("/", {"lang": "en"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'lang="en"')
        self.assertContains(response, 'hreflang="en"')
        self.assertContains(response, 'hreflang="uz"')
        self.assertContains(response, 'hreflang="x-default"')


class PwaAnalyticsTests(DualDBTestCase):
    def test_install_event_endpoint_records_privacy_friendly_event(self):
        response = self.client.post(
            reverse("analytics:pwa_event"),
            data=json.dumps({"event": "installed"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        event = AnalyticsEvent.objects.get(kind=AnalyticsEvent.Kind.PWA_INSTALLED)
        self.assertIsNone(event.user_uuid)
        self.assertNotIn("ip", event.metadata)

    def test_invalid_install_event_is_rejected(self):
        response = self.client.post(
            reverse("analytics:pwa_event"),
            data=json.dumps({"event": "unknown"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)


class ReportImprovementTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.reporter = make_user(username="report_improvement_reporter")
        self.admin = make_user(
            username="report_improvement_admin",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )

    def test_site_report_is_deduplicated_and_admin_can_assign_it(self):
        self.client.force_login(self.reporter)
        first = self.client.post(
            reverse("community:report"),
            {
                "target_type": Report.TargetType.SITE,
                "target_id": str(SITE_REPORT_UUID),
                "reason": Report.Reason.TECHNICAL,
                "details": "Footer link is broken",
            },
        )
        self.assertEqual(first.status_code, 302)
        second = self.client.post(
            reverse("community:report"),
            {
                "target_type": Report.TargetType.SITE,
                "target_id": str(SITE_REPORT_UUID),
                "reason": Report.Reason.TECHNICAL,
                "details": "Footer link is broken again",
            },
        )
        self.assertEqual(second.status_code, 302)
        self.assertEqual(Report.objects.count(), 1)
        report = Report.objects.get()
        self.assertEqual(report.events.count(), 1)

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("control_panel:resolve_report", args=[report.pk]),
            {
                "status": Report.Status.REVIEWED,
                "note": "Checking deployment",
                "assignee": self.admin.username,
            },
        )
        self.assertEqual(response.status_code, 302)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.REVIEWED)
        self.assertEqual(report.assigned_to_username, self.admin.username)
        self.assertGreaterEqual(report.events.count(), 2)

    def test_service_rejects_duplicate_reports(self):
        target = uuid.uuid4()
        create_report(
            reporter=self.reporter,
            target_type=Report.TargetType.LESSON,
            target_uuid=target,
            reason=Report.Reason.ERROR,
        )
        with self.assertRaises(ReportError):
            create_report(
                reporter=self.reporter,
                target_type=Report.TargetType.LESSON,
                target_uuid=target,
                reason=Report.Reason.ERROR,
            )

    def test_assigned_moderator_receives_notification(self):
        other_admin = make_user(
            username="report_assignee",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )
        report = create_report(
            reporter=self.reporter,
            target_type=Report.TargetType.SITE,
            target_uuid=uuid.uuid4(),
            reason=Report.Reason.TECHNICAL,
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("control_panel:resolve_report", args=[report.pk]),
            {
                "status": Report.Status.REVIEWED,
                "note": "Please investigate",
                "assignee": other_admin.username,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Notification.objects.filter(
                recipient_uuid=other_admin.uuid,
                title__icontains="report",
            ).exists()
        )


class TeacherGradebookTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.teacher = make_user(username="gradebook_teacher", role="teacher")
        self.student = make_user(username="gradebook_student")
        self.class_group = ClassGroup.objects.create(
            teacher_uuid=self.teacher.uuid,
            teacher_username=self.teacher.username,
            name="Gradebook class",
            invite_code="GRADEBOOK1",
        )
        ClassMembership.objects.create(
            class_group=self.class_group,
            student_uuid=self.student.uuid,
            student_username=self.student.username,
        )
        self.assignment = Assignment.objects.create(
            class_group=self.class_group,
            teacher_uuid=self.teacher.uuid,
            title="Gradebook assignment",
            kind=Assignment.Kind.CUSTOM,
        )
        self.submission = AssignmentSubmission.objects.create(
            assignment=self.assignment,
            student_uuid=self.student.uuid,
            student_username=self.student.username,
            answer_text="Answer",
        )

    def test_gradebook_bulk_grade_attendance_and_templates(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("classrooms:teacher_gradebook", args=[self.class_group.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.student.username)

        response = self.client.post(
            reverse("classrooms:teacher_bulk_grade", args=[self.class_group.pk]),
            {f"score_{self.submission.pk}": "88", f"comment_{self.submission.pk}": "Good"},
        )
        self.assertEqual(response.status_code, 302)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.score, 88)
        self.assertEqual(self.submission.status, AssignmentSubmission.Status.GRADED)

        response = self.client.post(
            reverse("classrooms:teacher_attendance", args=[self.class_group.pk]),
            {"date": timezone.localdate().isoformat(), f"status_{self.student.uuid}": Attendance.Status.LATE},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Attendance.objects.filter(
                class_group=self.class_group,
                student_uuid=self.student.uuid,
                status=Attendance.Status.LATE,
            ).exists()
        )

        response = self.client.post(
            reverse("classrooms:teacher_templates"),
            {"title": "Reusable template", "instructions": "Do this", "kind": Assignment.Kind.CUSTOM, "max_score": 50},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AssignmentTemplate.objects.filter(
                teacher_uuid=self.teacher.uuid,
                title="Reusable template",
            ).exists()
        )


class ReviewQueueTests(DualDBTestCase):
    def test_wrong_quiz_answer_creates_due_review_and_can_be_answered(self):
        user = make_user(username="review_student")
        course = make_course()
        lesson = make_lesson(course)
        quiz = Quiz.objects.create(lesson=lesson, title="Review quiz")
        question = Question.objects.create(quiz=quiz, text="Review question?", explanation="Because", order=1)
        correct = Answer.objects.create(question=question, text="Correct", is_correct=True, order=1)
        Answer.objects.create(question=question, text="Wrong", is_correct=False, order=2)
        schedule_review_items(user.uuid, [{"question": question, "is_correct": False}])
        ReviewItem.objects.filter(user_uuid=user.uuid, question=question).update(due_at=timezone.now())
        self.assertTrue(ReviewItem.objects.filter(user_uuid=user.uuid, question=question).exists())

        self.client.force_login(user)
        response = self.client.get(reverse("quizzes:review"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Review question?")
        response = self.client.post(
            reverse("quizzes:review"),
            {"item_id": ReviewItem.objects.get(user_uuid=user.uuid).pk, "answer_id": correct.pk},
        )
        self.assertEqual(response.status_code, 302)
        item = ReviewItem.objects.get(user_uuid=user.uuid)
        self.assertGreater(item.interval_days, 1)
        self.assertGreater(item.due_at, timezone.now())


class ChatMentionTests(DualDBTestCase):
    def test_mention_creates_notification_and_payload_flag(self):
        sender = make_user(username="mention_sender")
        target = make_user(username="mention_target")
        room = ChatRoom.objects.create(slug="mention-room", name="Mention room", kind=ChatRoom.Kind.CHANNEL)
        message = send_message(sender, room, "Salom @mention_target, ko‘rdingizmi?")
        self.assertIn("mention_target", message.mentions)
        self.assertTrue(
            Notification.objects.filter(
                recipient_uuid=target.uuid,
                title__icontains="eslatdi",
            ).exists()
        )

    def test_secure_attachment_upload_and_download(self):
        from apps.chat.models import MessageAttachment

        sender = make_user(username="attachment_sender")
        member = make_user(username="attachment_member")
        room = ChatRoom.objects.create(slug="attachment-room", name="Attachment room", kind=ChatRoom.Kind.CHANNEL)
        self.client.force_login(sender)
        upload = SimpleUploadedFile("note.txt", b"hello attachment", content_type="text/plain")
        response = self.client.post(
            reverse("chat:send_attachment", args=[room.pk]),
            {"content": "Fayl bilan", "attachment": upload},
        )
        self.assertEqual(response.status_code, 302)
        attachment = MessageAttachment.objects.get()
        self.addCleanup(lambda: attachment.file.storage.delete(attachment.file.name))
        self.assertEqual(attachment.original_name, "note.txt")
        self.client.force_login(member)
        download = self.client.get(reverse("chat:attachment_download", args=[attachment.pk]))
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), b"hello attachment")



class AdminBulkActionTests(DualDBTestCase):
    def test_bulk_block_users_and_audit_filter(self):
        admin = make_user(
            username="bulk_admin",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )
        first = make_user(username="bulk_first")
        second = make_user(username="bulk_second")
        self.client.force_login(admin)
        response = self.client.post(
            reverse("control_panel:bulk_user_action"),
            {"action": "deactivate", "selected": [str(first.pk), str(second.pk)]},
        )
        self.assertEqual(response.status_code, 302)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertFalse(first.is_active)
        self.assertFalse(second.is_active)
        response = self.client.get(reverse("control_panel:security"), {"action": "update"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Rol ruxsat matritsasi")


class AnalyticsDashboardTests(DualDBTestCase):
    def test_admin_analytics_page_renders_funnel_and_pwa_metrics(self):
        admin = make_user(
            username="analytics_admin",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(admin)
        response = self.client.get(reverse("control_panel:analytics"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Learning funnel")
        self.assertContains(response, "PWA install")
        self.assertContains(response, reverse("control_panel:analytics"))


class AnalyticsRetentionTests(DualDBTestCase):
    def test_purge_command_removes_only_old_events(self):
        old = AnalyticsEvent.objects.create(kind=AnalyticsEvent.Kind.PWA_PROMPT)
        new = AnalyticsEvent.objects.create(kind=AnalyticsEvent.Kind.PWA_INSTALLED)
        AnalyticsEvent.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=200)
        )
        call_command("purge_analytics", "--days=180", verbosity=0)
        self.assertFalse(AnalyticsEvent.objects.filter(pk=old.pk).exists())
        self.assertTrue(AnalyticsEvent.objects.filter(pk=new.pk).exists())


class BackupScheduleTests(DualDBTestCase):
    def test_automatic_backup_is_disabled_until_explicitly_enabled(self):
        from django.conf import settings

        self.assertFalse(settings.BACKUP_SCHEDULE_ENABLED)
        self.assertNotIn("daily-platform-backup", settings.CELERY_BEAT_SCHEDULE)
