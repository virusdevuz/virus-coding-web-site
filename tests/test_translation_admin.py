from __future__ import annotations

from django.test import Client
from django.urls import reverse

from apps.courses.models import CourseTranslation
from apps.lessons.models import LessonTranslation
from apps.translations.models import TranslationEntry
from apps.translations.services import localize_course, localize_lesson

from .base import DualDBTestCase, make_course, make_lesson, make_user


class TranslationAdminTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.admin = make_user(role="administrator")
        self.client.force_login(self.admin)
        self.course = make_course(title="Asl kurs nomi")
        self.lesson = make_lesson(self.course, title="Asl dars nomi")
        self.module = self.lesson.module

    def test_translation_pages_render_for_administrator(self):
        response = self.client.get(reverse("control_panel:translation_courses"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.course.title)

        response = self.client.get(
            reverse("control_panel:translation_editor", args=[self.course.pk]) + "?lang=en"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "course_title")
        self.assertContains(response, f"lesson_{self.lesson.pk}_title")
        self.assertContains(response, f"module_{self.module.pk}_title")

    def test_saves_course_lesson_and_nested_translations(self):
        url = reverse("control_panel:translation_editor", args=[self.course.pk]) + "?lang=en"
        response = self.client.post(
            url,
            {
                "language": "en",
                "course_title": "Translated course",
                "course_subtitle": "Translated subtitle",
                "course_description": "Translated description",
                f"module_{self.module.pk}_title": "Translated module",
                f"module_{self.module.pk}_description": "Translated module description",
                f"lesson_{self.lesson.pk}_title": "Translated lesson",
                f"lesson_{self.lesson.pk}_summary": "Translated summary",
                f"lesson_{self.lesson.pk}_content": "Translated content",
                f"lesson_{self.lesson.pk}_objectives_0": "Translated objective",
                f"lesson_{self.lesson.pk}_key_points_0": "Translated key point",
                f"lesson_{self.lesson.pk}_common_mistakes_0": "Translated mistake",
            },
        )
        self.assertEqual(response.status_code, 302)

        self.assertEqual(localize_course(self.course, "en").title, "Translated course")
        self.assertEqual(localize_lesson(self.lesson, "en").title, "Translated lesson")
        self.assertTrue(
            CourseTranslation.objects.filter(course=self.course, language_code="en").exists()
        )
        self.assertTrue(
            LessonTranslation.objects.filter(lesson=self.lesson, language_code="en").exists()
        )
        self.assertEqual(
            TranslationEntry.objects.filter(
                language__code="en",
                namespace="courses.module",
                key=f"{self.module.pk}.title",
            ).values_list("value", flat=True).first(),
            "Translated module",
        )

    def test_student_cannot_open_translation_editor(self):
        student = make_user(role="student")
        client = Client()
        client.force_login(student)
        response = client.get(
            reverse("control_panel:translation_editor", args=[self.course.pk]) + "?lang=en"
        )
        self.assertEqual(response.status_code, 403)
