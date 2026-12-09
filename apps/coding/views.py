from __future__ import annotations

import json
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Count, Max, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _

from apps.lessons.services import get_or_create_progress, is_lesson_unlocked
from apps.translations.content import apply_many, apply_translations

from .executor import ExecutionError, ExecutionUnavailable
from .models import CodeSubmission, CodingTask
from .services import TaskLockedError, assert_task_unlocked, run_solution, submit_solution

logger = logging.getLogger("apps.coding.views")


def challenges_list(request):
    query = request.GET.get("q", "").strip()
    difficulty = request.GET.get("difficulty", "").strip()
    language = request.GET.get("language", "").strip()
    tasks = CodingTask.objects.filter(is_published=True, lesson__is_published=True).select_related(
        "lesson", "lesson__course"
    )
    if query:
        tasks = tasks.filter(Q(title__icontains=query) | Q(description__icontains=query))
    if difficulty in dict(CodingTask.Difficulty.choices):
        tasks = tasks.filter(difficulty=difficulty)
    if language in dict(CodingTask.Language.choices):
        tasks = tasks.filter(language=language)
    tasks = tasks.order_by("difficulty", "lesson__course__order", "lesson__order", "order")
    solved = set()
    if request.user.is_authenticated:
        solved = set(
            CodeSubmission.objects.filter(
                user_uuid=request.user.uuid,
                status=CodeSubmission.Status.PASSED,
                task__in=tasks,
            ).values_list("task_id", flat=True)
        )
    from django.core.paginator import Paginator

    paginator = Paginator(tasks, 18)
    page = paginator.get_page(request.GET.get("page"))
    apply_many(list(page.object_list), ["title", "description", "hints"], request.LANGUAGE_CODE)
    for task in page.object_list:
        apply_translations(task.lesson, ["title", "summary"], request.LANGUAGE_CODE)
        apply_translations(task.lesson.course, ["title", "subtitle", "description"], request.LANGUAGE_CODE)
    return render(
        request,
        "coding/challenges.html",
        {
            "tasks": page.object_list,
            "page_obj": page,
            "solved": solved,
            "query": query,
            "selected_difficulty": difficulty,
            "selected_language": language,
            "difficulties": CodingTask.Difficulty.choices,
            "languages": CodingTask.Language.choices,
        },
    )


@login_required
@require_GET
def editor(request, task_id=None):
    task = None
    if task_id:
        task = (
            CodingTask.objects.filter(pk=task_id, is_published=True)
            .select_related("lesson", "lesson__course")
            .first()
        )
        if not task:
            raise Http404("Vazifa topilmadi.")
        try:
            assert_task_unlocked(request.user.uuid, task)
        except TaskLockedError as exc:
            messages.warning(request, _(str(exc)))
            return redirect("quizzes:take", course_slug=task.lesson.course.slug, lesson_slug=task.lesson.slug)
    progress = get_or_create_progress(request.user.uuid, task.lesson) if task else None
    if task:
        apply_translations(task, ["title", "description", "hints"], request.LANGUAGE_CODE)
        apply_translations(task.lesson, ["title", "summary"], request.LANGUAGE_CODE)
        apply_translations(task.lesson.course, ["title", "subtitle", "description"], request.LANGUAGE_CODE)
    visible_tests = task.test_cases.filter(is_hidden=False).order_by("order") if task else []
    latest_submission = (
        CodeSubmission.objects.filter(user_uuid=request.user.uuid, task=task).order_by("-created_at").first()
        if task
        else None
    )
    solved = bool(latest_submission and latest_submission.status == CodeSubmission.Status.PASSED)
    starters = {
        "javascript": 'const message = "Salom, Virus-Coding!";\nconsole.log(message);\n',
        "python": 'print("Salom, Virus-Coding!")\n',
        "sql": "SELECT 1 AS natija;\n",
        "html": '<section class="card">\n  <h1>Salom, Virus-Coding!</h1>\n  <p>HTML preview shu yerda ko‘rinadi.</p>\n</section>\n<style>\n  body { font-family: system-ui; background: #050816; color: #f8fafc; padding: 2rem; }\n  .card { background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.15); border-radius: 18px; padding: 2rem; }\n</style>\n',
        "css": '<main class="preview">\n  <h1>CSS playground</h1>\n  <button>Boshlash</button>\n</main>\n<style>\n  body { font-family: system-ui; background: #eef2ff; padding: 2rem; }\n  .preview { background: white; border-radius: 20px; padding: 2rem; box-shadow: 0 20px 60px rgba(15,23,42,.15); }\n  h1 { color: #0b1020; }\n  button { background: #8b5cf6; color: white; border: 0; border-radius: 10px; padding: .8rem 1.2rem; }\n</style>\n',
    }
    initial_language = task.language if task else "javascript"
    editor_config = {
        "mode": "task" if task else "playground",
        "taskId": str(task.pk) if task else None,
        "language": initial_language,
        "starter": task.starter_code if task else starters.get(initial_language, ""),
        "starters": starters,
        "runUrl": reverse("coding:api_run"),
        "submitUrl": reverse("coding:api_submit"),
        "backUrl": reverse("lessons:tasks", args=[task.lesson.course.slug, task.lesson.slug])
        if task
        else reverse("coding:playground"),
        "successTitle": _("Vazifa yakunlandi!"),
        "successMessage": _("Barcha testlar o‘tdi. Orqaga qaytilmoqda…"),
        "solved": solved,
        "sqlFixture": task.fixture_sql
        if task and task.language == "sql" else "",
        "browserTests": [
            {
                "name": test.name,
                "input": test.input_data,
                "expected": test.expected_output,
                "matchType": test.match_type,
            }
            for test in visible_tests[:3]
            if len(test.input_data.encode("utf-8")) <= 8000
            and len(test.expected_output) < 20000
        ] if task and task.language in {"python", "javascript", "sql"} else [],
        "languages": [value for value, _label in CodingTask.Language.choices],
    }
    return render(
        request,
        "coding/editor.html",
        {
            "task": task,
            "lesson": task.lesson if task else None,
            "course": task.lesson.course if task else None,
            "visible_tests": visible_tests,
            "latest_submission": latest_submission,
            "solved": solved,
            "progress": progress,
            "languages": CodingTask.Language.choices,
            "test_count": task.test_cases.count() if task else 0,
            "editor_config": editor_config,
        },
    )


def _api_user(request):
    if not request.user.is_authenticated:
        return None
    return request.user


def _rate_ok(user_uuid):
    key = f"code-run:{user_uuid}"
    try:
        cache.add(key, 0, timeout=60)
        current = cache.incr(key)
        return current <= settings.CODE_EXECUTION_RATE_LIMIT
    except Exception:  # noqa: BLE001
        return False


def _json_payload(request):
    if request.content_type == "application/json":
        try:
            return json.loads(request.body or b"{}")
        except (ValueError, TypeError):
            return {}
    return request.POST


@require_POST
def api_run(request):
    user = _api_user(request)
    if not user:
        return JsonResponse({"ok": False, "error": "Tizimga kiring."}, status=401)
    if not _rate_ok(user.uuid):
        return JsonResponse({"ok": False, "error": "Juda ko‘p urinish. Bir daqiqadan keyin qayta urinib ko‘ring."}, status=429)
    payload = _json_payload(request)
    code = str(payload.get("code", ""))
    task_id = payload.get("task_id")
    language = str(payload.get("language", "python"))
    input_data = str(payload.get("input", ""))[:8000]
    try:
        if task_id:
            task = get_object_or_404(CodingTask, pk=task_id, is_published=True)
            assert_task_unlocked(user.uuid, task)
            result = run_solution(task, code)
        else:
            if language not in {"python", "javascript", "sql"}:
                return JsonResponse({"ok": False, "error": "Bu tilda server bajarishi mavjud emas. HTML/CSS uchun previewdan foydalaning."}, status=400)
            from .executor import execute_raw

            raw = execute_raw(language, code, stdin_data=input_data)
            result = {
                "stdout": raw.stdout,
                "stderr": raw.stderr,
                "exit_code": raw.exit_code,
                "timed_out": raw.timed_out,
                "memory_kb": raw.memory_kb,
                "duration_ms": raw.duration_ms,
                "visible_test_passed": None,
                "output_limit_exceeded": raw.output_limit_exceeded,
            }
        return JsonResponse({"ok": True, "result": result})
    except TaskLockedError as exc:
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=403)
    except ExecutionUnavailable as exc:
        logger.error("Code execution unavailable: %s", type(exc).__name__)
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=503)
    except (ExecutionError, ValueError) as exc:
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=400)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Playground/run failed: %s", type(exc).__name__)
        return JsonResponse({"ok": False, "error": "Kodni bajarishda ichki xatolik yuz berdi."}, status=500)


@require_POST
def api_submit(request):
    user = _api_user(request)
    if not user:
        return JsonResponse({"ok": False, "error": "Tizimga kiring."}, status=401)
    if not _rate_ok(user.uuid):
        return JsonResponse({"ok": False, "error": "Juda ko‘p urinish. Bir daqiqadan keyin qayta urinib ko‘ring."}, status=429)
    payload = _json_payload(request)
    task_id = payload.get("task_id")
    code = str(payload.get("code", ""))
    task = CodingTask.objects.filter(pk=task_id, is_published=True).first()
    if not task:
        return JsonResponse({"ok": False, "error": "Vazifa topilmadi."}, status=404)
    try:
        submission = submit_solution(user.uuid, task, code, request.META.get("REMOTE_ADDR"))
        return JsonResponse(
            {
                "ok": True,
                "submission": {
                    "id": str(submission.pk),
                    "status": submission.status,
                    "passed": submission.passed_count,
                    "total": submission.total_count,
                    "results": submission.test_results,
                    "stdout": submission.stdout,
                    "stderr": submission.stderr,
                    "execution_time_ms": submission.execution_time_ms,
                    "memory_kb": submission.memory_kb,
                    "next_url": reverse(
                        "lessons:tasks",
                        args=[task.lesson.course.slug, task.lesson.slug],
                    )
                    if submission.status == CodeSubmission.Status.PASSED
                    else "",
                },
            }
        )
    except TaskLockedError as exc:
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=403)
    except ExecutionUnavailable as exc:
        logger.error("Code execution unavailable: %s", type(exc).__name__)
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=503)
    except ExecutionError as exc:
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=400)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Submission failed: %s", type(exc).__name__)
        return JsonResponse({"ok": False, "error": "Yuborishda ichki xatolik yuz berdi."}, status=500)
