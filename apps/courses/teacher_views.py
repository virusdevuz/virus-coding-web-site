from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods
from django.utils.translation import gettext as _

from .forms import CourseSubmissionForm
from .models import CourseSubmission
from .teacher_services import SubmissionError, create_submission, update_submission


def _teacher_required(view):
    @login_required
    @require_GET
    def wrapper(request, *args, **kwargs):
        if not request.user.is_teacher:
            raise Http404
        return view(request, *args, **kwargs)

    return wrapper


def _empty_payload() -> str:
    return json.dumps(
        {
            "topics": [
                {
                    "title": "",
                    "content": "",
                    "questions": [
                        {"text": "", "options": ["", "", "", ""], "correct": 0, "explanation": ""}
                        for _slot in range(3)
                    ],
                }
            ]
        },
        ensure_ascii=False,
    )


@login_required
@require_GET
def dashboard(request):
    if not request.user.is_teacher:
        raise Http404
    submissions = CourseSubmission.objects.filter(teacher_uuid=request.user.uuid)
    return render(request, "teacher/dashboard.html", {"submissions": submissions})


@login_required
@require_http_methods(["GET", "POST"])
def course_create(request):
    if not request.user.is_teacher:
        raise Http404
    payload = _empty_payload()
    if request.method == "POST":
        form = CourseSubmissionForm(request.POST)
        payload = request.POST.get("payload") or payload
        if form.is_valid():
            try:
                submission = create_submission(
                    request.user,
                    title=form.cleaned_data["title"],
                    goal=form.cleaned_data["goal"],
                    total_hours=form.cleaned_data["total_hours"],
                    language_code=form.cleaned_data["language_code"],
                    category=form.cleaned_data["category"],
                    level=form.cleaned_data["level"],
                    payload=payload,
                )
                messages.success(request, _("Kursingiz admin tekshiruviga yuborildi."))
                return redirect("teacher:dashboard")
            except SubmissionError as exc:
                form.add_error(None, _(str(exc)))
    else:
        form = CourseSubmissionForm()
    return render(
        request,
        "teacher/course_form.html",
        {
            "form": form,
            "payload_json": payload,
            "editing": False,
            "submission": None,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def course_edit(request, submission_id):
    if not request.user.is_teacher:
        raise Http404
    submission = get_object_or_404(
        CourseSubmission, pk=submission_id, teacher_uuid=request.user.uuid
    )
    if submission.status == CourseSubmission.Status.APPROVED:
        messages.info(request, _("Tasdiqlangan kursni o‘zgartirish admin panelidan amalga oshiriladi."))
        return redirect("teacher:dashboard")
    payload = json.dumps(submission.payload, ensure_ascii=False)
    if request.method == "POST":
        form = CourseSubmissionForm(request.POST)
        payload = request.POST.get("payload") or payload
        if form.is_valid():
            try:
                update_submission(
                    submission,
                    title=form.cleaned_data["title"],
                    goal=form.cleaned_data["goal"],
                    total_hours=form.cleaned_data["total_hours"],
                    language_code=form.cleaned_data["language_code"],
                    category=form.cleaned_data["category"],
                    level=form.cleaned_data["level"],
                    payload=payload,
                )
                messages.success(request, _("Kursingiz qayta ko‘rikka yuborildi."))
                return redirect("teacher:dashboard")
            except SubmissionError as exc:
                form.add_error(None, _(str(exc)))
    else:
        form = CourseSubmissionForm(
            initial={
                "title": submission.title,
                "goal": submission.goal,
                "total_hours": submission.total_hours,
                "language_code": submission.language_code,
                "category": submission.category,
                "level": submission.level,
            }
        )
    return render(
        request,
        "teacher/course_form.html",
        {
            "form": form,
            "payload_json": payload,
            "editing": True,
            "submission": submission,
        },
    )
