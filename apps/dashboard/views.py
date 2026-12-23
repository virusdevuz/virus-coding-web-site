from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Count, Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _

from apps.accounts.forms import (
    PreferencesForm,
    ProfileDetailsForm,
    ProfileEditForm,
    StyledPasswordChangeForm,
)
from apps.accounts.models import TeacherApplication
from apps.certificates.models import Certificate
from apps.chat.services import is_blocked
from apps.coding.models import CodeSubmission
from apps.community.models import QuestionPost
from apps.courses.models import Course
from apps.gamification.activity import build_activity_heatmap
from apps.gamification.models import DailyActivity, UserAchievement, UserXP, XPTransaction
from apps.gamification.services import ensure_user_xp
from apps.leaderboard.services import build_leaderboard
from apps.lessons.models import Enrollment, Lesson, UserProgress
from apps.lessons.services import get_or_create_progress
from apps.notifications.models import Notification
from apps.quizzes.services import due_review_items
from apps.translations.content import apply_many, apply_translations
from apps.translations.services import localize_course

from .cache import dashboard_cache_key, invalidate_dashboard_cache

logger = logging.getLogger("apps.dashboard")
User = get_user_model()


def _dashboard_counts(user_uuid, total_xp):
    from django.db import connections

    with connections["default"].cursor() as cursor:
        cursor.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM lessons_userprogress
                 WHERE user_uuid = %s AND completed_at IS NOT NULL),
                (SELECT COUNT(*) FROM lessons_enrollment
                 WHERE user_uuid = %s AND is_completed),
                (SELECT COUNT(*) FROM (
                    SELECT DISTINCT task_id FROM coding_codesubmission
                    WHERE user_uuid = %s AND status = %s
                ) AS solved_tasks),
                (SELECT COUNT(*) FROM gamification_userachievement
                 WHERE user_uuid = %s),
                (SELECT COUNT(*) FROM gamification_userxp
                 WHERE total_xp > %s)
            """,
            [user_uuid, user_uuid, user_uuid, CodeSubmission.Status.PASSED, user_uuid, total_xp],
        )
        row = cursor.fetchone()
    return {
        "completed_lessons": row[0] or 0,
        "completed_courses": row[1] or 0,
        "passed_tasks": row[2] or 0,
        "achievements": row[3] or 0,
        "position": (row[4] or 0) + 1 if total_xp > 0 else None,
    }


def _continue_learning(user_uuid):
    enrollments = list(
        Enrollment.objects.filter(user_uuid=user_uuid, is_completed=False)
        .select_related("course")
        .order_by("-last_accessed_at")[:4]
    )
    if not enrollments:
        return []
    courses = [enrollment.course for enrollment in enrollments]
    lessons_by_course = defaultdict(list)
    for lesson in Lesson.objects.filter(course__in=courses, is_published=True).order_by(
        "course_id", "order"
    ):
        lessons_by_course[lesson.course_id].append(lesson)
    completed_by_course = defaultdict(set)
    completed_rows = UserProgress.objects.filter(
        user_uuid=user_uuid,
        lesson__course__in=courses,
        completed_at__isnull=False,
    ).values_list("lesson__course_id", "lesson_id")
    for course_id, lesson_id in completed_rows:
        completed_by_course[course_id].add(lesson_id)
    cards = []
    for enrollment in enrollments:
        course_lessons = lessons_by_course.get(enrollment.course_id, [])
        completed_ids = completed_by_course.get(enrollment.course_id, set())
        next_lesson = next(
            (lesson for lesson in course_lessons if lesson.pk not in completed_ids),
            None,
        )
        total = len(course_lessons)
        cards.append(
            {
                "enrollment": enrollment,
                "course": enrollment.course,
                "next_lesson": next_lesson,
                "percent": round(len(completed_ids) * 100 / total) if total else 0,
                "completed": len(completed_ids),
                "total": total,
            }
        )
    return cards


@login_required
@require_GET
def dashboard_home(request):
    user = request.user
    language_code = request.LANGUAGE_CODE
    cache_key = dashboard_cache_key(user.uuid, language_code)
    try:
        cached_context = cache.get(cache_key)
    except Exception:  # noqa: BLE001
        cached_context = None
    if cached_context is not None:
        request._site_user_xp = cached_context.get("user_xp")
        return render(request, "dashboard/home.html", cached_context)

    user_xp = ensure_user_xp(user.uuid)
    counts = _dashboard_counts(user.uuid, user_xp.total_xp)
    completed_lesson_count = counts["completed_lessons"]
    completed_courses = counts["completed_courses"]
    passed_tasks = counts["passed_tasks"]
    achievements = list(UserAchievement.objects.filter(user_uuid=user.uuid).select_related("achievement")[:6])
    certificates = list(Certificate.objects.filter(user_uuid=user.uuid, revoked_at__isnull=True)[:4])
    recent_activity = list(XPTransaction.objects.filter(user_uuid=user.uuid)[:10])
    notifications = list(Notification.objects.filter(recipient_uuid=user.uuid, is_read=False)[:5])
    position = counts["position"]
    days = [timezone.localdate() - timedelta(days=index) for index in range(6, -1, -1)]
    activity_map = {
        row.date: row for row in DailyActivity.objects.filter(user_uuid=user.uuid, date__in=days)
    }
    weekly_activity = []
    weekly_max = max([row.xp_earned if (row := activity_map.get(day)) else 0 for day in days] + [1])
    for day in days:
        row = activity_map.get(day)
        xp_value = row.xp_earned if row else 0
        weekly_activity.append(
            {
                "date": day.isoformat(),
                "label": day.strftime("%a"),
                "xp": xp_value,
                "lessons": row.lessons_completed if row else 0,
                "height": max(3, round(xp_value * 100 / weekly_max)),
            }
        )
    next_rank = user_xp.next_rank
    recommended = (
        Lesson.objects.filter(is_published=True, course__is_published=True)
        .exclude(user_progress__user_uuid=user.uuid)
        .select_related("course")
        .order_by("course__order", "order")[:4]
    )
    apply_translations(user_xp.rank, ["name"], language_code)
    apply_translations(next_rank, ["name"], language_code)
    recommended = list(recommended)
    continue_learning = _continue_learning(user.uuid)
    bookmarked_lessons = list(
        UserProgress.objects.filter(user_uuid=user.uuid, is_bookmarked=True)
        .select_related("lesson", "lesson__course")
        .order_by("-updated_at")[:6]
    )
    try:
        review_due = due_review_items(user.uuid).count()
    except Exception:  # noqa: BLE001
        review_due = 0
    apply_many(recommended, ["title", "summary"], language_code)
    for lesson in recommended:
        apply_translations(lesson.course, ["title", "subtitle", "description"], language_code)
    for card in continue_learning:
        apply_translations(card["course"], ["title", "subtitle", "description"], language_code)
        apply_translations(card["next_lesson"], ["title", "summary"], language_code)
    for bookmarked in bookmarked_lessons:
        apply_translations(bookmarked.lesson, ["title", "summary"], language_code)
        apply_translations(bookmarked.lesson.course, ["title", "subtitle", "description"], language_code)
    apply_many([row.achievement for row in achievements], ["title", "description"], language_code)
    context = {
        "user_xp": user_xp,
        "next_rank": next_rank,
        "completed_lesson_count": completed_lesson_count,
        "completed_courses": completed_courses,
        "passed_tasks": passed_tasks,
        "achievements": achievements,
        "achievement_count": counts["achievements"],
        "certificates": certificates,
        "recent_activity": recent_activity,
        "notifications": notifications,
        "position": position,
        "weekly_activity": weekly_activity,
        "weekly_activity_json": weekly_activity,
        "continue_learning": continue_learning,
        "bookmarked_lessons": bookmarked_lessons,
        "recommended": recommended,
        "review_due": review_due,
        "daily_goal": getattr(getattr(user, "profile", None), "daily_goal_minutes", 30),
        "today_activity": weekly_activity[-1]["xp"] if weekly_activity else 0,
        "today_label": weekly_activity[-1]["label"] if weekly_activity else "",
    }
    request._site_user_xp = user_xp
    try:
        cache.set(cache_key, context, 30)
    except Exception:  # noqa: BLE001
        pass
    return render(request, "dashboard/home.html", context)


@require_GET
def public_profile(request, username):
    try:
        profile_user = User.objects.using("auth").select_related("profile").get(username__iexact=username, is_active=True)
    except User.DoesNotExist:
        raise Http404("Foydalanuvchi topilmadi.")
    profile = getattr(profile_user, "profile", None)
    user_xp = UserXP.objects.select_related("rank").filter(user_uuid=profile_user.uuid).first()
    achievements = list(UserAchievement.objects.filter(user_uuid=profile_user.uuid).select_related("achievement")[:12])
    completed_courses = list(
        Enrollment.objects.filter(user_uuid=profile_user.uuid, is_completed=True)
        .select_related("course")
        .order_by("-completed_at")[:20]
    )
    language_code = request.LANGUAGE_CODE
    if user_xp:
        apply_translations(user_xp.rank, ["name"], language_code)
    apply_many([row.achievement for row in achievements], ["title", "description"], language_code)
    apply_many([row.course for row in completed_courses], ["title", "subtitle", "description"], language_code)
    certificates = list(
        Certificate.objects.filter(user_uuid=profile_user.uuid, revoked_at__isnull=True)
        .select_related("course")
        .order_by("-issued_at")[:20]
    )
    for certificate in certificates:
        if certificate.course:
            certificate.course_title = localize_course(certificate.course, language_code).title
    questions = QuestionPost.objects.filter(author_uuid=profile_user.uuid).order_by("-created_at")[:5]
    certificates_count = Certificate.objects.filter(user_uuid=profile_user.uuid, revoked_at__isnull=True).count()
    own_teacher_application = None
    if request.user.is_authenticated and request.user.uuid == profile_user.uuid:
        own_teacher_application = (
            TeacherApplication.objects.filter(user=request.user).order_by("-created_at").first()
        )
    online = False
    if profile and profile.show_online_status:
        from django.core.cache import cache

        try:
            online = bool(cache.get(f"online:{profile_user.uuid}"))
        except Exception:  # noqa: BLE001
            online = False
    can_message = False
    blocked = False
    if request.user.is_authenticated and request.user.uuid != profile_user.uuid:
        blocked = is_blocked(request.user.uuid, profile_user.uuid)
        can_message = bool(profile and profile.allow_private_messages and not blocked and not profile.is_minor)
    return render(
        request,
        "dashboard/profile.html",
        {
            "profile_user": profile_user,
            "profile": profile,
            "user_xp": user_xp,
            "achievements": achievements,
            "completed_courses": completed_courses,
            "certificates": certificates,
            "questions": questions,
            "certificates_count": certificates_count,
            "activity": build_activity_heatmap(profile_user.uuid),
            "own_teacher_application": own_teacher_application,
            "online": online,
            "can_message": can_message,
            "blocked": blocked,
            "is_own": request.user.is_authenticated and request.user.uuid == profile_user.uuid,
        },
    )


def _settings_context(request, **overrides):
    user = request.user
    profile = getattr(user, "profile", None)
    if not profile:
        raise Http404
    google_account = None
    try:
        from allauth.socialaccount.models import SocialAccount

        google_account = (
            SocialAccount.objects.using("auth")
            .filter(user=user, provider="google")
            .first()
        )
    except Exception:  # noqa: BLE001
        google_account = None
    context = {
        "profile_form": ProfileEditForm(instance=profile, user=user),
        "details_form": ProfileDetailsForm(instance=user),
        "preferences_form": PreferencesForm(instance=profile, user=user),
        "password_form": StyledPasswordChangeForm(user=user),
        "active_tab": request.GET.get("tab", "profile"),
        "login_history": user.login_history.all()[:10],
        "two_factor_enabled": user.two_factor_enabled,
        "google_account": google_account,
        "site": None,
    }
    context.update(overrides)
    return context


@login_required
def settings_view(request):
    user = request.user
    profile = getattr(user, "profile", None)
    if not profile:
        raise Http404
    context = _settings_context(request)
    if request.method == "POST":
        form_name = request.POST.get("form_name")
        if form_name == "profile":
            profile_form = ProfileEditForm(request.POST, request.FILES, instance=profile, user=user)
            details_form = ProfileDetailsForm(request.POST, instance=user)
            if profile_form.is_valid() and details_form.is_valid():
                profile_form.save()
                details_user = details_form.save(commit=False)
                details_user.save(using="auth")
                invalidate_dashboard_cache(user.uuid)
                messages.success(request, _("Profil ma’lumotlari saqlandi."))
                return redirect("/settings/?tab=profile")
            messages.error(request, _("Profil formasida xatolik bor."))
            context.update({"profile_form": profile_form, "details_form": details_form, "active_tab": "profile"})
        elif form_name == "preferences":
            preferences_form = PreferencesForm(request.POST, instance=profile, user=user)
            if preferences_form.is_valid():
                preferences_form.save()
                invalidate_dashboard_cache(user.uuid)
                response = redirect("/settings/?tab=preferences")
                from django.conf import settings as django_settings

                response.set_cookie(
                    django_settings.LANGUAGE_COOKIE_NAME,
                    user.language,
                    max_age=django_settings.LANGUAGE_COOKIE_AGE,
                    samesite="Lax",
                    secure=django_settings.LANGUAGE_COOKIE_SECURE,
                )
                messages.success(request, _("Sozlamalar saqlandi."))
                return response
            messages.error(request, _("Sozlamalarni tekshiring."))
            context.update({"preferences_form": preferences_form, "active_tab": "preferences"})
        elif form_name == "password":
            password_form = StyledPasswordChangeForm(user=user, data=request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, _("Parol muvaffaqiyatli almashtirildi."))
                try:
                    from apps.notifications.services import create_notification

                    create_notification(
                        user.uuid,
                        "security",
                        "Parol almashtirildi",
                        "Hisobingiz paroli yaqinda o‘zgartirildi.",
                        "/settings/?tab=security",
                    )
                except Exception:  # noqa: BLE001
                    pass
                return redirect("/settings/?tab=security")
            messages.error(request, _("Parolni almashtirishda xatolik."))
            context.update({"password_form": password_form, "active_tab": "security"})
    return render(request, "dashboard/settings.html", context)


@login_required
@require_GET
def sessions_view(request):
    from django.contrib.sessions.models import Session

    now = timezone.now()
    sessions = []
    current_key = request.session.session_key
    for session in Session.objects.using("auth").filter(expire_date__gte=now).order_by("-expire_date")[:200]:
        try:
            from importlib import import_module

            from django.conf import settings

            engine = import_module(settings.SESSION_ENGINE)
            store = engine.SessionStore(session_key=session.session_key)
            data = store.load()
        except Exception:  # noqa: BLE001
            continue
        if str(data.get("_auth_user_id")) != str(request.user.pk):
            continue
        sessions.append(
            {
                "key": session.session_key,
                "expire_date": session.expire_date,
                "is_current": session.session_key == current_key,
                "ip": data.get("_session_ip", ""),
                "user_agent": data.get("_session_user_agent", ""),
            }
        )
    return render(request, "dashboard/sessions.html", {"sessions": sessions})


@login_required
@require_POST
def revoke_session(request, session_key):
    from django.contrib.sessions.models import Session

    if session_key == request.session.session_key:
        messages.error(request, _("Joriy sessiyani bu sahifadan o‘chirib bo‘lmaydi. Chiqishdan foydalaning."))
        return redirect("dashboard:sessions")
    deleted, _details = Session.objects.using("auth").filter(session_key=session_key).delete()
    if deleted:
        messages.success(request, _("Sessiya yakunlandi."))
    return redirect("dashboard:sessions")
