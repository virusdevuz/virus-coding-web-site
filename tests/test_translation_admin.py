from __future__ import annotations

import json

from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from apps.courses.models import CourseSubmission, CourseTranslation
from apps.courses.teacher_services import create_submission
from apps.lessons.models import LessonTranslation
from apps.translations.models import Language, TranslationEntry
from apps.translations.services import localize_course, localize_lesson

from .base import DualDBTestCase, make_course, make_lesson, make_user


def valid_submission_payload() -> str:
    question = {
        "text": "Django loyihasida URL manzillar qayerda yoziladi?",
        "options": ["urls.py", "models.py", "settings.py", "views.py"],
        "correct": 0,
        "explanation": "URL yo‘nalishlari urls.py faylida e’lon qilinadi.",
    }
    return json.dumps(
        {
            "topics": [
                {
                    "title": "Kirish mavzusi",
                    "content": "Bu mavzu matni kamida yigirma belgidan iborat bo‘lishi kerak.",
                    "questions": [question, question, question],
                }
            ]
        },
        ensure_ascii=False,
    )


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

    def test_language_tabs_show_all_courses_with_statuses(self):
        en_course = make_course(title="English authored course", language_code="en")
        ru_course = make_course(title="Russian authored course", language_code="ru")
        all_courses = (self.course, en_course, ru_course)

        for code in ("uz", "ru", "en"):
            with self.subTest(language=code):
                response = self.client.get(
                    reverse("control_panel:translation_courses") + f"?lang={code}"
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["selected_language"], code)
                for label in ("O‘zbekcha", "Русский", "English"):
                    self.assertContains(response, label)
                for course in all_courses:
                    self.assertContains(response, course.title)

                states = {course.pk: course.translation_state for course in response.context["courses"]}
                for course in all_courses:
                    expected = "source" if course.language_code == code else "missing"
                    self.assertEqual(states[course.pk], expected)
                summaries = {item["code"]: item for item in response.context["language_summaries"]}
                self.assertTrue(summaries[code]["selected"])
                self.assertEqual(summaries[code]["source"], 1)
                self.assertEqual(summaries[code]["missing"], 2)
                self.assertEqual(summaries[code]["needs_translation"], 2)
                self.assertContains(response, "Asl nusxa")
                self.assertContains(response, "Tarjima qilinmagan")
                self.assertContains(response, "tarjima kerak")

    def test_translation_list_search_preserves_selected_language(self):
        en_course = make_course(title="English authored course", language_code="en")
        response = self.client.get(
            reverse("control_panel:translation_courses"),
            {"lang": "ru", "q": "English"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_language"], "ru")
        self.assertContains(response, en_course.title)
        self.assertNotContains(response, self.course.title)
        self.assertContains(response, 'name="lang" value="ru"')

    def test_admin_can_translate_english_authored_course_into_uzbek_and_russian(self):
        en_course = make_course(title="English source course", language_code="en")
        lesson = make_lesson(en_course, title="English source lesson")
        module = lesson.module
        editor_base = reverse("control_panel:translation_editor", args=[en_course.pk])

        for code in ("uz", "ru"):
            with self.subTest(language=code):
                response = self.client.get(editor_base + f"?lang={code}")
                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.context["is_source_language"])
                self.assertContains(response, "course_title")
                self.assertContains(response, "English source course")

                response = self.client.post(
                    editor_base + f"?lang={code}",
                    {
                        "language": code,
                        "course_title": f"{code} kurs sarlavhasi",
                        "course_subtitle": f"{code} subtitle",
                        "course_description": f"{code} description",
                        f"module_{module.pk}_title": f"{code} module",
                        f"module_{module.pk}_description": f"{code} module description",
                        f"lesson_{lesson.pk}_title": f"{code} lesson",
                        f"lesson_{lesson.pk}_summary": f"{code} summary",
                        f"lesson_{lesson.pk}_content": f"{code} content",
                        f"lesson_{lesson.pk}_objectives_0": f"{code} objective",
                        f"lesson_{lesson.pk}_key_points_0": f"{code} key point",
                        f"lesson_{lesson.pk}_common_mistakes_0": f"{code} mistake",
                    },
                )
                self.assertEqual(response.status_code, 302)
                localized = localize_course(en_course, code)
                self.assertTrue(localized.is_translated)
                self.assertEqual(localized.title, f"{code} kurs sarlavhasi")
                lesson_localized = localize_lesson(lesson, code)
                self.assertTrue(lesson_localized.is_translated)
                self.assertEqual(lesson_localized.title, f"{code} lesson")
                self.assertTrue(
                    CourseTranslation.objects.filter(course=en_course, language_code=code).exists()
                )
                self.assertTrue(
                    LessonTranslation.objects.filter(lesson=lesson, language_code=code).exists()
                )

                listing = self.client.get(
                    reverse("control_panel:translation_courses") + f"?lang={code}"
                )
                course_row = next(
                    row for row in listing.context["courses"] if row.pk == en_course.pk
                )
                self.assertEqual(course_row.translation_state, "complete")

                public_detail = self.client.get(
                    reverse("core:course_detail", args=[en_course.slug]) + f"?lang={code}"
                )
                self.assertEqual(public_detail.status_code, 200)
                self.assertContains(public_detail, f"{code} kurs sarlavhasi")
                self.assertNotContains(public_detail, "Asl til:")

    def test_site_language_switch_uses_translated_course_names(self):
        course = self.course
        public_client = Client()
        for code in ("uz", "ru", "en"):
            self.assertEqual(
                public_client.get(reverse("core:courses") + f"?lang={code}").status_code, 200
            )
            self.assertEqual(
                public_client.get(reverse("core:home") + f"?lang={code}").status_code, 200
            )

        translations = {"en": "English Course Name", "ru": "Русское название курса"}
        editor_base = reverse("control_panel:translation_editor", args=[course.pk])
        for code, title in translations.items():
            response = self.client.post(
                editor_base + f"?lang={code}",
                {"language": code, "course_title": title},
            )
            self.assertEqual(response.status_code, 302)
            listing = self.client.get(
                reverse("control_panel:translation_courses") + f"?lang={code}"
            )
            row = next(item for item in listing.context["courses"] if item.pk == course.pk)
            self.assertEqual(row.translation_display_title, title)
            self.assertTrue(row.translation_title_translated)
            self.assertContains(listing, title)

        expected = {"uz": "Asl kurs nomi", **translations}
        for code, title in expected.items():
            with self.subTest(language=code):
                listing = public_client.get(reverse("core:courses") + f"?lang={code}")
                self.assertContains(listing, title)
                home = public_client.get(reverse("core:home") + f"?lang={code}")
                self.assertContains(home, title)
                detail = public_client.get(
                    reverse("core:course_detail", args=[course.slug]) + f"?lang={code}"
                )
                self.assertContains(detail, title)

        search = public_client.get(reverse("core:search") + "?q=Asl&lang=en")
        self.assertContains(search, translations["en"])

        switch = public_client.post(
            reverse("core:set_language"),
            {"language": "en", "next": reverse("core:courses")},
        )
        self.assertEqual(switch.status_code, 302)
        switched = public_client.get(reverse("core:courses"))
        self.assertContains(switched, translations["en"])
        self.assertNotContains(switched, "Asl kurs nomi")

    def test_source_language_editor_is_read_only_and_does_not_save(self):
        en_course = make_course(title="English original course", language_code="en")
        editor_url = (
            reverse("control_panel:translation_editor", args=[en_course.pk]) + "?lang=en"
        )

        response = self.client.get(editor_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_source_language"])
        self.assertContains(response, "English original course")
        self.assertNotContains(response, 'name="course_title"')

        response = self.client.post(
            editor_url,
            {"language": "en", "course_title": "Should not be stored"},
        )
        self.assertEqual(response.status_code, 302)
        en_course.refresh_from_db()
        self.assertEqual(en_course.title, "English original course")
        self.assertFalse(
            CourseTranslation.objects.filter(course=en_course, language_code="en").exists()
        )
        self.assertFalse(
            TranslationEntry.objects.filter(
                language__code="en",
                namespace="courses.course",
                key=f"{en_course.pk}.title",
            ).exists()
        )

    def test_translation_audit_command_reports_missing_and_passes_when_complete(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        editor_base = reverse("control_panel:translation_editor", args=[self.course.pk])
        for code in ("en", "ru"):
            response = self.client.post(
                editor_base + f"?lang={code}",
                {
                    "language": code,
                    "course_title": f"{code} course",
                    "course_subtitle": f"{code} subtitle",
                    "course_description": f"{code} description",
                    f"module_{self.module.pk}_title": f"{code} module",
                    f"lesson_{self.lesson.pk}_title": f"{code} lesson",
                    f"lesson_{self.lesson.pk}_summary": f"{code} summary",
                    f"lesson_{self.lesson.pk}_content": f"{code} content",
                    f"lesson_{self.lesson.pk}_objectives_0": f"{code} objective",
                    f"lesson_{self.lesson.pk}_key_points_0": f"{code} key point",
                    f"lesson_{self.lesson.pk}_common_mistakes_0": f"{code} mistake",
                },
            )
            self.assertEqual(response.status_code, 302)

        output = StringIO()
        call_command("audit_translations", stdout=output)
        self.assertIn("missing=0", output.getvalue())
        self.assertIn("fence_mismatches=0", output.getvalue())

        TranslationEntry.objects.filter(
            language__code="en",
            namespace="lessons.lesson",
            key=f"{self.lesson.pk}.title",
        ).delete()
        with self.assertRaises(CommandError):
            call_command("audit_translations", stdout=StringIO())
        output = StringIO()
        call_command("audit_translations", "--allow-missing", stdout=output)
        self.assertIn("missing=1", output.getvalue())

    def test_student_cannot_open_translation_editor(self):
        student = make_user(role="student")
        client = Client()
        client.force_login(student)
        response = client.get(
            reverse("control_panel:translation_editor", args=[self.course.pk]) + "?lang=en"
        )
        self.assertEqual(response.status_code, 403)


class TeacherCourseLanguageTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.teacher = make_user(username="course_lang_teacher", role="teacher")
        self.admin = make_user(username="course_lang_admin", role="administrator")
        self.payload = valid_submission_payload()

    def test_teacher_can_choose_language_when_creating_and_editing_submission(self):
        self.client.force_login(self.teacher)
        create_url = reverse("teacher:course_create")

        form_page = self.client.get(create_url)
        self.assertEqual(form_page.status_code, 200)
        self.assertContains(form_page, 'name="language_code"')
        for code in ("uz", "en", "ru"):
            self.assertContains(form_page, f'value="{code}"')

        invalid = self.client.post(
            create_url,
            {
                "title": "Til tanlanmagan kurs",
                "goal": "Kurs maqsadi yetarlicha uzun matn.",
                "total_hours": "2",
                "category": "frontend",
                "level": "beginner",
                "payload": self.payload,
            },
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertIn("language_code", invalid.context["form"].errors)
        self.assertEqual(CourseSubmission.objects.count(), 0)

        response = self.client.post(
            create_url,
            {
                "title": "English authored teacher course",
                "goal": "Learn frontend fundamentals with practical tasks.",
                "total_hours": "2",
                "language_code": "en",
                "category": "frontend",
                "level": "beginner",
                "payload": self.payload,
            },
        )
        self.assertEqual(response.status_code, 302)
        submission = CourseSubmission.objects.get()
        self.assertEqual(submission.language_code, "en")

        dashboard = self.client.get(reverse("teacher:dashboard"))
        self.assertContains(dashboard, "English authored teacher course")
        self.assertContains(dashboard, "English")

        edit_url = reverse("teacher:course_edit", args=[submission.pk])
        edit_page = self.client.get(edit_url)
        self.assertEqual(edit_page.status_code, 200)
        self.assertContains(edit_page, 'value="en" selected')

        response = self.client.post(
            edit_url,
            {
                "title": "Russian authored teacher course",
                "goal": "Изучать frontend основы на практике.",
                "total_hours": "3",
                "language_code": "ru",
                "category": "frontend",
                "level": "beginner",
                "payload": self.payload,
            },
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.language_code, "ru")
        self.assertEqual(submission.title, "Russian authored teacher course")

    def test_teacher_dashboard_shows_course_analytics(self):
        from django.utils import timezone

        from apps.courses.models import Course
        from apps.lessons.models import Enrollment

        self.client.force_login(self.teacher)
        course = Course.objects.create(
            slug="teacher-analytics-course",
            title="Teacher Analytics Course",
            subtitle="Analytics subtitle",
            description="Analytics description",
            category="frontend",
            level="beginner",
        )
        make_lesson(course, title="Analytics Lesson")
        CourseSubmission.objects.create(
            teacher_uuid=self.teacher.uuid,
            teacher_username=self.teacher.username,
            title=course.title,
            goal="Course goal for analytics.",
            total_hours=2,
            category="frontend",
            level="beginner",
            language_code="uz",
            payload={"topics": []},
            status=CourseSubmission.Status.APPROVED,
            course=course,
        )
        learner_a = make_user(username="analytics_learner_a")
        learner_b = make_user(username="analytics_learner_b")
        Enrollment.objects.create(
            user_uuid=learner_a.uuid,
            course=course,
            is_completed=True,
            completed_at=timezone.now(),
        )
        Enrollment.objects.create(user_uuid=learner_b.uuid, course=course, is_completed=False)

        response = self.client.get(reverse("teacher:dashboard"))
        self.assertEqual(response.status_code, 200)
        submission = response.context["submissions"][0]
        self.assertEqual(submission.course_analytics["learners"], 2)
        self.assertEqual(submission.course_analytics["completed"], 1)
        self.assertEqual(submission.course_analytics["completion"], 50)
        self.assertEqual(submission.course_analytics["lessons"], 1)
        self.assertContains(response, "50%")

    def test_admin_review_and_approval_preserve_selected_language(self):
        submission = create_submission(
            self.teacher,
            title="Teacher English Course",
            goal="Practice Django and build real projects.",
            total_hours=2,
            category="backend",
            level="beginner",
            payload=self.payload,
            language_code="en",
        )
        self.assertEqual(submission.language_code, "en")

        self.client.force_login(self.admin)
        review_url = reverse("control_panel:course_submission_review", args=[submission.pk])
        review_page = self.client.get(review_url)
        self.assertEqual(review_page.status_code, 200)
        self.assertContains(review_page, 'value="en" selected')
        self.assertContains(review_page, "Teacher English Course")

        response = self.client.post(
            review_url,
            {
                "action": "save",
                "title": "Teacher English Course",
                "goal": "Practice Django and build real projects.",
                "total_hours": "3",
                "language_code": "ru",
                "category": "backend",
                "level": "intermediate",
                "payload": self.payload,
                "admin_note": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.language_code, "ru")
        self.assertEqual(submission.level, "intermediate")

        response = self.client.post(review_url, {"action": "approve"})
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, CourseSubmission.Status.APPROVED)
        course = submission.course
        self.assertIsNotNone(course)
        self.assertEqual(course.language_code, "ru")
        self.assertEqual(course.title, "Teacher English Course")
        self.assertTrue(localize_course(course, "ru").is_translated)
        self.assertFalse(localize_course(course, "uz").is_translated)
        self.assertEqual(localize_course(course, "uz").title, "Teacher English Course")


class CourseLanguageVisibilityTests(DualDBTestCase):
    def test_published_course_in_another_language_appears_in_all_site_languages(self):
        course = make_course(title="English Original Course", language_code="en")
        lesson = make_lesson(course, title="English Original Lesson")

        for code in ("uz", "ru", "en"):
            with self.subTest(language=code):
                listing = self.client.get(reverse("core:courses") + f"?lang={code}")
                self.assertEqual(listing.status_code, 200)
                self.assertContains(listing, "English Original Course")
                listed_course = next(
                    row for row in listing.context["courses"] if row.pk == course.pk
                )
                self.assertEqual(listed_course.language_code, "en")
                self.assertEqual(listed_course.translation_missing, code != "en")

                detail = self.client.get(
                    reverse("core:course_detail", args=[course.slug]) + f"?lang={code}"
                )
                self.assertEqual(detail.status_code, 200)
                self.assertContains(detail, "English Original Course")
                self.assertEqual(detail.context["course_localized"].is_translated, code == "en")
                if code == "en":
                    self.assertNotContains(detail, "Asl til:")
                else:
                    self.assertContains(detail, "Asl til:")

                lesson_page = self.client.get(
                    reverse("lessons:detail", args=[course.slug, lesson.slug]) + f"?lang={code}"
                )
                self.assertEqual(lesson_page.status_code, 200)
                self.assertContains(lesson_page, "English Original Lesson")
                self.assertEqual(lesson_page.context["localized"].is_translated, code == "en")
                if code == "en":
                    self.assertNotContains(lesson_page, "Asl til:")
                else:
                    self.assertContains(lesson_page, "Asl til:")

        language, _created = Language.objects.get_or_create(
            code="uz",
            defaults={
                "native_name": "O‘zbekcha",
                "english_name": "Uzbek",
                "is_active": True,
            },
        )
        TranslationEntry.objects.create(
            language=language,
            namespace="courses.course",
            key=f"{course.pk}.title",
            value="O‘zbekcha kurs nomi",
            is_published=True,
        )
        cache.clear()
        translated_listing = self.client.get(reverse("core:courses") + "?lang=uz")
        self.assertEqual(translated_listing.status_code, 200)
        translated_row = next(
            row for row in translated_listing.context["courses"] if row.pk == course.pk
        )
        self.assertEqual(translated_row.title, "O‘zbekcha kurs nomi")
        self.assertFalse(translated_row.translation_missing)

    def test_english_authored_course_is_listed_for_admin_translation_per_language(self):
        admin = make_user(username="visibility_admin", role="administrator")
        course = make_course(title="English Need Translation", language_code="en")
        self.client.force_login(admin)

        for code, expected_state in (("uz", "missing"), ("ru", "missing"), ("en", "source")):
            with self.subTest(language=code):
                response = self.client.get(
                    reverse("control_panel:translation_courses") + f"?lang={code}"
                )
                self.assertEqual(response.status_code, 200)
                row = next(row for row in response.context["courses"] if row.pk == course.pk)
                self.assertEqual(row.translation_state, expected_state)
                self.assertContains(response, course.title)
