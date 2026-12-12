from __future__ import annotations

import logging
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _

from apps.core.models import Report
from apps.core.reports import ReportError, create_report
from apps.notifications.services import create_notification

from .forms import AnswerForm, AskQuestionForm
from .models import QuestionAnswer, QuestionPost, Vote

logger = logging.getLogger("apps.community.views")


@require_GET
def question_list(request):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    status = request.GET.get("status", "").strip()
    sort = request.GET.get("sort", "newest")
    questions = QuestionPost.objects.all()
    if query:
        questions = questions.filter(Q(title__icontains=query) | Q(body__icontains=query))
    if category in dict(QuestionPost.Category.choices):
        questions = questions.filter(category=category)
    if status == "solved":
        questions = questions.filter(is_solved=True)
    elif status == "unsolved":
        questions = questions.filter(is_solved=False)
    if sort == "votes":
        questions = questions.order_by("-is_pinned", "-vote_count", "-created_at")
    elif sort == "answers":
        questions = questions.order_by("-is_pinned", "-answer_count", "-created_at")
    else:
        questions = questions.order_by("-is_pinned", "-created_at")
    paginator = Paginator(questions, 15)
    page = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "community/list.html",
        {
            "questions": page.object_list,
            "page_obj": page,
            "query": query,
            "selected_category": category,
            "status": status,
            "sort": sort,
            "categories": QuestionPost.Category.choices,
        },
    )


@require_GET
def question_detail(request, slug):
    question = QuestionPost.objects.filter(slug=slug).first()
    if not question:
        raise Http404("Savol topilmadi.")
    QuestionPost.objects.filter(pk=question.pk).update(view_count=F("view_count") + 1)
    question.view_count += 1
    answers = list(question.answers.all())
    my_votes = {}
    if request.user.is_authenticated:
        votes = Vote.objects.filter(
            user_uuid=request.user.uuid,
            target_type__in=[Vote.TargetType.QUESTION, Vote.TargetType.ANSWER],
            target_uuid__in=[question.pk] + [answer.pk for answer in answers],
        )
        my_votes = {vote.target_uuid: vote.value for vote in votes}
    related = (
        QuestionPost.objects.filter(category=question.category)
        .exclude(pk=question.pk)
        .order_by("-vote_count", "-created_at")[:5]
    )
    return render(
        request,
        "community/detail.html",
        {
            "question": question,
            "answers": answers,
            "answer_form": AnswerForm(),
            "my_votes": my_votes,
            "related": related,
        },
    )


@login_required
@require_POST
def ask_question(request):
    key = f"qa-ask:{request.user.uuid}"
    try:
        count = int(cache.get(key, 0))
        if count >= 5:
            messages.error(request, _("Kuniga 5 tadan ko‘p savol bera olmaysiz."))
            return redirect("community:list")
    except Exception:  # noqa: BLE001
        pass
    form = AskQuestionForm(request.POST)
    if not form.is_valid():
        return render(request, "community/ask.html", {"form": form}, status=400)
    question = QuestionPost.objects.create(
        author_uuid=request.user.uuid,
        author_username=request.user.username,
        title=form.cleaned_data["title"],
        body=form.cleaned_data["body"],
        category=form.cleaned_data["category"],
        tags=form.cleaned_data["tags"],
    )
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=86400)
    except Exception:  # noqa: BLE001
        pass
    messages.success(request, _("Savolingiz joylandi. Hamjamiyat tez orada javob beradi."))
    return redirect("community:detail", slug=question.slug)


@require_GET
def ask_page(request):
    if not request.user.is_authenticated:
        messages.info(request, _("Savol berish uchun tizimga kiring."))
        return redirect(f"/auth/login/?next={request.path}")
    return render(request, "community/ask.html", {"form": AskQuestionForm()})


@login_required
@require_POST
def add_answer(request, slug):
    question = get_object_or_404(QuestionPost, slug=slug)
    if question.is_locked:
        messages.error(request, _("Bu savol yopilgan."))
        return redirect("community:detail", slug=slug)
    form = AnswerForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Javobni tekshirib qayta yuboring."))
        return render(
            request,
            "community/detail.html",
            {
                "question": question,
                "answers": list(question.answers.all()),
                "answer_form": form,
                "my_votes": {},
                "related": [],
            },
            status=400,
        )
    answer = QuestionAnswer.objects.create(
        question=question,
        author_uuid=request.user.uuid,
        author_username=request.user.username,
        body=form.cleaned_data["body"],
    )
    QuestionPost.objects.filter(pk=question.pk).update(answer_count=F("answer_count") + 1)
    if question.author_uuid != request.user.uuid:
        create_notification(
            question.author_uuid,
            "answer",
            "Savolingizga javob keldi",
            f"{request.user.username}: {question.title}",
            f"/community/questions/{question.slug}/",
        )
    messages.success(request, _("Javobingiz qo‘shildi."))
    return redirect("community:detail", slug=question.slug)


@login_required
@require_POST
def vote(request):
    target_type = request.POST.get("target_type", "")
    target_id = request.POST.get("target_id", "")
    raw_value = request.POST.get("value", "1")
    try:
        value = 1 if int(raw_value) > 0 else -1
        target_uuid = uuid.UUID(str(target_id))
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Noto‘g‘ri ovoz."}, status=400)
    if target_type == Vote.TargetType.QUESTION:
        target = QuestionPost.objects.filter(pk=target_uuid).first()
    elif target_type == Vote.TargetType.ANSWER:
        target = QuestionAnswer.objects.filter(pk=target_uuid).first()
    else:
        return JsonResponse({"ok": False, "error": "Noto‘g‘ri obyekt."}, status=400)
    if not target:
        return JsonResponse({"ok": False, "error": "Obyekt topilmadi."}, status=404)
    if target.author_uuid == request.user.uuid:
        return JsonResponse({"ok": False, "error": "O‘z postingizga ovoz bera olmaysiz."}, status=400)
    with transaction.atomic(using="default"):
        existing = Vote.objects.select_for_update().filter(
            user_uuid=request.user.uuid, target_type=target_type, target_uuid=target_uuid
        ).first()
        if existing:
            if existing.value == value:
                existing.delete()
                delta = -value
                current = 0
            else:
                delta = value - existing.value
                existing.value = value
                existing.save(update_fields=["value"])
                current = value
        else:
            Vote.objects.create(
                user_uuid=request.user.uuid,
                target_type=target_type,
                target_uuid=target_uuid,
                value=value,
            )
            delta = value
            current = value
        model = QuestionPost if target_type == Vote.TargetType.QUESTION else QuestionAnswer
        model.objects.filter(pk=target_uuid).update(vote_count=F("vote_count") + delta)
        target.refresh_from_db(fields=["vote_count"])
    return JsonResponse({"ok": True, "count": target.vote_count, "my_vote": current})


@login_required
@require_POST
def accept_answer(request, question_slug, answer_id):
    question = get_object_or_404(QuestionPost, slug=question_slug)
    answer = get_object_or_404(QuestionAnswer, pk=answer_id, question=question)
    if question.author_uuid != request.user.uuid:
        messages.error(request, _("Faqat savol egasi javobni tanlay oladi."))
        return redirect("community:detail", slug=question_slug)
    with transaction.atomic(using="default"):
        QuestionAnswer.objects.filter(question=question, is_accepted=True).update(is_accepted=False)
        answer.is_accepted = True
        answer.save(update_fields=["is_accepted", "updated_at"])
        question.accepted_answer = answer
        question.is_solved = True
        question.save(update_fields=["accepted_answer", "is_solved", "updated_at"])
    if answer.author_uuid != request.user.uuid:
        create_notification(
            answer.author_uuid,
            "answer",
            "Javobingiz qabul qilindi",
            f"{question.title} savolida javobingiz tanlandi.",
            f"/community/questions/{question.slug}/",
        )
    messages.success(request, _("Javob qabul qilindi."))
    return redirect("community:detail", slug=question_slug)


@login_required
@require_POST
def report_content(request):
    target_type = request.POST.get("target_type", "")
    target_id = request.POST.get("target_id", "")
    reason = request.POST.get("reason", Report.Reason.OTHER)
    if target_type not in dict(Report.TargetType.choices) or reason not in dict(Report.Reason.choices):
        messages.error(request, _("Report ma’lumotlari noto‘g‘ri."))
        return redirect("community:list")
    try:
        target_uuid = uuid.UUID(target_id)
    except (ValueError, TypeError):
        messages.error(request, _("Obyekt topilmadi."))
        return redirect("community:list")
    try:
        create_report(
            reporter=request.user,
            target_type=target_type,
            target_uuid=target_uuid,
            reason=reason,
            details=(request.POST.get("details") or "")[:2000],
        )
    except ReportError as exc:
        messages.error(request, _(str(exc)))
        return redirect("community:list")
    messages.success(request, _("Xabar moderatsiyaga yuborildi."))
    next_url = request.POST.get("next") or ""
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = reverse("community:list")
    return redirect(next_url)
