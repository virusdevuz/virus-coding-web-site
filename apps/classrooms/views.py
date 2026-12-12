from __future__ import annotations

import csv
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.courses.models import Course
from apps.gamification.services import award_xp
from apps.notifications.services import create_notification

from .forms import (
    AssignmentForm,
    AssignmentTemplateForm,
    ClassAnnouncementForm,
    ClassGroupForm,
    GradeForm,
    JoinClassForm,
    SubmissionForm,
)
from .models import (
    Assignment,
    AssignmentSubmission,
    AssignmentTemplate,
    Attendance,
    ClassAnnouncement,
    ClassGroup,
    ClassMembership,
    generate_invite_code,
)


def _is_teacher(user) -> bool:
    return bool(user.is_authenticated and (user.is_teacher or user.is_superuser))


def teacher_required(view):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not _is_teacher(request.user):
            raise PermissionDenied("Faqat o‘qituvchilar uchun.")
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    return wrapper


def _teacher_class(request, class_id) -> ClassGroup:
    return get_object_or_404(
        ClassGroup.objects.prefetch_related("memberships", "assignments"),
        pk=class_id,
        teacher_uuid=request.user.uuid,
    )


def _student_membership(request, class_id) -> ClassMembership:
    membership = (
        ClassMembership.objects.select_related("class_group")
        .filter(
            class_group_id=class_id,
            class_group__is_archived=False,
            student_uuid=request.user.uuid,
        )
        .first()
    )
    if not membership:
        raise Http404
    return membership


@teacher_required
@require_GET
def teacher_dashboard(request):
    classes = (
        ClassGroup.objects.filter(teacher_uuid=request.user.uuid)
        .annotate(
            student_total=Count("memberships", distinct=True),
            assignment_total=Count("assignments", distinct=True),
        )
        .order_by("-is_archived", "-created_at")
    )
    class_ids = [item.pk for item in classes]
    assignments = Assignment.objects.filter(class_group_id__in=class_ids)
    submissions = AssignmentSubmission.objects.filter(assignment__class_group_id__in=class_ids)
    graded = submissions.filter(status=AssignmentSubmission.Status.GRADED)
    avg_score = (
        round(sum(item.score or 0 for item in graded) / graded.count(), 1)
        if graded.count()
        else 0
    )
    context = {
        "classes": classes,
        "total_students": ClassMembership.objects.filter(class_group_id__in=class_ids).count(),
        "active_assignments": assignments.filter(is_published=True).count(),
        "submission_count": submissions.count(),
        "graded_count": graded.count(),
        "avg_score": avg_score,
        "recent_submissions": submissions.select_related("assignment", "assignment__class_group")[:8],
    }
    return render(request, "classrooms/teacher_dashboard.html", context)


@teacher_required
@require_http_methods(["GET", "POST"])
def class_create(request):
    form = ClassGroupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        class_group = form.save(commit=False)
        class_group.teacher_uuid = request.user.uuid
        class_group.teacher_username = request.user.username
        class_group.save()
        messages.success(request, "Sinf yaratildi.")
        return redirect("classrooms:teacher_class_detail", class_id=class_group.pk)
    return render(request, "classrooms/class_form.html", {"form": form, "title": "Yangi sinf"})


@teacher_required
@require_GET
def class_detail(request, class_id):
    class_group = _teacher_class(request, class_id)
    assignments = class_group.assignments.select_related("course", "lesson", "quiz", "coding_task").annotate(
        submission_total=Count("submissions", distinct=True)
    )
    members = class_group.memberships.all()
    submissions = AssignmentSubmission.objects.filter(assignment__class_group=class_group)
    graded = submissions.filter(status=AssignmentSubmission.Status.GRADED)
    avg_score = (
        round(sum(item.score or 0 for item in graded) / graded.count(), 1)
        if graded.count()
        else 0
    )
    assignment_total = len(assignments)
    completion_rate = (
        round(submissions.values("student_uuid").distinct().count() * 100 / (members.count() * assignment_total))
        if members.count() and assignment_total
        else 0
    )
    context = {
        "class_group": class_group,
        "assignments": assignments,
        "members": members,
        "announcement_form": ClassAnnouncementForm(),
        "announcements": class_group.announcements.all()[:6],
        "student_count": members.count(),
        "avg_score": avg_score,
        "completion_rate": min(100, completion_rate),
        "template_count": AssignmentTemplate.objects.filter(teacher_uuid=request.user.uuid).count(),
    }
    return render(request, "classrooms/class_detail.html", context)


@teacher_required
@require_http_methods(["GET", "POST"])
def class_edit(request, class_id):
    class_group = _teacher_class(request, class_id)
    form = ClassGroupForm(request.POST or None, instance=class_group)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Sinf yangilandi.")
        return redirect("classrooms:teacher_class_detail", class_id=class_group.pk)
    return render(request, "classrooms/class_form.html", {"form": form, "title": "Sinfni tahrirlash"})


@teacher_required
@require_POST
def rotate_invite(request, class_id):
    class_group = _teacher_class(request, class_id)
    code = generate_invite_code()
    while ClassGroup.objects.filter(invite_code=code).exclude(pk=class_group.pk).exists():
        code = generate_invite_code()
    class_group.invite_code = code
    class_group.save(update_fields=["invite_code", "updated_at"])
    messages.success(request, "Taklif kodi yangilandi.")
    return redirect("classrooms:teacher_class_detail", class_id=class_group.pk)


@teacher_required
@require_POST
def archive_class(request, class_id):
    class_group = _teacher_class(request, class_id)
    class_group.is_archived = not class_group.is_archived
    class_group.save(update_fields=["is_archived", "updated_at"])
    messages.success(request, "Sinf holati yangilandi.")
    return redirect("classrooms:teacher_class_detail", class_id=class_group.pk)


@teacher_required
@require_http_methods(["GET", "POST"])
def assignment_create(request, class_id):
    class_group = _teacher_class(request, class_id)
    template = None
    template_id = request.GET.get("template") or request.POST.get("template_id")
    if template_id:
        template = AssignmentTemplate.objects.filter(
            pk=template_id,
            teacher_uuid=request.user.uuid,
        ).first()
    initial = {}
    if template:
        initial = {
            "title": template.title,
            "instructions": template.instructions,
            "kind": template.kind,
            "max_score": template.max_score,
        }
    form = AssignmentForm(request.POST or None, initial=initial, teacher_uuid=request.user.uuid)
    if request.method == "POST" and form.is_valid():
        assignment = form.save(commit=False)
        assignment.class_group = class_group
        assignment.teacher_uuid = request.user.uuid
        assignment.template = template or form.cleaned_data.get("template")
        assignment.save()
        for membership in class_group.memberships.all():
            create_notification(
                membership.student_uuid,
                "course",
                "Yangi topshiriq",
                f"{class_group.name}: {assignment.title}",
                f"/classes/assignments/{assignment.pk}/",
            )
        messages.success(request, "Topshiriq yaratildi.")
        return redirect("classrooms:teacher_assignment_detail", assignment_id=assignment.pk)
    return render(
        request,
        "classrooms/assignment_form.html",
        {"form": form, "class_group": class_group, "template": template, "title": "Yangi topshiriq"},
    )


@teacher_required
@require_GET
def assignment_detail(request, assignment_id):
    assignment = get_object_or_404(
        Assignment.objects.select_related("class_group"),
        pk=assignment_id,
        class_group__teacher_uuid=request.user.uuid,
    )
    submissions = assignment.submissions.select_related("assignment").order_by("-submitted_at")
    return render(
        request,
        "classrooms/assignment_detail.html",
        {"assignment": assignment, "submissions": submissions},
    )


@teacher_required
@require_POST
def grade_submission(request, submission_id):
    submission = get_object_or_404(
        AssignmentSubmission.objects.select_related("assignment", "assignment__class_group"),
        pk=submission_id,
        assignment__class_group__teacher_uuid=request.user.uuid,
    )
    form = GradeForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Baho formasi noto‘g‘ri.")
        return redirect("classrooms:teacher_assignment_detail", assignment_id=submission.assignment_id)
    submission.score = min(form.cleaned_data["score"], submission.assignment.max_score)
    submission.teacher_comment = form.cleaned_data["teacher_comment"]
    submission.status = AssignmentSubmission.Status.GRADED
    submission.graded_at = timezone.now()
    submission.save(update_fields=["score", "teacher_comment", "status", "graded_at"])
    try:
        award_xp(
            submission.student_uuid,
            max(1, submission.score // 10),
            "assignment",
            submission.pk,
            description=f"Topshiriq baholandi: {submission.assignment.title}",
        )
    except Exception:  # noqa: BLE001
        pass
    create_notification(
        submission.student_uuid,
        "course",
        "Topshiriq baholandi",
        f"{submission.assignment.title}: {submission.score}/{submission.assignment.max_score}",
        f"/classes/assignments/{submission.assignment_id}/",
    )
    messages.success(request, "Baho saqlandi.")
    return redirect("classrooms:teacher_assignment_detail", assignment_id=submission.assignment_id)


@teacher_required
@require_POST
def class_announcement(request, class_id):
    class_group = _teacher_class(request, class_id)
    form = ClassAnnouncementForm(request.POST)
    if form.is_valid():
        announcement = form.save(commit=False)
        announcement.class_group = class_group
        announcement.teacher_uuid = request.user.uuid
        announcement.save()
        for membership in class_group.memberships.all():
            create_notification(
                membership.student_uuid,
                "announcement",
                announcement.title,
                announcement.body[:400],
                f"/classes/{class_group.pk}/",
            )
        messages.success(request, "E’lon yuborildi.")
    else:
        messages.error(request, "E’lon matnini tekshiring.")
    return redirect("classrooms:teacher_class_detail", class_id=class_group.pk)


@teacher_required
@require_GET
def export_class_csv(request, class_id):
    class_group = _teacher_class(request, class_id)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="{slugify(class_group.name) or "class"}-results.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(["student", "assignment", "kind", "status", "score", "max_score", "submitted_at"])
    for submission in AssignmentSubmission.objects.filter(
        assignment__class_group=class_group
    ).select_related("assignment"):
        writer.writerow(
            [
                submission.student_username,
                submission.assignment.title,
                submission.assignment.get_kind_display(),
                submission.get_status_display(),
                submission.score if submission.score is not None else "",
                submission.assignment.max_score,
                submission.submitted_at.isoformat(),
            ]
        )
    return response


@teacher_required
@require_GET
def gradebook(request, class_id):
    class_group = _teacher_class(request, class_id)
    members = list(class_group.memberships.all())
    assignments = list(
        class_group.assignments.select_related("lesson", "quiz", "coding_task").order_by("created_at")
    )
    submissions = AssignmentSubmission.objects.filter(assignment__in=assignments)
    by_student = {}
    for submission in submissions:
        by_student.setdefault(submission.student_uuid, {})[submission.assignment_id] = submission
    rows = []
    for member in members:
        student_submissions = by_student.get(member.student_uuid, {})
        graded = [item for item in student_submissions.values() if item.score is not None]
        total_score = sum(item.score or 0 for item in graded)
        max_total = sum(item.assignment.max_score for item in graded)
        rows.append(
            {
                "member": member,
                "cells": [
                    {
                        "assignment": assignment,
                        "submission": student_submissions.get(assignment.pk),
                    }
                    for assignment in assignments
                ],
                "graded_count": len(graded),
                "average": round(total_score * 100 / max_total) if max_total else 0,
                "completion": round(len(student_submissions) * 100 / len(assignments)) if assignments else 0,
            }
        )
    return render(
        request,
        "classrooms/gradebook.html",
        {
            "class_group": class_group,
            "assignments": assignments,
            "rows": rows,
        },
    )


@teacher_required
@require_POST
def bulk_grade(request, class_id):
    class_group = _teacher_class(request, class_id)
    submissions = AssignmentSubmission.objects.select_related("assignment").filter(
        assignment__class_group=class_group
    )
    by_id = {str(item.pk): item for item in submissions}
    updated = 0
    for key, raw_score in request.POST.items():
        if not key.startswith("score_"):
            continue
        submission = by_id.get(key.removeprefix("score_"))
        if submission is None:
            continue
        try:
            score = int(raw_score)
        except (TypeError, ValueError):
            continue
        if score < 0:
            continue
        submission.score = min(score, submission.assignment.max_score)
        submission.teacher_comment = (request.POST.get(f"comment_{submission.pk}") or "")[:4000]
        submission.status = AssignmentSubmission.Status.GRADED
        submission.graded_at = timezone.now()
        submission.save(update_fields=["score", "teacher_comment", "status", "graded_at"])
        updated += 1
    messages.success(request, f"{updated} ta baho saqlandi.")
    return redirect("classrooms:teacher_gradebook", class_id=class_group.pk)


@teacher_required
@require_http_methods(["GET", "POST"])
def attendance(request, class_id):
    class_group = _teacher_class(request, class_id)
    selected_date = request.GET.get("date") or request.POST.get("date")
    try:
        day = date.fromisoformat(selected_date) if selected_date else timezone.localdate()
    except (TypeError, ValueError):
        day = timezone.localdate()
    members = list(class_group.memberships.all())
    existing = {
        item.student_uuid: item
        for item in Attendance.objects.filter(class_group=class_group, date=day)
    }
    if request.method == "POST":
        for member in members:
            status = request.POST.get(f"status_{member.student_uuid}")
            if status not in dict(Attendance.Status.choices):
                continue
            Attendance.objects.update_or_create(
                class_group=class_group,
                student_uuid=member.student_uuid,
                date=day,
                defaults={
                    "student_username": member.student_username,
                    "status": status,
                    "note": (request.POST.get(f"note_{member.student_uuid}") or "")[:300],
                },
            )
        messages.success(request, "Davomat saqlandi.")
        return redirect(f"{reverse('classrooms:teacher_attendance', args=[class_group.pk])}?date={day.isoformat()}")
    return render(
        request,
        "classrooms/attendance.html",
        {
            "class_group": class_group,
            "members": members,
            "day": day,
            "existing": existing,
            "statuses": Attendance.Status.choices,
        },
    )


@teacher_required
@require_http_methods(["GET", "POST"])
def template_list(request):
    templates = AssignmentTemplate.objects.filter(teacher_uuid=request.user.uuid)
    form = AssignmentTemplateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        template = form.save(commit=False)
        template.teacher_uuid = request.user.uuid
        template.save()
        messages.success(request, "Shablon saqlandi.")
        return redirect("classrooms:teacher_templates")
    return render(
        request,
        "classrooms/templates.html",
        {"templates": templates, "form": form},
    )


@teacher_required
@require_POST
def template_delete(request, template_id):
    template = get_object_or_404(
        AssignmentTemplate,
        pk=template_id,
        teacher_uuid=request.user.uuid,
    )
    template.delete()
    messages.success(request, "Shablon o‘chirildi.")
    return redirect("classrooms:teacher_templates")


@login_required
@require_GET
def student_classes(request):
    memberships = (
        ClassMembership.objects.select_related("class_group")
        .filter(student_uuid=request.user.uuid, class_group__is_archived=False)
        .order_by("-joined_at")
    )
    return render(request, "classrooms/student_classes.html", {"memberships": memberships})


@login_required
@require_http_methods(["GET", "POST"])
def student_join(request):
    form = JoinClassForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        class_group = ClassGroup.objects.filter(
            invite_code__iexact=form.cleaned_data["invite_code"].strip(),
            is_archived=False,
        ).first()
        if not class_group:
            form.add_error("invite_code", "Taklif kodi topilmadi yoki sinf arxivlangan.")
        else:
            _, created = ClassMembership.objects.get_or_create(
                class_group=class_group,
                student_uuid=request.user.uuid,
                defaults={"student_username": request.user.username},
            )
            if created:
                create_notification(
                    class_group.teacher_uuid,
                    "course",
                    "Yangi o‘quvchi",
                    f"{request.user.username} {class_group.name} sinfiga qo‘shildi.",
                    f"/teacher/classes/{class_group.pk}/",
                )
                messages.success(request, "Sinfga qo‘shildingiz.")
            else:
                messages.info(request, "Siz allaqachon bu sinf a’zosisiz.")
            return redirect("classrooms:student_class_detail", class_id=class_group.pk)
    return render(request, "classrooms/student_join.html", {"form": form})


@login_required
@require_GET
def student_class_detail(request, class_id):
    membership = _student_membership(request, class_id)
    class_group = membership.class_group
    assignments = class_group.assignments.filter(is_published=True).select_related(
        "course", "lesson", "quiz", "coding_task"
    )
    submissions = {
        item.assignment_id: item
        for item in AssignmentSubmission.objects.filter(
            assignment__in=assignments, student_uuid=request.user.uuid
        )
    }
    return render(
        request,
        "classrooms/student_class_detail.html",
        {
            "class_group": class_group,
            "membership": membership,
            "assignments": assignments,
            "submissions": submissions,
            "announcements": class_group.announcements.all()[:6],
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def student_assignment(request, assignment_id):
    assignment = get_object_or_404(
        Assignment.objects.select_related("class_group"),
        pk=assignment_id,
        class_group__is_archived=False,
        is_published=True,
    )
    _student_membership(request, assignment.class_group_id)
    submission = AssignmentSubmission.objects.filter(
        assignment=assignment, student_uuid=request.user.uuid
    ).first()
    form = SubmissionForm(request.POST or None, initial={"answer_text": submission.answer_text if submission else ""})
    if request.method == "POST":
        if assignment.is_overdue:
            messages.error(request, "Topshiriq muddati tugagan.")
        elif form.is_valid():
            submission, created = AssignmentSubmission.objects.update_or_create(
                assignment=assignment,
                student_uuid=request.user.uuid,
                defaults={
                    "student_username": request.user.username,
                    "answer_text": form.cleaned_data["answer_text"],
                    "status": AssignmentSubmission.Status.SUBMITTED,
                    "score": None,
                    "teacher_comment": "",
                    "graded_at": None,
                },
            )
            create_notification(
                assignment.teacher_uuid,
                "course",
                "Yangi topshiriq javobi",
                f"{request.user.username}: {assignment.title}",
                f"/teacher/classes/assignments/{assignment.pk}/",
            )
            messages.success(request, "Javob yuborildi.")
            return redirect("classrooms:student_assignment", assignment_id=assignment.pk)
    return render(
        request,
        "classrooms/student_assignment.html",
        {"assignment": assignment, "submission": submission, "form": form},
    )
