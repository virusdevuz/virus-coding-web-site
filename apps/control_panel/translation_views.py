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
from apps.translations.content import source_language

from .course_translation_editor import (
    LANGUAGE_LABELS,
    TARGET_LANGUAGES,
    annotate_course_translation_statuses,
    build_course_translation_editor,
    normalize_target_language,
    save_course_translation_editor,
)
from .views import _panel_context, panel_required


@panel_required("translations")
@require_GET
def translation_courses(request):
    query = request.GET.get("q", "").strip()
    selected_language = normalize_target_language(request.GET.get("lang"), default="uz")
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
    page_courses = list(page.object_list)
    annotate_course_translation_statuses(page_courses, selected_language)
    from collections import Counter

    all_courses = list(
        Course.objects.only("id", "title", "subtitle", "description", "language_code")
    )
    language_summaries = []
    for code in TARGET_LANGUAGES:
        annotate_course_translation_statuses(all_courses, code)
        counts = Counter(course.translation_state for course in all_courses)
        language_summaries.append(
            {
                "code": code,
                "label": LANGUAGE_LABELS[code],
                "source": counts.get("source", 0),
                "complete": counts.get("complete", 0),
                "partial": counts.get("partial", 0),
                "missing": counts.get("missing", 0),
                "needs_translation": counts.get("partial", 0) + counts.get("missing", 0),
                "selected": code == selected_language,
            }
        )
    context = _panel_context(request)
    context.update(
        {
            "courses": page_courses,
            "page_obj": page,
            "query": query,
            "languages": [(code, LANGUAGE_LABELS[code]) for code in TARGET_LANGUAGES],
            "selected_language": selected_language,
            "selected_language_label": LANGUAGE_LABELS[selected_language],
            "language_summaries": language_summaries,
        }
    )
    return render(request, "control_panel/translation_courses.html", context)


@panel_required("translations")
@require_http_methods(["GET", "POST"])
def translation_editor(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    language_code = normalize_target_language(
        request.GET.get("lang") or request.POST.get("language"),
        default="en",
    )
    source_code = source_language(course)
    is_source_language = language_code == source_code

    if request.method == "POST" and is_source_language:
        messages.info(
            request,
            _("Bu til kursning asl tili. Tarjima uchun boshqa til tabini tanlang."),
        )
        return redirect(
            f"{reverse('control_panel:translation_editor', args=[course.pk])}?lang={language_code}"
        )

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
            "is_source_language": is_source_language,
            "source_language": source_code,
            "source_language_label": LANGUAGE_LABELS.get(source_code, source_code),
        }
    )
    return render(request, "control_panel/translation_editor.html", context)
