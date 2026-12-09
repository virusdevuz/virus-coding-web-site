from __future__ import annotations

from xml.etree import ElementTree as ET

from django.test import override_settings
from django.urls import reverse

from apps.chat.services import ensure_global_rooms

from .base import DualDBTestCase, make_course, make_lesson, make_user


class SeoTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        self.course = make_course(slug="seo-course", title="SEO Course")
        self.lesson = make_lesson(self.course, slug="seo-lesson", title="SEO Lesson")
        self.unpublished = make_course(slug="seo-hidden", title="Hidden Course")
        self.unpublished.is_published = False
        self.unpublished.save(update_fields=["is_published"])
        self.hidden_lesson = make_lesson(self.unpublished, slug="seo-hidden-lesson")
        self.hidden_lesson.is_published = False
        self.hidden_lesson.save(update_fields=["is_published"])

    def test_dynamic_sitemap_contains_public_education_pages_only(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/xml", response["Content-Type"])
        root = ET.fromstring(response.content)
        locations = {
            element.text
            for element in root.findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
        }
        self.assertIn("https://coding.virusdev.uz/", locations)
        self.assertIn("https://coding.virusdev.uz/courses/seo-course/", locations)
        self.assertIn(
            "https://coding.virusdev.uz/lessons/seo-course/seo-lesson/",
            locations,
        )
        self.assertNotIn("https://coding.virusdev.uz/courses/seo-hidden/", locations)
        self.assertNotIn(
            "https://coding.virusdev.uz/lessons/seo-hidden/seo-hidden-lesson/",
            locations,
        )
        for private in ("/control-panel/", "/dashboard/", "/chat/", "/profile/", "/api/"):
            self.assertFalse(any(private in location for location in locations))

    def test_robots_txt_allows_public_and_blocks_private_areas(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("User-agent: *", content)
        self.assertIn("Allow: /", content)
        self.assertIn("Sitemap: https://coding.virusdev.uz/sitemap.xml", content)
        for private in (
            "/control-panel/",
            "/django-admin/",
            "/auth/",
            "/dashboard/",
            "/chat/",
            "/api/",
            "/profile/",
            "/search/",
            "/editor/",
        ):
            self.assertIn(f"Disallow: {private}", content)
        self.assertNotIn("Disallow: /courses/", content)
        self.assertNotIn("Disallow: /roadmaps/", content)

    def test_home_has_canonical_metadata_open_graph_and_json_ld(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertContains(response, 'rel="canonical" href="https://coding.virusdev.uz/"')
        self.assertContains(response, 'name="robots" content="index, follow')
        self.assertContains(response, 'property="og:image" content="https://coding.virusdev.uz/static/images/logo.png"')
        self.assertContains(response, 'property="og:locale" content="uz_UZ"')
        self.assertContains(response, "application/ld+json")
        self.assertContains(response, "EducationalOrganization")
        self.assertContains(response, "WebSite")
        self.assertContains(response, "O‘zbekistonda Python, JavaScript va SQLni amaliy o‘rganing")
        self.assertContains(response, "Python va backend")
        self.assertContains(response, "JavaScript va frontend")
        self.assertContains(response, "SQL va ma’lumotlar bazasi")

    @override_settings(GOOGLE_SITE_VERIFICATION="test-verification-token")
    def test_google_search_console_verification_meta(self):
        response = self.client.get("/")
        self.assertContains(
            response,
            '<meta name="google-site-verification" content="test-verification-token">',
        )

    def test_course_detail_has_article_metadata_and_course_json_ld(self):
        response = self.client.get(reverse("core:course_detail", args=[self.course.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'rel="canonical" href="https://coding.virusdev.uz/courses/{self.course.slug}/"',
        )
        self.assertContains(response, 'property="og:type" content="article"')
        self.assertContains(response, "SEO Course")
        self.assertContains(response, '"@type": "Course"')
        self.assertContains(response, '"isAccessibleForFree": true')

    def test_json_ld_escapes_script_breakout(self):
        self.course.title = "X </script><script>alert(1)</script>"
        self.course.save(update_fields=["title"])
        response = self.client.get(reverse("core:course_detail", args=[self.course.slug]))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertNotIn("</script><script>alert(1)</script>", html)
        self.assertIn("\\u003c/script\\u003e", html)

    def test_lesson_detail_has_learning_resource_json_ld(self):
        response = self.client.get(
            reverse(
                "lessons:detail",
                args=[self.course.slug, self.lesson.slug],
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'property="og:type" content="article"')
        self.assertContains(response, '"@type": "LearningResource"')
        self.assertContains(response, "SEO Lesson")

    def test_private_pages_have_meta_and_header_noindex(self):
        user = make_user(username="seo_private_user")
        self.client.force_login(user)
        ensure_global_rooms()
        for url in (
            reverse("dashboard:home"),
            reverse("chat:index"),
            reverse("dashboard:profile", args=[user.username]),
        ):
            response = self.client.get(url)
            self.assertIn("noindex, nofollow, noarchive", response["X-Robots-Tag"])
            self.assertContains(response, "noindex, nofollow")
        login = self.client.get(reverse("accounts:login"))
        self.assertIn("noindex, nofollow, noarchive", login["X-Robots-Tag"])
        for url in ("/control-panel/", "/api/notifications/unread/", "/django-admin/"):
            response = self.client.get(url)
            self.assertIn("noindex, nofollow, noarchive", response["X-Robots-Tag"])
        missing = self.client.get("/seo-missing-page/")
        self.assertEqual(missing.status_code, 404)
        self.assertIn("noindex, nofollow, noarchive", missing["X-Robots-Tag"])
