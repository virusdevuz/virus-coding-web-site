from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMultiAlternatives
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.utils.translation import gettext as _

from apps.accounts.models import AuthSecurityLog, LoginHistory, TeacherApplication
from apps.accounts.forms import TeacherApplicationRejectForm
from apps.analytics.dashboard import dashboard_data
from apps.certificates.models import Certificate
from apps.core.email import email_branding
from apps.chat.models import ChatMembership, ChatRoom, Message
from apps.chat.services import delete_message
from apps.community.models import QuestionAnswer, QuestionPost
from apps.core.models import AuditLog, ContactMessage, Report, ReportEvent, SiteSettings
from apps.core.reports import assign_report, record_report_event
from apps.core.services import audit
from apps.courses.teacher_services import SubmissionError, approve_submission, parse_payload, reject_submission, update_submission
from apps.coding.models import CodeSubmission
from apps.courses.models import Course, CourseSubmission
from apps.gamification.models import Achievement, DailyActivity, UserAchievement, UserXP, XPTransaction
from apps.gamification.services import award_xp
from apps.games.models import Game, GameResult
from apps.lessons.models import Lesson, UserProgress
from apps.monitoring.health import check_redis, fresh_snapshot
from apps.monitoring.models import ErrorEvent, HealthSnapshot
from apps.notifications.models import Notification
from apps.notifications.services import create_notification
from apps.quizzes.models import QuizAttempt

from .forms import (
    AnnouncementForm,
    SiteAnnouncementForm,
    MaintenanceModeForm,
    MuteForm,
    ReportActionForm,
    RoleForm,
    SiteSettingsForm,
    TestEmailForm,
    XPAdjustForm,
)
from .registry import CONTENT_REGISTRY, get_content_form
from apps.courses.forms import CourseSubmissionForm

logger = logging.getLogger("apps.control_panel")
User = get_user_model()

ROLE_MODULES = {
    User.Role.ADMINISTRATOR: {"*"},
    User.Role.STUDENT: set(),
    User.Role.TEACHER: set(),
}

PANEL_MODULES = [
    ("overview", "Umumiy", "grid"),
    ("live_users", "Live users", "activity"),
    ("users", "Foydalanuvchilar", "users"),
    ("teachers", "O?qituvchilar", "graduation-cap"),
    ("classes", "Sinflar", "users"),
    ("teacher_applications", "Ustozlikka nomzodlar", "graduation-cap"),
    ("content", "Kontent", "book-open"),
    ("submissions", "Yangi kurslar", "file-text"),
    ("languages", "Tillar va tarjima", "globe"),
    ("translations", "Tarjima", "edit"),
    ("moderation", "Chat moderatsiyasi", "message-square"),
    ("qa", "Q&A moderatsiyasi", "help-circle"),
    ("reports", "Reportlar", "flag"),
    ("certificates", "Sertifikatlar", "award"),
    ("announcements", "E'lonlar", "bell"),
    ("notifications", "Bildirishnomalar", "bell"),
    ("support", "Qo‘llab-quvvatlash", "life-buoy"),
    ("xp", "XP boshqaruvi", "zap"),
    ("settings", "Sayt sozlamalari", "settings"),
    ("service_mode", "Texnik xizmat", "clock"),
    ("email", "Email sozlamalari", "mail"),
    ("monitoring", "Server monitoring", "database"),
    ("analytics", "Analytics", "bar-chart"),
    ("backups", "Backup boshqaruvi", "download"),
    ("security", "Xavfsizlik loglari", "shield"),
]


def allowed_modules(user):
    if not getattr(user, "is_authenticated", False):
        return set()
    if user.is_superuser:
        return {module for module, _label, _icon in PANEL_MODULES}
    return set(ROLE_MODULES.get(user.role, set()))


def can_access(user, module):
    modules = allowed_modules(user)
    return "*" in modules or module in modules


def panel_required(module):
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not can_access(request.user, module):
                raise PermissionDenied("Control panel ruxsati yo‘q.")
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def _panel_context(request):
    modules = allowed_modules(request.user)
    return {
        "panel_modules": [(key, label, icon) for key, label, icon in PANEL_MODULES if "*" in modules or key in modules],
        "panel_user_modules": modules,
        "is_panel_admin": request.user.is_administrator,
    }


def _chart_series(values, labels):
    maximum = max(values or [1])
    return [
        {"label": label, "value": value, "height": round(value * 100 / maximum) if maximum else 0}
        for label, value in zip(labels, values)
    ]


@panel_required("overview")
@require_GET
def overview(request):
    today = timezone.localdate()
    start = today - timedelta(days=6)
    total_users = User.objects.using("auth").count()
    verified_users = User.objects.using("auth").filter(is_email_verified=True).count()
    active_user_ids = set(
        LoginHistory.objects.using("auth").filter(
            success=True, created_at__gte=timezone.now() - timedelta(days=7)
        ).values_list("user_id", flat=True)
    )
    new_registrations = User.objects.using("auth").filter(date_joined__date__gte=start).count()
    registration_rows = (
        User.objects.using("auth")
        .filter(date_joined__date__gte=start)
        .annotate(day=TruncDate("date_joined"))
        .values("day")
        .annotate(total=Count("id"))
    )
    registration_map = {row["day"]: row["total"] for row in registration_rows}
    days = [start + timedelta(days=i) for i in range(7)]
    activity_rows = (
        DailyActivity.objects.filter(date__gte=start).values("date").annotate(total=Sum("xp_earned"))
    )
    activity_map = {row["date"]: row["total"] or 0 for row in activity_rows}
    quiz_total = QuizAttempt.objects.filter(completed_at__isnull=False).count()
    quiz_passed = QuizAttempt.objects.filter(completed_at__isnull=False, passed=True).count()
    quiz_success = round(quiz_passed * 100 / quiz_total) if quiz_total else 0
    snapshot = fresh_snapshot()
    redis_status = check_redis()
    try:
        from apps.presence.services import empty_snapshot, snapshot as presence_snapshot

        online_presence = presence_snapshot()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Online presence snapshot failed: %s", type(exc).__name__)
        from apps.presence.services import empty_snapshot

        online_presence = empty_snapshot()
    context = _panel_context(request)
    context.update(
        {
            "total_users": total_users,
            "verified_users": verified_users,
            "active_users": len(active_user_ids),
            "new_registrations": new_registrations,
            "total_courses": Course.objects.count(),
            "completed_lessons": UserProgress.objects.filter(completed_at__isnull=False).count(),
            "quiz_success": quiz_success,
            "coding_submissions": CodeSubmission.objects.count(),
            "game_activity": GameResult.objects.count(),
            "chat_activity": Message.objects.count(),
            "qa_activity": QuestionPost.objects.count(),
            "certificates_issued": Certificate.objects.filter(revoked_at__isnull=True).count(),
            "pending_reports": Report.objects.filter(status=Report.Status.PENDING).count(),
            "new_contacts": ContactMessage.objects.filter(status=ContactMessage.Status.NEW).count(),
            "system_errors": ErrorEvent.objects.filter(created_at__gte=timezone.now() - timedelta(hours=24)).count(),
            "health": snapshot,
            "redis_status": redis_status,
            "online_total": online_presence["total"],
            "online_registered": online_presence["registered"],
            "online_guests": online_presence["guests"],
            "online_unique_today": online_presence["unique_today"],
            "online_peak_today": online_presence["peak_today"],
            "online_available": online_presence["available"],
            "online_users": online_presence["users"],
            "online_updated_at": online_presence["updated_at"],
            "registration_chart": _chart_series(
                [registration_map.get(day, 0) for day in days], [day.strftime("%Y-%m-%d") for day in days]
            ),
            "xp_chart": _chart_series(
                [activity_map.get(day, 0) for day in days], [day.strftime("%Y-%m-%d") for day in days]
            ),
            "recent_audit": AuditLog.objects.all()[:10],
            "recent_errors": ErrorEvent.objects.all()[:5],
            "recent_reports": Report.objects.filter(status=Report.Status.PENDING)[:5],
            "role_distribution": list(
                User.objects.using("auth").values("role").annotate(total=Count("id")).order_by("-total")
            ),
        }
    )
    return render(request, "control_panel/overview.html", context)


@panel_required("users")
@require_GET
def user_list(request):
    query = request.GET.get("q", "").strip()
    role = request.GET.get("role", "").strip()
    users = User.objects.using("auth").select_related("profile").order_by("-date_joined")
    if query:
        users = users.filter(Q(username__icontains=query) | Q(email__icontains=query))
    if role in dict(User.Role.choices):
        users = users.filter(role=role)
    paginator = Paginator(users, 25)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update(
        {
            "users": page.object_list,
            "page_obj": page,
            "query": query,
            "selected_role": role,
            "roles": User.Role.choices,
            "role_form": RoleForm(),
            "can_manage_users": request.user.is_administrator,
        }
    )
    return render(request, "control_panel/users.html", context)


@panel_required("users")
@require_POST
def bulk_user_action(request):
    if not request.user.is_administrator:
        raise PermissionDenied
    action = request.POST.get("action")
    ids = request.POST.getlist("selected")
    if action not in {"activate", "deactivate"} or not ids:
        messages.error(request, _("Amal yoki foydalanuvchilar tanlanmagan."))
        return redirect("control_panel:users")
    qs = User.objects.using("auth").filter(pk__in=ids).exclude(is_superuser=True).exclude(pk=request.user.pk)
    updated = qs.update(is_active=action == "activate")
    audit(
        request,
        AuditLog.Action.UPDATE,
        target_type="user",
        description=f"Bulk {action}: {updated} users",
    )
    messages.success(request, _("%(count)s ta foydalanuvchi yangilandi.") % {"count": updated})
    return redirect("control_panel:users")


@panel_required("users")
@require_POST
def update_user_role(request, user_uuid):
    if not request.user.is_administrator:
        raise PermissionDenied
    target = User.objects.using("auth").filter(pk=user_uuid).first()
    if target is None:
        messages.error(request, _("Foydalanuvchi topilmadi."))
        return redirect("control_panel:users")
    if target.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    if target.pk == request.user.pk:
        messages.error(request, _("O‘z rolingizni bu yerdan o‘zgartira olmaysiz."))
        return redirect("control_panel:users")
    form = RoleForm(request.POST)
    if form.is_valid():
        target.role = form.cleaned_data["role"]
        target.is_staff = target.role == User.Role.ADMINISTRATOR
        target.save(using="auth", update_fields=["role", "is_staff"])
        audit(
            request,
            AuditLog.Action.UPDATE,
            target_type="user",
            target_uuid=target.uuid,
            description=f"Role set to {target.role}",
        )
        messages.success(request, _("%(username)s roli yangilandi.") % {"username": target.username})
    return redirect("control_panel:users")


@panel_required("users")
@require_POST
def toggle_user_active(request, user_uuid):
    if not request.user.is_administrator:
        raise PermissionDenied
    target = User.objects.using("auth").filter(pk=user_uuid).first()
    if target is None:
        messages.error(request, _("Foydalanuvchi topilmadi."))
        return redirect("control_panel:users")
    if target.is_superuser or target.pk == request.user.pk:
        messages.error(request, _("Bu hisobni bloklash mumkin emas."))
        return redirect("control_panel:users")
    target.is_active = not target.is_active
    target.save(using="auth", update_fields=["is_active"])
    audit(request, AuditLog.Action.UPDATE, target_type="user", target_uuid=target.uuid, description=f"Active={target.is_active}")
    messages.success(request, _("Hisob holati o‘zgartirildi."))
    return redirect("control_panel:users")


@panel_required("users")
@require_POST
def delete_user(request, user_uuid):
    if not request.user.is_administrator:
        raise PermissionDenied
    target = User.objects.using("auth").filter(pk=user_uuid).first()
    if target is None:
        messages.warning(request, _("Foydalanuvchi allaqachon o‘chirilgan yoki topilmadi."))
        return redirect("control_panel:users")
    if target.is_superuser or target.pk == request.user.pk:
        messages.error(request, _("Bu hisobni o‘chirish mumkin emas."))
        return redirect("control_panel:users")
    username = target.username
    try:
        from apps.core.services import anonymize_deleted_user

        anonymize_deleted_user(target.uuid)
        audit(
            request,
            AuditLog.Action.DELETE,
            target_type="user",
            target_uuid=target.uuid,
            description=f"Deleted user {username}",
        )
        target.delete(using="auth")
        messages.success(request, _("%(username)s hisobi o‘chirildi.") % {"username": username})
    except Exception:  # noqa: BLE001
        logger.exception("User deletion failed")
        messages.error(request, _("Foydalanuvchini o‘chirishda xatolik yuz berdi."))
    return redirect("control_panel:users")


@panel_required("submissions")
@require_GET
@panel_required("teacher_applications")
def teacher_applications(request):
    selected_status = request.GET.get("status", "pending").strip()
    if selected_status not in {"pending", "accepted", "rejected", "all"}:
        selected_status = "pending"
    applications = (
        TeacherApplication.objects.select_related("user").order_by("-created_at")
    )
    if selected_status != "all":
        applications = applications.filter(status=selected_status)
    counts = {value: 0 for value, _label in TeacherApplication.Status.choices}
    for row in (
        TeacherApplication.objects.order_by()
        .values("status")
        .annotate(total=Count("id"))
    ):
        counts[row["status"]] = row["total"]
    paginator = Paginator(applications, 20)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update(
        {
            "applications": page.object_list,
            "page_obj": page,
            "selected_status": selected_status,
            "counts": counts,
            "total_count": sum(counts.values()),
            "reject_form": TeacherApplicationRejectForm(),
        }
    )
    return render(request, "control_panel/teacher_applications.html", context)


@panel_required("teacher_applications")
@require_POST
def accept_teacher_application(request, application_id):
    with transaction.atomic(using="auth"):
        application = (
            TeacherApplication.objects.using("auth")
            .select_for_update()
            .filter(pk=application_id)
            .first()
        )
        if application is None:
            messages.error(request, _("Anketa topilmadi."))
            return redirect("control_panel:teacher_applications")
        if application.status != TeacherApplication.Status.PENDING:
            messages.error(request, _("Bu anketa allaqachon ko‘rib chiqilgan."))
            return redirect("control_panel:teacher_applications")
        applicant = (
            User.objects.using("auth")
            .select_for_update()
            .filter(pk=application.user_id)
            .first()
        )
        if applicant is None:
            messages.error(request, _("Anketa egasi topilmadi."))
            return redirect("control_panel:teacher_applications")
        application.status = TeacherApplication.Status.ACCEPTED
        application.rejection_reason = ""
        application.reviewed_by_uuid = request.user.uuid
        application.reviewed_at = timezone.now()
        application.save(
            using="auth",
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by_uuid",
                "reviewed_at",
                "updated_at",
            ],
        )
        update_fields = []
        if not applicant.is_administrator:
            applicant.role = User.Role.TEACHER
            update_fields.append("role")
        if application.first_name:
            applicant.first_name = application.first_name
            update_fields.append("first_name")
        if application.last_name:
            applicant.last_name = application.last_name
            update_fields.append("last_name")
        if update_fields:
            applicant.save(using="auth", update_fields=update_fields)
    audit(
        request,
        AuditLog.Action.UPDATE,
        target_type="teacher_application",
        target_uuid=application.pk,
        description=f"Accepted teacher application for {applicant.username}",
    )
    create_notification(
        applicant.uuid,
        "announcement",
        _("Ustozlik anketangiz tasdiqlandi"),
        _("Ustozlik huquqi berildi. Endi ustozlar panelidan kurs yaratishingiz mumkin."),
        reverse("teacher:dashboard"),
        {"application_id": str(application.pk)},
    )
    messages.success(
        request,
        _("%(name)s ustozlikka qabul qilindi.") % {"name": applicant.display_name},
    )
    return redirect("control_panel:teacher_applications")


@panel_required("teacher_applications")
@require_POST
def reject_teacher_application(request, application_id):
    form = TeacherApplicationRejectForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Rad etish sababini yozing."))
        return redirect("control_panel:teacher_applications")
    reason = form.cleaned_data["reason"]
    with transaction.atomic(using="auth"):
        application = (
            TeacherApplication.objects.using("auth")
            .select_for_update()
            .filter(pk=application_id)
            .first()
        )
        if application is None:
            messages.error(request, _("Anketa topilmadi."))
            return redirect("control_panel:teacher_applications")
        if application.status != TeacherApplication.Status.PENDING:
            messages.error(request, _("Bu anketa allaqachon ko‘rib chiqilgan."))
            return redirect("control_panel:teacher_applications")
        application.status = TeacherApplication.Status.REJECTED
        application.rejection_reason = reason
        application.reviewed_by_uuid = request.user.uuid
        application.reviewed_at = timezone.now()
        application.save(
            using="auth",
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by_uuid",
                "reviewed_at",
                "updated_at",
            ],
        )
    applicant = User.objects.using("auth").filter(pk=application.user_id).first()
    audit(
        request,
        AuditLog.Action.UPDATE,
        target_type="teacher_application",
        target_uuid=application.pk,
        description=f"Rejected teacher application for {application.first_name} {application.last_name}",
    )
    if applicant:
        create_notification(
            applicant.uuid,
            "announcement",
            _("Ustozlik anketangiz rad etildi"),
            reason,
            reverse("accounts:teacher_apply"),
            {"application_id": str(application.pk)},
        )
    messages.success(request, _("Anketa rad etildi va foydalanuvchiga sabab yuborildi."))
    return redirect("control_panel:teacher_applications")


def course_submissions(request):
    status = request.GET.get("status", "").strip()
    submissions = CourseSubmission.objects.select_related("course").order_by("status", "-created_at")
    if status in dict(CourseSubmission.Status.choices):
        submissions = submissions.filter(status=status)
    context = _panel_context(request)
    context.update(
        {
            "submissions": submissions,
            "selected_status": status,
            "statuses": CourseSubmission.Status.choices,
        }
    )
    return render(request, "control_panel/course_submissions.html", context)


@panel_required("submissions")
@require_http_methods(["GET", "POST"])
def course_submission_review(request, submission_id):
    submission = get_object_or_404(CourseSubmission, pk=submission_id)
    form = CourseSubmissionForm(
        request.POST or None,
        initial={
            "title": submission.title,
            "goal": submission.goal,
            "total_hours": submission.total_hours,
            "language_code": submission.language_code,
            "category": submission.category,
            "level": submission.level,
        },
    )
    if request.method == "POST":
        action = request.POST.get("action", "save")
        note = request.POST.get("admin_note", "").strip()
        if action in {"approve", "reject", "changes"}:
            if action == "approve":
                try:
                    parse_payload(request.POST.get("payload") or submission.payload)
                    course = approve_submission(submission, request.user)
                    messages.success(
                        request,
                        _("%(title)s tasdiqlandi va e’lon qilindi.") % {"title": course.title},
                    )
                    return redirect("control_panel:submissions")
                except (SubmissionError, ValueError) as exc:
                    form.add_error(None, _(str(exc)))
            elif note:
                reject_submission(
                    submission,
                    request.user,
                    note,
                    changes=(action == "changes"),
                )
                messages.success(request, _("Kurs holati yangilandi."))
                return redirect("control_panel:submissions")
            else:
                form.add_error(None, "Rad etish yoki qaytarish sababini yozing.")
        elif form.is_valid():
            try:
                submission.title = form.cleaned_data["title"]
                submission.goal = form.cleaned_data["goal"]
                submission.total_hours = form.cleaned_data["total_hours"]
                submission.language_code = form.cleaned_data["language_code"]
                submission.category = form.cleaned_data["category"]
                submission.level = form.cleaned_data["level"]
                submission.payload = parse_payload(request.POST.get("payload"))
                submission.save()
                messages.success(request, _("Kurs ma’lumotlari saqlandi."))
                return redirect("control_panel:course_submission_review", submission_id=submission.pk)
            except SubmissionError as exc:
                form.add_error(None, _(str(exc)))
    context = _panel_context(request)
    context.update(
        {
            "submission": submission,
            "form": form,
            "payload_json": json.dumps(submission.payload, ensure_ascii=False),
        }
    )
    return render(request, "control_panel/course_submission_review.html", context)


@panel_required("content")
@require_GET
def content_list(request, model_slug):
    config = CONTENT_REGISTRY.get(model_slug)
    if not config or config["module"] != "content":
        raise Http404
    model = config["model"]
    if not can_access(request.user, "content"):
        raise PermissionDenied
    query = request.GET.get("q", "").strip()
    objects = model.objects.all()
    if query and config.get("search"):
        query_obj = Q()
        for field in config["search"]:
            query_obj |= Q(**{f"{field}__icontains": query})
        objects = objects.filter(query_obj)
    try:
        objects = objects.order_by("-created_at")
    except Exception:  # noqa: BLE001
        objects = objects.order_by("-pk")
    paginator = Paginator(objects, 30)
    page = paginator.get_page(request.GET.get("page"))
    rows = []
    for obj in page.object_list:
        rows.append(
            {
                "object": obj,
                "values": [str(getattr(obj, field, "") or "") for field in config["list_display"]],
            }
        )
    context = _panel_context(request)
    context.update(
        {
            "config": config,
            "model_slug": model_slug,
            "rows": rows,
            "page_obj": page,
            "query": query,
            "headers": [model._meta.get_field(field.split("__")[0]).verbose_name for field in config["list_display"]],
        }
    )
    return render(request, "control_panel/content_list.html", context)


@panel_required("content")
def content_form(request, model_slug, pk=None):
    config = CONTENT_REGISTRY.get(model_slug)
    if not config or config["module"] != "content":
        raise Http404
    model = config["model"]
    form_class = get_content_form(model, config["fields"])
    instance = None
    if pk is not None:
        instance = get_object_or_404(model, pk=pk)
    form = form_class(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        action = AuditLog.Action.UPDATE if instance else AuditLog.Action.CREATE
        audit(request, action, target_type=model_slug, target_uuid=obj.pk, description=f"{config['title']}: {obj}")
        if not instance and model.__name__ == "Course" and getattr(obj, "is_published", False):
            for recipient_uuid in User.objects.using("auth").filter(is_active=True).values_list("uuid", flat=True)[:2000]:
                create_notification(
                    recipient_uuid,
                    "course",
                    "Yangi kurs qo‘shildi",
                    f"{obj.title} kursi platformada mavjud.",
                    f"/courses/{obj.slug}/",
                    {"course": str(obj.pk)},
                )
        messages.success(request, _("%(title)s saqlandi.") % {"title": config["title"]})
        return redirect("control_panel:content_list", model_slug=model_slug)
    context = _panel_context(request)
    context.update({"form": form, "config": config, "model_slug": model_slug, "instance": instance})
    return render(request, "control_panel/content_form.html", context)


@panel_required("content")
@require_POST
def content_delete(request, model_slug, pk):
    config = CONTENT_REGISTRY.get(model_slug)
    if not config or config["module"] != "content":
        raise Http404
    obj = get_object_or_404(config["model"], pk=pk)
    label = str(obj)
    obj.delete()
    audit(request, AuditLog.Action.DELETE, target_type=model_slug, target_uuid=pk, description=f"Deleted {label}")
    messages.success(request, _("Yozuv o‘chirildi."))
    return redirect("control_panel:content_list", model_slug=model_slug)


@panel_required("languages")
@require_GET
def language_content_list(request, model_slug):
    config = CONTENT_REGISTRY.get(model_slug)
    if not config or config["module"] != "languages":
        raise Http404
    # Reuse the generic list renderer with the languages permission scope.
    model = config["model"]
    query = request.GET.get("q", "").strip()
    objects = model.objects.all()
    if query and config.get("search"):
        query_obj = Q()
        for field in config["search"]:
            query_obj |= Q(**{f"{field}__icontains": query})
        objects = objects.filter(query_obj)
    try:
        objects = objects.order_by("-pk")
    except Exception:  # noqa: BLE001
        pass
    paginator = Paginator(objects, 30)
    page = paginator.get_page(request.GET.get("page"))
    rows = [
        {"object": obj, "values": [str(getattr(obj, field, "") or "") for field in config["list_display"]]}
        for obj in page.object_list
    ]
    context = _panel_context(request)
    context.update(
        {
            "config": config,
            "model_slug": model_slug,
            "rows": rows,
            "page_obj": page,
            "query": query,
            "headers": [model._meta.get_field(field).verbose_name for field in config["list_display"]],
            "translation_scope": True,
        }
    )
    return render(request, "control_panel/content_list.html", context)


@panel_required("languages")
def language_content_form(request, model_slug, pk=None):
    config = CONTENT_REGISTRY.get(model_slug)
    if not config or config["module"] != "languages":
        raise Http404
    model = config["model"]
    form_class = get_content_form(model, config["fields"])
    instance = get_object_or_404(model, pk=pk) if pk is not None else None
    form = form_class(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        audit(request, AuditLog.Action.UPDATE if instance else AuditLog.Action.CREATE, target_type=model_slug, target_uuid=obj.pk)
        messages.success(request, _("Tarjima yozuvi saqlandi."))
        return redirect("control_panel:language_content_list", model_slug=model_slug)
    context = _panel_context(request)
    context.update({"form": form, "config": config, "model_slug": model_slug, "instance": instance, "translation_scope": True})
    return render(request, "control_panel/content_form.html", context)


@panel_required("languages")
@require_POST
def language_content_delete(request, model_slug, pk):
    config = CONTENT_REGISTRY.get(model_slug)
    if not config or config["module"] != "languages":
        raise Http404
    obj = get_object_or_404(config["model"], pk=pk)
    obj.delete()
    messages.success(request, _("Tarjima yozuvi o‘chirildi."))
    return redirect("control_panel:language_content_list", model_slug=model_slug)


@panel_required("teachers")
@require_GET
def teachers_panel(request):
    from apps.classrooms.models import ClassGroup, ClassMembership
    from django.db.models import Count

    teachers = list(User.objects.using("auth").filter(role=User.Role.TEACHER).order_by("username"))
    class_counts = dict(ClassGroup.objects.values_list("teacher_uuid").annotate(total=Count("id")))
    student_counts = {
        row["teacher_uuid"]: row["total"]
        for row in ClassGroup.objects.values("teacher_uuid").annotate(total=Count("memberships", distinct=True))
    }
    for teacher in teachers:
        teacher.class_total = class_counts.get(teacher.uuid, 0)
        teacher.student_total = student_counts.get(teacher.uuid, 0)
    context = _panel_context(request)
    context.update({"teachers": teachers})
    return render(request, "control_panel/teachers.html", context)


@panel_required("classes")
@require_GET
def classes_panel(request):
    from apps.classrooms.models import ClassGroup
    from django.db.models import Count

    query = request.GET.get("q", "").strip()
    classes = ClassGroup.objects.annotate(
        student_total=Count("memberships", distinct=True),
        assignment_total=Count("assignments", distinct=True),
    ).order_by("-created_at")
    if query:
        classes = classes.filter(name__icontains=query) | classes.filter(teacher_username__icontains=query)
    page = Paginator(classes, 25).get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update({"classes": page.object_list, "page_obj": page, "query": query})
    return render(request, "control_panel/classes.html", context)


@panel_required("reports")
@require_GET
def reports(request):
    status_filter = request.GET.get("status", "pending")
    severity = request.GET.get("severity", "")
    assigned_filter = request.GET.get("assigned", "")
    query = request.GET.get("q", "").strip()
    reports_qs = Report.objects.all().prefetch_related("events").order_by("-created_at")
    if status_filter in dict(Report.Status.choices):
        reports_qs = reports_qs.filter(status=status_filter)
    if severity in {"low", "medium", "high", "critical"}:
        reports_qs = reports_qs.filter(severity=severity)
    if assigned_filter == "mine":
        reports_qs = reports_qs.filter(assigned_to_uuid=request.user.uuid)
    elif assigned_filter == "unassigned":
        reports_qs = reports_qs.filter(assigned_to_uuid__isnull=True)
    if query:
        reports_qs = reports_qs.filter(
            Q(reporter_username__icontains=query)
            | Q(details__icontains=query)
            | Q(assigned_to_username__icontains=query)
        )
    paginator = Paginator(reports_qs, 25)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update(
        {
            "reports": page.object_list,
            "page_obj": page,
            "status_filter": status_filter,
            "severity": severity,
            "assigned_filter": assigned_filter,
            "query": query,
            "statuses": Report.Status.choices,
            "action_form": ReportActionForm(),
        }
    )
    return render(request, "control_panel/reports.html", context)


@panel_required("reports")
@require_POST
def resolve_report(request, report_uuid):
    report = get_object_or_404(Report, pk=report_uuid)
    form = ReportActionForm(request.POST)
    if form.is_valid():
        assignee_name = (form.cleaned_data.get("assignee") or "").strip()
        if assignee_name:
            target = User.objects.using("auth").filter(username__iexact=assignee_name).first()
            if target:
                assign_report(report, request.user, target)
            else:
                messages.warning(request, _("Biriktirish uchun foydalanuvchi topilmadi."))
        report.status = form.cleaned_data["status"]
        report.resolution_note = form.cleaned_data["note"]
        report.reviewed_by_uuid = request.user.uuid
        report.resolved_at = timezone.now()
        report.save(
            update_fields=[
                "status",
                "resolution_note",
                "reviewed_by_uuid",
                "resolved_at",
                "updated_at",
            ]
        )
        record_report_event(
            report,
            ReportEvent.Action.STATUS,
            actor=request.user,
            note=f"{report.get_status_display()}: {report.resolution_note}".strip(),
        )
        audit(request, AuditLog.Action.MODERATE, target_type="report", target_uuid=report.pk, description=report.status)
        try:
            create_notification(
                report.reporter_uuid,
                "announcement",
                "Shikoyat holati yangilandi",
                f"Shikoyatingiz holati: {report.get_status_display()}",
                "",
            )
        except Exception:  # noqa: BLE001
            pass
        messages.success(request, _("Report yangilandi."))
    return redirect("control_panel:reports")


@panel_required("moderation")
@require_GET
def chat_moderation(request):
    flagged = Message.objects.filter(is_flagged=True, is_deleted=False).select_related("room").order_by("-created_at")[:100]
    recent = Message.objects.filter(is_deleted=False).select_related("room").order_by("-created_at")[:50]
    query = request.GET.get("q", "").strip()
    if query:
        flagged = Message.objects.filter(content__icontains=query).select_related("room").order_by("-created_at")[:100]
    context = _panel_context(request)
    context.update(
        {
            "flagged": flagged,
            "recent": recent,
            "mute_form": MuteForm(),
            "mute_usernames": User.objects.using("auth")
            .filter(is_active=True)
            .order_by("username")
            .values_list("username", flat=True)[:500],
            "query": query,
        }
    )
    return render(request, "control_panel/chat_moderation.html", context)


@panel_required("moderation")
@require_POST
def moderate_delete_message(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    try:
        delete_message(request.user, message)
        audit(request, AuditLog.Action.MODERATE, target_type="message", target_uuid=message.pk, description="Deleted by moderator")
        messages.success(request, _("Xabar o‘chirildi."))
    except Exception as exc:  # noqa: BLE001
        messages.error(request, _(str(exc)))
    return redirect(request.POST.get("next") or "control_panel:chat_moderation")


@panel_required("moderation")
@require_POST
def moderate_approve_message(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    message.is_flagged = False
    message.flag_reason = ""
    message.save(update_fields=["is_flagged", "flag_reason", "updated_at"])
    audit(request, AuditLog.Action.MODERATE, target_type="message", target_uuid=message.pk, description="Flag cleared")
    messages.success(request, _("Xabar tekshirildi va flag olib tashlandi."))
    return redirect(request.POST.get("next") or "control_panel:chat_moderation")


@panel_required("moderation")
@require_POST
def mute_user(request):
    form = MuteForm(request.POST)
    if form.is_valid():
        target = User.objects.using("auth").filter(username__iexact=form.cleaned_data["username"]).first()
        if not target:
            messages.error(request, _("Foydalanuvchi topilmadi."))
            return redirect("control_panel:chat_moderation")
        room = form.cleaned_data["room"]
        membership, _created = ChatMembership.objects.get_or_create(room=room, user_uuid=target.uuid)
        membership.muted_until = timezone.now() + timedelta(minutes=form.cleaned_data["minutes"])
        membership.mute_reason = form.cleaned_data.get("reason", "")
        membership.save(update_fields=["muted_until", "mute_reason", "updated_at"])
        audit(request, AuditLog.Action.MODERATE, target_type="user", target_uuid=target.uuid, description=f"Muted in {room.name}")
        create_notification(
            target.uuid,
            "security",
            "Chatda jimlantirildingiz",
            f"{room.name} kanalida {form.cleaned_data['minutes']} daqiqaga yozish cheklandi."
            + (f" Sabab: {form.cleaned_data['reason']}" if form.cleaned_data.get("reason") else ""),
            f"/chat/room/{room.pk}/",
        )
        messages.success(request, _("Foydalanuvchi jimlantirildi."))
    else:
        messages.error(request, _("Forma xatoliklarini tekshiring."))
    return redirect("control_panel:chat_moderation")


@panel_required("qa")
@require_GET
def qa_moderation(request):
    query = request.GET.get("q", "").strip()
    questions = QuestionPost.objects.all().order_by("-created_at")
    if query:
        questions = questions.filter(Q(title__icontains=query) | Q(body__icontains=query))
    paginator = Paginator(questions, 25)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update({"questions": page.object_list, "page_obj": page, "query": query})
    return render(request, "control_panel/qa_moderation.html", context)


@panel_required("qa")
@require_POST
def moderate_question(request, question_uuid):
    question = get_object_or_404(QuestionPost, pk=question_uuid)
    action = request.POST.get("action")
    if action == "lock":
        question.is_locked = not question.is_locked
        question.save(update_fields=["is_locked", "updated_at"])
    elif action == "pin":
        question.is_pinned = not question.is_pinned
        question.save(update_fields=["is_pinned", "updated_at"])
    elif action == "delete":
        question.delete()
        messages.success(request, _("Savol o‘chirildi."))
        return redirect("control_panel:qa")
    audit(request, AuditLog.Action.MODERATE, target_type="question", target_uuid=question_uuid, description=action or "")
    messages.success(request, _("Savol holati o‘zgartirildi."))
    return redirect("control_panel:qa")


@panel_required("support")
@require_GET
def support_inbox(request):
    messages_qs = ContactMessage.objects.all().order_by("-created_at")
    status_filter = request.GET.get("status", "")
    if status_filter in dict(ContactMessage.Status.choices):
        messages_qs = messages_qs.filter(status=status_filter)
    paginator = Paginator(messages_qs, 25)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update({"contacts": page.object_list, "page_obj": page, "statuses": ContactMessage.Status.choices, "status_filter": status_filter})
    return render(request, "control_panel/support.html", context)


@panel_required("support")
@require_POST
def update_contact(request, contact_uuid):
    contact = get_object_or_404(ContactMessage, pk=contact_uuid)
    status = request.POST.get("status")
    if status in dict(ContactMessage.Status.choices):
        contact.status = status
        contact.internal_note = (request.POST.get("note") or "")[:2000]
        contact.handled_by_uuid = request.user.uuid
        contact.save(update_fields=["status", "internal_note", "handled_by_uuid", "updated_at"])
        messages.success(request, _("Murojaat yangilandi."))
    return redirect("control_panel:support")


@panel_required("certificates")
@require_GET
def certificates(request):
    certs = Certificate.objects.select_related("course").order_by("-issued_at")
    paginator = Paginator(certs, 25)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update({"certificates": page.object_list, "page_obj": page})
    return render(request, "control_panel/certificates.html", context)


@panel_required("certificates")
@require_POST
def revoke_certificate(request, certificate_uuid):
    cert = get_object_or_404(Certificate, pk=certificate_uuid)
    action = request.POST.get("action")
    if action == "revoke":
        cert.revoked_at = timezone.now()
        cert.revocation_reason = (request.POST.get("reason") or "Administrator tomonidan bekor qilindi.")[:300]
        audit(request, AuditLog.Action.MODERATE, target_type="certificate", target_uuid=cert.pk, description=cert.certificate_code)
    elif action == "reinstate":
        cert.revoked_at = None
        cert.revocation_reason = ""
        audit(request, AuditLog.Action.MODERATE, target_type="certificate", target_uuid=cert.pk, description="Reinstated")
    cert.save(update_fields=["revoked_at", "revocation_reason", "updated_at"])
    if cert.user_uuid:
        create_notification(
            cert.user_uuid,
            "certificate",
            "Sertifikat holati o‘zgardi",
            f"{cert.course_title} sertifikati {'bekor qilindi' if action == 'revoke' else 'qayta tiklandi'}.",
            "/certificates/",
        )
    messages.success(request, _("Sertifikat yangilandi."))
    return redirect("control_panel:certificates")


@panel_required("announcements")
@require_GET
def announcements_panel(request):
    from django.db.models import Count

    from apps.core.models import Announcement
    from apps.core.announcements import invalidate_cache

    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    items = Announcement.objects.annotate(dismiss_count=Count("dismissals", distinct=True)).order_by("-is_pinned", "-created_at")
    if status == "published":
        items = items.filter(is_published=True)
    elif status == "draft":
        items = items.filter(is_published=False)
    elif status == "active":
        from django.utils import timezone
        from django.db.models import Q

        now = timezone.now()
        items = items.filter(is_published=True).filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now)).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
    if query:
        items = items.filter(title__icontains=query)
    page = Paginator(items, 25).get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update({"announcements": page.object_list, "page_obj": page, "status": status, "query": query})
    return render(request, "control_panel/announcements.html", context)


@panel_required("announcements")
@require_http_methods(["GET", "POST"])
def announcement_create(request):
    from apps.core.models import Announcement
    from apps.core.announcements import invalidate_cache
    from apps.core.services import audit
    from apps.core.models import AuditLog

    form = SiteAnnouncementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.class_group_uuid = form.cleaned_data["class_group"].pk if form.cleaned_data.get("class_group") else None
        item.course_uuid = form.cleaned_data["course"].pk if form.cleaned_data.get("course") else None
        item.created_by_uuid = request.user.uuid
        item.created_by_username = request.user.username
        item.save()
        invalidate_cache()
        audit(request, AuditLog.Action.CREATE, target_type="announcement", target_uuid=item.pk, description=item.title)
        messages.success(request, "E?lon yaratildi.")
        return redirect("control_panel:announcements")
    return render(request, "control_panel/announcement_form.html", {"form": form, "title": "Yangi e?lon"})


@panel_required("announcements")
@require_http_methods(["GET", "POST"])
def announcement_edit(request, announcement_id):
    from apps.core.models import Announcement, AuditLog
    from apps.core.announcements import invalidate_cache
    from apps.core.services import audit

    item = get_object_or_404(Announcement, pk=announcement_id)
    form = SiteAnnouncementForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.class_group_uuid = form.cleaned_data["class_group"].pk if form.cleaned_data.get("class_group") else None
        item.course_uuid = form.cleaned_data["course"].pk if form.cleaned_data.get("course") else None
        item.save()
        invalidate_cache()
        audit(request, AuditLog.Action.UPDATE, target_type="announcement", target_uuid=item.pk, description=item.title)
        messages.success(request, "E?lon saqlandi.")
        return redirect("control_panel:announcements")
    return render(request, "control_panel/announcement_form.html", {"form": form, "title": "E?lonni tahrirlash", "announcement": item})


@panel_required("announcements")
@require_POST
def announcement_toggle(request, announcement_id):
    from apps.core.models import Announcement, AuditLog
    from apps.core.announcements import invalidate_cache
    from apps.core.services import audit

    item = get_object_or_404(Announcement, pk=announcement_id)
    item.is_published = not item.is_published
    item.save(update_fields=["is_published", "updated_at"])
    invalidate_cache()
    audit(request, AuditLog.Action.UPDATE, target_type="announcement", target_uuid=item.pk, description="published" if item.is_published else "draft")
    messages.success(request, "E?lon holati yangilandi.")
    return redirect("control_panel:announcements")


@panel_required("announcements")
@require_POST
def announcement_delete(request, announcement_id):
    from apps.core.models import Announcement, AuditLog
    from apps.core.announcements import invalidate_cache
    from apps.core.services import audit

    item = get_object_or_404(Announcement, pk=announcement_id)
    title = item.title
    item.delete()
    invalidate_cache()
    audit(request, AuditLog.Action.DELETE, target_type="announcement", target_uuid=announcement_id, description=title)
    messages.success(request, "E?lon o?chirildi.")
    return redirect("control_panel:announcements")


@panel_required("notifications")
@require_GET
def notifications_panel(request):
    recent = Notification.objects.all().order_by("-created_at")[:30]
    context = _panel_context(request)
    context.update({"form": AnnouncementForm(), "recent": recent})
    return render(request, "control_panel/notifications.html", context)


@panel_required("notifications")
@require_POST
def send_announcement(request):
    form = AnnouncementForm(request.POST)
    if form.is_valid():
        users = User.objects.using("auth").filter(is_active=True).values_list("uuid", flat=True)
        count = 0
        for user_uuid in users:
            create_notification(
                user_uuid,
                "announcement",
                form.cleaned_data["title"],
                form.cleaned_data["body"],
                form.cleaned_data["url"] or "/",
            )
            count += 1
        audit(request, AuditLog.Action.CREATE, target_type="announcement", description=f"{count} users")
        messages.success(
            request,
            _("E’lon %(count)s ta faol foydalanuvchiga yuborildi.") % {"count": count},
        )
    else:
        messages.error(request, _("Formani tekshiring."))
    return redirect("control_panel:notifications")


@panel_required("settings")
@require_GET
def site_settings_view(request):
    settings_obj = SiteSettings.load()
    context = _panel_context(request)
    context.update({"form": SiteSettingsForm(instance=settings_obj)})
    return render(request, "control_panel/settings.html", context)


@panel_required("settings")
@require_POST
def site_settings_update(request):
    settings_obj = SiteSettings.load()
    form = SiteSettingsForm(request.POST, instance=settings_obj)
    if form.is_valid():
        form.save()
        cache.delete("site-settings")
        audit(request, AuditLog.Action.UPDATE, target_type="site_settings", description="Updated")
        messages.success(request, _("Sayt sozlamalari saqlandi."))
        return redirect("control_panel:settings")
    context = _panel_context(request)
    context.update({"form": form})
    return render(request, "control_panel/settings.html", context, status=400)


@panel_required("service_mode")
@require_http_methods(["GET", "POST"])
def service_mode(request):
    site = SiteSettings.load()
    if request.method == "POST":
        form = MaintenanceModeForm(request.POST, instance=site)
        if form.is_valid():
            site = form.save(commit=False)
            site.maintenance_starts_at = form.cleaned_data["computed_starts_at"]
            site.maintenance_ends_at = form.cleaned_data["computed_ends_at"]
            site.save()
            cache.delete("site-settings")
            audit(
                request,
                AuditLog.Action.UPDATE,
                target_type="maintenance_mode",
                description="enabled" if site.maintenance_enabled else "disabled",
            )
            messages.success(request, _("Texnik xizmat rejimi saqlandi."))
            return redirect("control_panel:service_mode")
    else:
        form = MaintenanceModeForm(instance=site)
    context = _panel_context(request)
    context.update(
        {
            "form": form,
            "site_settings": site,
            "now": timezone.now(),
            "maintenance_status": site.maintenance_status,
        }
    )
    return render(request, "control_panel/service_mode.html", context)


@panel_required("email")
@require_GET
def email_settings(request):
    context = _panel_context(request)
    configured = bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)
    context.update(
        {
            "form": TestEmailForm(),
            "email_backend": settings.EMAIL_BACKEND.split(".")[-1],
            "email_host": settings.EMAIL_HOST,
            "email_port": settings.EMAIL_PORT,
            "email_tls": settings.EMAIL_USE_TLS,
            "email_configured": configured,
            "email_from": settings.DEFAULT_FROM_EMAIL,
        }
    )
    return render(request, "control_panel/email.html", context)


@panel_required("email")
@require_POST
def test_email(request):
    form = TestEmailForm(request.POST)
    if form.is_valid():
        try:
            brand = email_branding()
            text = render_to_string("emails/test_email.txt", brand)
            html = render_to_string("emails/test_email.html", brand)
            message = EmailMultiAlternatives(
                "Virus-Coding email test",
                text,
                settings.DEFAULT_FROM_EMAIL,
                [form.cleaned_data["email"]],
            )
            message.attach_alternative(html, "text/html")
            message.send(fail_silently=False)
            messages.success(request, _("Test email yuborildi."))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Test email failed: %s", type(exc).__name__)
            messages.error(request, _("Email yuborilmadi. SMTP sozlamalarini tekshiring."))
    else:
        messages.error(request, _("Email manzilini tekshiring."))
    return redirect("control_panel:email")


@panel_required("monitoring")
@require_GET
def monitoring_view(request):
    from apps.monitoring.metrics import collect_server_metrics

    snapshot = fresh_snapshot()
    redis = check_redis()
    metrics = collect_server_metrics()
    for key, label in (
        ("cpu", "CPU"),
        ("memory", "RAM"),
        ("disk", "Disk"),
    ):
        if metrics["status"].get(key) == "critical" and cache.add(
            f"monitor:alert:{key}", 1, 1800
        ):
            messages.warning(request, _("%(label)s resursi kritik darajaga yetdi.") % {"label": label})
    context = _panel_context(request)
    context.update(
        {
            "snapshot": snapshot,
            "redis_status": redis,
            "metrics": metrics,
            "snapshots": HealthSnapshot.objects.all()[:20],
            "errors": ErrorEvent.objects.all()[:20],
        }
    )
    return render(request, "control_panel/monitoring.html", context)


@panel_required("monitoring")
@require_GET
def monitoring_metrics_json(request):
    from django.http import JsonResponse
    from apps.monitoring.metrics import collect_server_metrics

    return JsonResponse(collect_server_metrics())


@panel_required("security")
@require_GET
def security_logs(request):
    query = request.GET.get("q", "").strip()
    severity = request.GET.get("severity", "").strip()
    action = request.GET.get("action", "").strip()
    auth_logs = AuthSecurityLog.objects.all().order_by("-created_at")
    if severity in dict(AuthSecurityLog.Severity.choices):
        auth_logs = auth_logs.filter(severity=severity)
    if query:
        auth_logs = auth_logs.filter(Q(event__icontains=query))
    audit_logs = AuditLog.objects.all().order_by("-created_at")
    if action in dict(AuditLog.Action.choices):
        audit_logs = audit_logs.filter(action=action)
    if query:
        audit_logs = audit_logs.filter(Q(actor_username__icontains=query) | Q(description__icontains=query))
    context = _panel_context(request)
    context.update(
        {
            "auth_logs": auth_logs[:100],
            "audit_logs": audit_logs[:100],
            "severity": severity,
            "severities": AuthSecurityLog.Severity.choices,
            "action": action,
            "actions": AuditLog.Action.choices,
            "query": query,
        }
    )
    return render(request, "control_panel/security.html", context)


@panel_required("analytics")
@require_GET
def analytics_dashboard(request):
    context = _panel_context(request)
    context.update(dashboard_data())
    return render(request, "control_panel/analytics.html", context)


@panel_required("xp")
@require_GET
def xp_management(request):
    top = UserXP.objects.select_related("rank").order_by("-total_xp")[:30]
    context = _panel_context(request)
    context.update({"form": XPAdjustForm(), "users": top})
    return render(request, "control_panel/xp.html", context)


@panel_required("xp")
@require_POST
def adjust_xp(request):
    if not request.user.is_administrator:
        raise PermissionDenied
    form = XPAdjustForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("XP formasi xatolik."))
        return redirect("control_panel:xp")
    target = User.objects.using("auth").filter(username__iexact=form.cleaned_data["username"]).first()
    if not target:
        messages.error(request, _("Foydalanuvchi topilmadi."))
        return redirect("control_panel:xp")
    result = award_xp(
        target.uuid,
        form.cleaned_data["amount"],
        XPTransaction.Reason.ADMIN_ADJUSTMENT,
        uuid.uuid4(),
        form.cleaned_data["description"],
        evaluate=False,
    )
    audit(
        request,
        AuditLog.Action.XP_ADJUST,
        target_type="user",
        target_uuid=target.uuid,
        description=f"{result.amount:+d} XP",
    )
    create_notification(
        target.uuid,
        "announcement",
        "XP balansingiz o‘zgartirildi",
        f"Administrator tomonidan {result.amount:+d} XP. Sabab: {form.cleaned_data['description']}",
        "/dashboard/",
    )
    messages.success(request, _("XP yangilandi: %(xp)s.") % {"xp": result.total_xp})
    return redirect("control_panel:xp")


@panel_required("monitoring")
@require_POST
def health_refresh(request):
    cache.delete("health-dashboard")
    cache.delete("monitor:server:current")
    fresh_snapshot()
    from apps.monitoring.metrics import collect_server_metrics

    collect_server_metrics(force=True)
    messages.success(request, _("Health check yangilandi."))
    return redirect("control_panel:monitoring")
