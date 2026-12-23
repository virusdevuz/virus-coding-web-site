from __future__ import annotations

import logging
import sys
import traceback

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.html import strip_tags
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext
from django.views.decorators.http import require_GET, require_POST

from apps.courses.models import Course
from apps.games.models import Game
from apps.gamification.models import UserXP
from apps.leaderboard.services import top_learners
from apps.lessons.models import Lesson
from apps.translations.content import apply_many, apply_translations, localize_faqs, localize_game
from apps.translations.services import localize_course, mark_course_translation_status

from .forms import ContactForm
from .models import FAQ, ContactMessage, SiteSettings
from .seo import course_json_ld, faq_json_ld

logger = logging.getLogger("apps.core.views")


def _platform_stats():
    cached = cache.get("home-platform-stats")
    if cached is not None:
        return cached
    from django.db import connections

    stats = {
        "total_users": 0,
        "verified_users": 0,
        "active_learners": 0,
        "total_courses": 0,
        "total_lessons": 0,
        "completed_lessons": 0,
        "quiz_attempts": 0,
        "code_submissions": 0,
        "game_results": 0,
        "certificates": 0,
        "total_xp": 0,
    }
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM courses_course WHERE is_published),
                    (SELECT COUNT(*) FROM lessons_lesson WHERE is_published),
                    (SELECT COUNT(*) FROM lessons_userprogress WHERE completed_at IS NOT NULL),
                    (SELECT COUNT(*) FROM quizzes_quizattempt WHERE completed_at IS NOT NULL),
                    (SELECT COUNT(*) FROM coding_codesubmission),
                    (SELECT COUNT(*) FROM games_gameresult),
                    (SELECT COUNT(*) FROM certificates_certificate WHERE revoked_at IS NULL),
                    (SELECT COUNT(*) FROM gamification_userxp WHERE total_xp > 0),
                    (SELECT COALESCE(SUM(total_xp), 0) FROM gamification_userxp)
                """
            )
            row = cursor.fetchone()
            keys = [
                "total_courses", "total_lessons", "completed_lessons", "quiz_attempts",
                "code_submissions", "game_results", "certificates", "active_learners", "total_xp",
            ]
            for key, value in zip(keys, row):
                stats[key] = int(value or 0)
    except Exception:  # noqa: BLE001
        from apps.core.models import AuditLog

        AuditLog.objects.create(action=AuditLog.Action.SYSTEM, description="Public stats query failed")
    try:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        with connections["auth"].cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE is_active),
                    COUNT(*) FILTER (WHERE is_active AND is_email_verified)
                FROM accounts_user
                """
            )
            active_users, verified_users = cursor.fetchone()
            stats["total_users"] = int(active_users or 0)
            stats["verified_users"] = int(verified_users or 0)
    except Exception:  # noqa: BLE001
        pass
    cache.set("home-platform-stats", stats, 300)
    return stats


def _home_payload(language_code, force=False):
    cache_key = f"home-payload:{language_code}"
    if not force:
        try:
            cached = cache.get(cache_key)
            if cached is not None:
                return cached
        except Exception:  # noqa: BLE001
            pass

    from apps.courses.services import course_queryset_with_counts

    all_courses = list(
        course_queryset_with_counts().filter(is_published=True).order_by("-is_featured", "order")
    )
    paths = []
    for category, title, description, icon, accent in (
        ("frontend", "Frontend", gettext("Interfeys va brauzer texnologiyalari"), "layout", "#22D3EE"),
        ("backend", "Backend", gettext("Server, ma’lumotlar va API arxitekturasi"), "server", "#8B5CF6"),
        ("fullstack", "Full Stack", gettext("Frontend va backendni birlashtirgan mahsulot yo‘li"), "layers", "#2563EB"),
    ):
        if category == "fullstack":
            eligible = [c for c in all_courses if c.category in {"frontend", "backend", "fullstack"}]
            path_courses = (
                [c for c in all_courses if c.category == "fullstack"][:1]
                + [c for c in all_courses if c.category == "frontend"][:1]
                + [c for c in all_courses if c.category == "backend"][:1]
            )
            count = len([c for c in all_courses if c.category in {"frontend", "backend", "fullstack"}])
        else:
            eligible = [c for c in all_courses if c.category == category]
            path_courses = eligible[:3]
            count = len(eligible)
        paths.append(
            {
                "category": category,
                "title": title,
                "description": description,
                "icon": icon,
                "accent": accent,
                "courses": path_courses,
                "count": count,
            }
        )
    stats = _platform_stats()
    learners = top_learners(5)
    games = list(Game.objects.filter(is_published=True).prefetch_related("levels").order_by("order")[:6])
    faqs = list(FAQ.objects.filter(is_published=True)[:8])
    apply_many(all_courses, ["title", "subtitle", "description"], language_code)
    mark_course_translation_status(all_courses, language_code)
    for game in games:
        localize_game(game, language_code)
    localize_faqs(faqs, language_code)
    payload = {
        "featured_courses": all_courses[:6],
        "paths": paths,
        "stats": stats,
        "top_learners": learners,
        "games": games,
        "faqs": faqs,
    }
    try:
        cache.set(cache_key, payload, 3600)
    except Exception:  # noqa: BLE001
        pass
    return payload


def home(request):
    settings_obj = SiteSettings.load()
    payload = _home_payload(request.LANGUAGE_CODE)
    return render(
        request,
        "core/home.html",
        {
            "site": settings_obj,
            **payload,
        },
    )


def about(request):
    stats = _platform_stats()
    return render(request, "core/about.html", {"stats": stats})


def roadmaps(request, category: str):
    if category not in {"frontend", "backend", "fullstack"}:
        raise Http404
    from apps.courses.services import course_queryset_with_counts

    if category == "fullstack":
        courses = list(
            course_queryset_with_counts()
            .filter(is_published=True, category__in=["frontend", "backend", "fullstack"])
            .order_by("level", "order")
        )
        category_rank = {"fullstack": 0, "frontend": 1, "backend": 2}
        courses.sort(key=lambda item: (category_rank.get(item.category, 3), item.order))
    else:
        courses = list(
            course_queryset_with_counts()
            .filter(is_published=True, category=category)
            .order_by("level", "order")
        )
    apply_many(courses, ["title", "subtitle", "description"], request.LANGUAGE_CODE)
    mark_course_translation_status(courses, request.LANGUAGE_CODE)
    completed_course_ids = set()
    started_course_ids = set()
    if request.user.is_authenticated:
        from apps.lessons.models import Enrollment

        for course_id, is_completed in Enrollment.objects.filter(
            user_uuid=request.user.uuid,
            course_id__in=[course.pk for course in courses],
        ).values_list("course_id", "is_completed"):
            if is_completed:
                completed_course_ids.add(course_id)
            else:
                started_course_ids.add(course_id)
    for course in courses:
        course.is_completed_by_user = course.pk in completed_course_ids
        course.is_started_by_user = course.pk in started_course_ids
    grouped = {
        "beginner": [c for c in courses if c.level == Course.Level.BEGINNER],
        "intermediate": [c for c in courses if c.level == Course.Level.INTERMEDIATE],
        "advanced": [c for c in courses if c.level == Course.Level.ADVANCED],
    }
    titles = {
        "frontend": ("Frontend Roadmap", "Brauzerdan production React ilovasigacha bo‘lgan bosqichlar."),
        "backend": ("Backend Roadmap", "Python va server muhandisligini noldan professional darajagacha o‘rganing."),
        "fullstack": ("Full Stack Roadmap", "Frontend va backend bilimlarini birlashtirib mahsulot yarating."),
    }
    total_minutes = sum(c.duration_minutes for c in courses)
    return render(
        request,
        "core/roadmap.html",
        {
            "category": category,
            "title": titles[category][0],
            "subtitle": titles[category][1],
            "grouped": grouped,
            "total_minutes": total_minutes,
            "course_count": len(courses),
        },
    )


def _courses_payload(language_code, query, category, level, force=False):
    cache_key = f"courses-list:{language_code}:{query}:{category}:{level}"
    if not force:
        try:
            cached = cache.get(cache_key)
            if cached is not None:
                return cached
        except Exception:  # noqa: BLE001
            pass
    from apps.courses.services import course_queryset_with_counts

    courses_qs = course_queryset_with_counts().filter(is_published=True)
    if query:
        courses_qs = courses_qs.filter(Q(title__icontains=query) | Q(description__icontains=query) | Q(slug__icontains=query))
    if category in dict(Course.Category.choices):
        courses_qs = courses_qs.filter(category=category)
    if level in dict(Course.Level.choices):
        courses_qs = courses_qs.filter(level=level)
    courses = list(courses_qs.order_by("category", "order", "title"))
    apply_many(courses, ["title", "subtitle", "description"], language_code)
    mark_course_translation_status(courses, language_code)
    context = {
        "courses": courses,
        "query": query,
        "selected_category": category,
        "selected_level": level,
        "categories": Course.Category.choices,
        "levels": Course.Level.choices,
    }
    try:
        cache.set(cache_key, context, 3600)
    except Exception:  # noqa: BLE001
        pass
    return context


def courses_list(request):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    level = request.GET.get("level", "").strip()
    context = _courses_payload(request.LANGUAGE_CODE, query, category, level)
    if request.htmx:
        return render(request, "courses/partials/course_grid.html", context)
    return render(request, "courses/list.html", context)


def course_detail(request, slug):
    from django.db.models import Prefetch

    from apps.courses.models import Module
    from apps.lessons.models import Enrollment, UserProgress

    try:
        course = (
            Course.objects.filter(is_published=True, slug=slug)
            .prefetch_related(
                Prefetch(
                    "modules",
                    queryset=Module.objects.prefetch_related("lessons").order_by("order"),
                )
            )
            .get()
        )
    except Course.DoesNotExist:
        raise Http404
    enrollment = None
    progress = {}
    if request.user.is_authenticated:
        enrollment = Enrollment.objects.filter(user_uuid=request.user.uuid, course=course).first()
        progress = {
            str(row["lesson_id"]): row
            for row in UserProgress.objects.filter(
                user_uuid=request.user.uuid, lesson__course=course
            ).values("lesson_id", "completed_at", "theory_completed", "quiz_passed", "coding_completed")
        }
    modules = course.modules.all()
    curriculum = []
    previous_completed = True
    ordered_lessons = []
    for module in modules:
        lessons = list(module.lessons.filter(is_published=True).order_by("order"))
        if not lessons:
            continue
        ordered_lessons.extend(lessons)
    if not ordered_lessons:
        ordered_lessons = list(course.lessons.filter(is_published=True).order_by("order"))
    lesson_rows = []
    previous_completed = True
    for lesson in ordered_lessons:
        row_progress = progress.get(str(lesson.id))
        locked = bool(request.user.is_authenticated and not previous_completed)
        lesson_rows.append({"lesson": lesson, "progress": row_progress, "locked": locked})
        previous_completed = bool(row_progress and row_progress.get("completed_at"))
    if modules.exists():
        cursor = iter(lesson_rows)
        for module in modules:
            module_lessons = [row for row in lesson_rows if row["lesson"].module_id == module.id]
            if module_lessons:
                curriculum.append({"module": module, "lessons": module_lessons})
    else:
        curriculum = [{"module": None, "lessons": lesson_rows}]
    course_localized = localize_course(course, request.LANGUAGE_CODE)
    related = list(Course.objects.filter(is_published=True, category=course.category).exclude(pk=course.pk)[:3])
    language_code = request.LANGUAGE_CODE
    apply_translations(course, ["title", "subtitle", "description"], language_code)
    for module in modules:
        apply_translations(module, ["title", "description"], language_code)
    apply_many(ordered_lessons, ["title", "summary"], language_code)
    apply_many(related, ["title", "subtitle", "description"], language_code)
    first_lesson = ordered_lessons[0] if ordered_lessons else None
    course_description = " ".join(strip_tags(course.description or course.subtitle or course.title).split())
    return render(
        request,
        "courses/detail.html",
        {
            "course": course,
            "course_localized": course_localized,
            "curriculum": curriculum,
            "enrollment": enrollment,
            "lesson_count": len(ordered_lessons),
            "related": related,
            "first_lesson": first_lesson,
            "seo_title": f"{course_localized.title} — Virus-Coding",
            "seo_description": course_description[:160],
            "seo_json_ld": course_json_ld(course, course_description, request.path),
        },
    )


def help_center(request):
    query = request.GET.get("q", "").strip()
    faqs = list(FAQ.objects.filter(is_published=True))
    if query:
        faqs = [faq for faq in faqs if query.lower() in faq.question.lower() or query.lower() in faq.answer.lower()]
    localize_faqs(faqs, request.LANGUAGE_CODE)
    return render(
        request,
        "core/help.html",
        {
            "faqs": faqs,
            "query": query,
            "seo_title": "Yordam markazi — Virus-Coding",
            "seo_description": "Virus-Coding platformasi, kurslar, testlar, coding vazifalar, sertifikatlar va xavfsizlik bo‘yicha yordam.",
            "seo_json_ld": faq_json_ld(faqs),
        },
    )


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST":
        ip = request.META.get("REMOTE_ADDR", "unknown")
        key = f"contact:{ip}"
        try:
            if int(cache.get(key, 0)) >= 3:
                messages.error(request, gettext("Juda ko‘p xabar yuborildi. Bir soatdan keyin qayta urinib ko‘ring."))
                return render(request, "core/contact.html", {"form": form}, status=429)
        except Exception:  # noqa: BLE001
            pass
        if form.is_valid():
            contact_message = ContactMessage.objects.create(
                name=form.cleaned_data["name"],
                email=form.cleaned_data["email"],
                subject=form.cleaned_data["subject"],
                message=form.cleaned_data["message"],
                ip_address=request.META.get("REMOTE_ADDR"),
            )
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, timeout=3600)
            except Exception:  # noqa: BLE001
                pass
            try:
                send_mail(
                    f"[Virus-Coding Contact] {form.cleaned_data['subject']}",
                    f"From: {form.cleaned_data['name']} <{form.cleaned_data['email']}>\n\n{form.cleaned_data['message']}",
                    settings.DEFAULT_FROM_EMAIL,
                    [settings.SUPPORT_EMAIL],
                    fail_silently=True,
                )
            except Exception:  # noqa: BLE001
                pass
            messages.success(request, gettext("Xabaringiz yuborildi. Tez orada javob beramiz."))
            return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


def privacy(request):
    return render(request, "core/privacy.html", {"updated": "2026-12-09"})


def terms(request):
    return render(request, "core/terms.html", {"updated": "2026-12-09"})


def offline(request):
    return render(request, "pwa/offline.html")


def service_worker(request):
    from django.template.loader import render_to_string

    response = HttpResponse(
        render_to_string("pwa/service-worker.js", request=request),
        content_type="application/javascript; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["Service-Worker-Allowed"] = "/"
    return response


@require_POST
def dismiss_announcement(request, announcement_id):
    from .announcements import dismiss
    from .models import Announcement

    announcement = get_object_or_404(Announcement, pk=announcement_id)
    dismiss(request, announcement)
    next_url = request.POST.get("next") or ""
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("core:home")


def search(request):
    query = request.GET.get("q", "").strip()
    results = {
        "courses": [],
        "lessons": [],
        "quizzes": [],
        "coding": [],
        "questions": [],
        "games": [],
        "chat": [],
    }
    total = 0
    if len(query) >= 2:
        from apps.coding.models import CodingTask
        from apps.quizzes.models import Quiz

        from apps.courses.services import course_queryset_with_counts

        results["courses"] = list(
            course_queryset_with_counts()
            .filter(is_published=True)
            .filter(Q(title__icontains=query) | Q(description__icontains=query))[:8]
        )
        results["lessons"] = list(
            Lesson.objects.filter(is_published=True)
            .filter(Q(title__icontains=query) | Q(summary__icontains=query))
            .select_related("course")[:10]
        )
        results["quizzes"] = list(
            Quiz.objects.filter(
                is_published=True,
                lesson__is_published=True,
                lesson__course__is_published=True,
            )
            .filter(Q(title__icontains=query) | Q(instructions__icontains=query))
            .select_related("lesson__course")[:8]
        )
        results["coding"] = list(
            CodingTask.objects.filter(
                is_published=True,
                lesson__is_published=True,
                lesson__course__is_published=True,
            )
            .filter(Q(title__icontains=query) | Q(description__icontains=query))
            .select_related("lesson__course")[:8]
        )
        results["games"] = list(
            Game.objects.filter(is_published=True)
            .filter(Q(title__icontains=query) | Q(description__icontains=query))[:6]
        )
        try:
            from apps.community.models import QuestionPost

            results["questions"] = list(
                QuestionPost.objects.filter(
                    Q(title__icontains=query) | Q(body__icontains=query)
                )[:8]
            )
        except Exception:  # noqa: BLE001
            pass
        if getattr(request.user, "is_authenticated", False):
            try:
                from apps.chat.models import ChatRoom, Message

                results["chat"] = list(
                    Message.objects.filter(
                        room__kind=ChatRoom.Kind.CHANNEL,
                        room__is_active=True,
                        is_deleted=False,
                        content__icontains=query,
                    )
                    .select_related("room")
                    .order_by("-created_at")[:8]
                )
            except Exception:  # noqa: BLE001
                pass
        total = sum(len(value) for value in results.values())
        language_code = request.LANGUAGE_CODE
        apply_many(results["courses"], ["title", "subtitle", "description"], language_code)
        mark_course_translation_status(results["courses"], language_code)
        apply_many(results["lessons"], ["title", "summary"], language_code)
        for lesson in results["lessons"]:
            apply_translations(lesson.course, ["title", "subtitle", "description"], language_code)
        apply_many(results["games"], ["title", "description"], language_code)
        for quiz in results["quizzes"]:
            apply_translations(quiz, ["title"], language_code)
            apply_translations(quiz.lesson, ["title"], language_code)
            apply_translations(quiz.lesson.course, ["title", "subtitle", "description"], language_code)
        for task in results["coding"]:
            apply_translations(task, ["title"], language_code)
            apply_translations(task.lesson, ["title"], language_code)
            apply_translations(task.lesson.course, ["title", "subtitle", "description"], language_code)
        try:
            if getattr(request.user, "is_authenticated", False):
                from apps.analytics.services import track_event

                track_event(
                    request,
                    "search",
                    metadata={"results": total, "length": len(query)},
                )
        except Exception:  # noqa: BLE001
            pass
    return render(request, "core/search.html", {"query": query, "results": results, "total": total})


@require_POST
def set_language(request):
    language = request.POST.get("language", "").strip()
    if language not in dict(settings.LANGUAGES):
        return JsonResponse({"ok": False, "error": "Unsupported language"}, status=400)
    translation.activate(language)
    target = request.POST.get("next") or request.META.get("HTTP_REFERER") or reverse("core:home")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("core:home")
    response = redirect(target)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        language,
        max_age=settings.LANGUAGE_COOKIE_AGE,
        samesite="Lax",
        secure=settings.LANGUAGE_COOKIE_SECURE,
    )
    if request.user.is_authenticated:
        request.user.language = language
        request.user.save(using="auth", update_fields=["language"])
    response["Vary"] = "Accept-Language, Cookie"
    return response


@require_POST
def set_theme(request):
    theme = request.POST.get("theme", "dark")
    if request.content_type == "application/json":
        import json

        try:
            theme = json.loads(request.body or b"{}").get("theme", theme)
        except (ValueError, TypeError):
            pass
    if theme not in {"dark", "light", "system"}:
        return JsonResponse({"ok": False}, status=400)
    response = JsonResponse({"ok": True, "theme": theme})
    response.set_cookie("theme", theme, max_age=60 * 60 * 24 * 365, samesite="Lax", secure=settings.LANGUAGE_COOKIE_SECURE)
    if request.user.is_authenticated:
        try:
            profile = request.user.profile
            profile.theme = theme
            profile.save(using="auth", update_fields=["theme", "updated_at"])
        except Exception:  # noqa: BLE001
            pass
    return response


@require_GET
def health_live(request):
    return JsonResponse({"status": "alive", "service": "Virus-Coding"}, status=200)


@require_GET
def health_ready(request):
    from apps.monitoring.health import fresh_snapshot

    snapshot = fresh_snapshot()
    status = 200 if snapshot["required_ok"] else 503
    return JsonResponse(
        {
            "status": "ready" if status == 200 else "unavailable",
            "databases": {
                "main": snapshot["databases"].get("default"),
                "auth": snapshot["databases"].get("auth"),
            },
            "checked_at": snapshot["checked_at"],
        },
        status=status,
    )


@require_GET
def health_overall(request):
    from apps.monitoring.health import public_health

    health = public_health(force=True)
    status = 200 if health["status"] == "operational" else 503
    response = JsonResponse(health, status=status)
    response["Cache-Control"] = "no-store"
    return response


def custom_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def custom_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def custom_500(request):
    try:
        from apps.monitoring.models import ErrorEvent

        exc_type, exc_value, exc_tb = sys.exc_info()
        last = traceback.extract_tb(exc_tb)[-1] if exc_tb else None
        ErrorEvent.objects.create(
            path=request.path[:500],
            method=request.method[:10],
            status_code=500,
            exception_type=exc_type.__name__ if exc_type else "",
            message=(str(exc_value) or "")[:2000],
            user_uuid=getattr(getattr(request, "user", None), "uuid", None)
            if getattr(request, "user", None) and request.user.is_authenticated
            else None,
            ip_address=request.META.get("REMOTE_ADDR"),
        )
    except Exception:  # noqa: BLE001
        logger.exception("Could not persist 500 event")
    return render(request, "errors/500.html", status=500)
