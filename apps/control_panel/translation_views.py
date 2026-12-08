from __future__ import annotations

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods

from apps.core.models import AuditLog
from apps.core.services import audit
from apps.courses.models import Course

from .course_translation_editor import (
    LANGUAGE_LABELS,
    TARGET_LANGUAGES,
    build_course_translation_editor,
    save_course_translation_editor,
)
from .views import _panel_context, panel_required


@panel_required("translations")
@require_GET
def translation_courses(request):
    query = request.GET.get("q", "").strip()
    courses = Course.objects.prefetch_related("lessons").order_by("order", "title")
    if query:
        courses = courses.filter(
            Q(title__icontains=query)
            | Q(slug__icontains=query)
            | Q(subtitle__icontains=query)
            | Q(description__icontains=query)
        )
    paginator = Paginator(courses, 20)
    page = paginator.get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update(
        {
            "courses": page.object_list,
            "page_obj": page,
            "query": query,
            "languages": [(code, LANGUAGE_LABELS[code]) for code in TARGET_LANGUAGES],
        }
    )
    return render(request, "control_panel/translation_courses.html", context)


@panel_required("translations")
@require_http_methods(["GET", "POST"])
def translation_editor(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    language_code = request.GET.get("lang") or request.POST.get("language") or "en"
    if language_code not in TARGET_LANGUAGES:
        language_code = "en"

    editor = build_course_translation_editor(course, language_code)
    if request.method == "POST":
        saved = save_course_translation_editor(course, language_code, editor, request.POST)
        audit(
            request,
            AuditLog.Action.UPDATE,
            target_type="course_translation",
            target_uuid=course.pk,
            description=f"{course.title} [{language_code}]",
        )
        messages.success(
            request,
            _("Tarjimalar saqlandi: %(count)s ta maydon.") % {"count": saved},
        )
        return redirect(
            f"{reverse('control_panel:translation_editor', args=[course.pk])}?lang={language_code}"
        )

    context = _panel_context(request)
    context.update(editor)
    context.update(
        {
            "languages": [(code, LANGUAGE_LABELS[code]) for code in TARGET_LANGUAGES],
        }
    )
    return render(request, "control_panel/translation_editor.html", context)
