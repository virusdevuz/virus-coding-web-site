from __future__ import annotations

import json
from urllib.parse import quote

from django.conf import settings
from django.http import HttpResponse
from django.templatetags.static import static
from django.utils import translation

PRIVATE_PATH_PREFIXES = (
    "/control-panel/",
    "/django-admin/",
    "/accounts/",
    "/auth/",
    "/dashboard/",
    "/settings/",
    "/profile/",
    "/chat/",
    "/api/",
    "/notifications/",
    "/teacher/",
    "/certificates/",
    "/editor/",
    "/search/",
    "/review/",
    "/health/",
    "/database-maintenance/",
    "/community/ask/",
    "/runner-test/",
)

SITEMAP_STATIC_PAGES = (
    ("/", "daily", "1.0"),
    ("/courses/", "weekly", "0.9"),
    ("/roadmaps/frontend/", "monthly", "0.8"),
    ("/roadmaps/backend/", "monthly", "0.8"),
    ("/roadmaps/fullstack/", "monthly", "0.8"),
    ("/challenges/", "weekly", "0.7"),
    ("/games/", "weekly", "0.6"),
    ("/community/", "daily", "0.6"),
    ("/leaderboard/", "daily", "0.5"),
    ("/about/", "monthly", "0.5"),
    ("/help/", "monthly", "0.5"),
    ("/privacy/", "yearly", "0.3"),
    ("/terms/", "yearly", "0.3"),
)


def base_url() -> str:
    return (getattr(settings, "SEO_BASE_URL", "") or getattr(settings, "SITE_URL", "")).rstrip("/")


def absolute_url(path: str) -> str:
    if not path.startswith("/"):
        path = "/" + path
    return f"{base_url()}{path}"


def canonical_from_request(request) -> str:
    return absolute_url(request.path)


def is_noindex_path(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in PRIVATE_PATH_PREFIXES)


def seo_robots_for_path(path: str) -> str:
    return "noindex, nofollow" if is_noindex_path(path) else "index, follow, max-image-preview:large"


def _json_ld(data) -> str:
    """Serialize JSON-LD and neutralize characters that could close a script tag."""
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def default_json_ld() -> str:
    base = base_url()
    logo = absolute_url(static("images/logo.png"))
    website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "Virus-Coding",
        "url": base,
        "inLanguage": ["uz", "en", "ru"],
        "potentialAction": {
            "@type": "SearchAction",
            "target": f"{base}/search/?q={{search_term_string}}",
            "query-input": "required name=search_term_string",
        },
    }
    organization = {
        "@context": "https://schema.org",
        "@type": "EducationalOrganization",
        "name": "Virus-Coding",
        "url": base,
        "logo": logo,
        "description": (
            "Virus-Coding — O‘zbekistonda Python, JavaScript, SQL va web dasturlashni "
            "amaliy testlar, coding vazifalar va real loyihalar bilan o‘rgatuvchi platforma."
        ),
        "areaServed": {"@type": "Country", "name": "Uzbekistan"},
        "sameAs": ["https://github.com/virusdevuz/virus-coding-web-site"],
    }
    return _json_ld([website, organization])


def course_json_ld(course, description: str, path: str) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "Course",
        "name": course.title,
        "description": description or getattr(course, "subtitle", "") or course.title,
        "url": absolute_url(path),
        "provider": {
            "@type": "EducationalOrganization",
            "name": "Virus-Coding",
            "url": base_url(),
        },
        "inLanguage": (translation.get_language() or "uz")[:2],
        "educationalLevel": course.get_level_display(),
        "about": course.get_category_display(),
        "timeRequired": f"PT{max(1, course.duration_minutes)}M",
        "isAccessibleForFree": True,
    }
    return _json_ld(data)


def lesson_json_ld(lesson, course, description: str, path: str) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "LearningResource",
        "name": lesson.title,
        "description": description or lesson.summary,
        "url": absolute_url(path),
        "learningResourceType": "Lesson",
        "inLanguage": (translation.get_language() or "uz")[:2],
        "isPartOf": {
            "@type": "Course",
            "name": course.title,
            "url": absolute_url(f"/courses/{course.slug}/"),
        },
        "provider": {
            "@type": "EducationalOrganization",
            "name": "Virus-Coding",
            "url": base_url(),
        },
        "timeRequired": f"PT{max(1, lesson.estimated_minutes)}M",
    }
    return _json_ld(data)


def faq_json_ld(faqs) -> str:
    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": faq.question,
                "acceptedAnswer": {"@type": "Answer", "text": faq.answer},
            }
            for faq in faqs
        ],
    }
    return _json_ld(data)


def robots_txt(request) -> HttpResponse:
    base = base_url()
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /control-panel/",
        "Disallow: /django-admin/",
        "Disallow: /accounts/",
        "Disallow: /auth/",
        "Disallow: /dashboard/",
        "Disallow: /settings/",
        "Disallow: /profile/",
        "Disallow: /chat/",
        "Disallow: /api/",
        "Disallow: /notifications/",
        "Disallow: /teacher/",
        "Disallow: /certificates/",
        "Disallow: /editor/",
        "Disallow: /search/",
        "Disallow: /review/",
        "Disallow: /health/",
        "Disallow: /database-maintenance/",
        "Disallow: /community/ask/",
        "Disallow: /media/",
        "Disallow: /runner-test/",
        "",
        f"Sitemap: {base}/sitemap.xml",
        "",
    ]
    response = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=86400"
    return response


def sitemap_xml(request) -> HttpResponse:
    from xml.etree import ElementTree as ET

    from apps.courses.models import Course
    from apps.lessons.models import Lesson

    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    def add(path: str, changefreq: str | None = None, priority: str | None = None, lastmod=None):
        url = ET.SubElement(root, "url")
        ET.SubElement(url, "loc").text = absolute_url(path)
        if lastmod:
            ET.SubElement(url, "lastmod").text = lastmod
        if changefreq:
            ET.SubElement(url, "changefreq").text = changefreq
        if priority:
            ET.SubElement(url, "priority").text = priority

    for path, changefreq, priority in SITEMAP_STATIC_PAGES:
        add(path, changefreq, priority)

    for course in Course.objects.filter(is_published=True).only("slug", "updated_at").order_by("order", "title"):
        add(
            f"/courses/{quote(course.slug)}/",
            "monthly",
            "0.8",
            course.updated_at.date().isoformat() if course.updated_at else None,
        )

    lessons = (
        Lesson.objects.filter(is_published=True, course__is_published=True)
        .select_related("course")
        .only("slug", "course__slug", "updated_at")
        .order_by("course__order", "order")
    )
    for lesson in lessons:
        add(
            f"/lessons/{quote(lesson.course.slug)}/{quote(lesson.slug)}/",
            "monthly",
            "0.7",
            lesson.updated_at.date().isoformat() if lesson.updated_at else None,
        )

    body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    response = HttpResponse(body, content_type="application/xml; charset=utf-8")
    response["Cache-Control"] = "public, max-age=3600"
    return response
