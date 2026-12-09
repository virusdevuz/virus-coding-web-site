from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction

from apps.gamification.models import XPTransaction
from apps.gamification.services import award_xp, record_activity
from apps.lessons.services import get_or_create_progress, is_lesson_unlocked, update_coding_progress
from apps.notifications.services import create_notification

from .executor import ExecutionError, run_against_tests
from .models import CodeSubmission, CodingTask

logger = logging.getLogger("apps.coding.services")


class TaskLockedError(Exception):
    pass


def assert_task_unlocked(user_uuid, task: CodingTask) -> None:
    if not task.is_published:
        raise TaskLockedError("Bu vazifa mavjud emas.")
    if not is_lesson_unlocked(user_uuid, task.lesson):
        raise TaskLockedError("Avval oldingi darsni yakunlang.")
    progress = get_or_create_progress(user_uuid, task.lesson)
    if not progress.quiz_passed:
        raise TaskLockedError("Coding vazifalar testdan o‘tgandan keyin ochiladi.")


def _xp_reason(task: CodingTask) -> str:
    return {
        CodingTask.Difficulty.EASY: XPTransaction.Reason.CODING_EASY,
        CodingTask.Difficulty.MEDIUM: XPTransaction.Reason.CODING_MEDIUM,
        CodingTask.Difficulty.HARD: XPTransaction.Reason.CODING_HARD,
    }[task.difficulty]


def submit_solution(user_uuid, task: CodingTask, code: str, ip_address=None) -> CodeSubmission:
    assert_task_unlocked(user_uuid, task)
    if not code.strip():
        raise ExecutionError("Kod bo‘sh bo‘lishi mumkin emas.")
    result = run_against_tests(task, code)
    submission = CodeSubmission.objects.create(
        user_uuid=user_uuid,
        task=task,
        code=code,
        language=task.language,
        status=result["status"],
        passed_count=result["passed_count"],
        total_count=result["total_count"],
        test_results=result["results"],
        stdout=result["stdout"],
        stderr=result["stderr"],
        execution_time_ms=result["duration_ms"],
        memory_kb=result["memory_kb"],
        ip_address=ip_address,
    )
    if result["status"] == CodeSubmission.Status.PASSED:
        with transaction.atomic(using="default"):
            award = award_xp(
                user_uuid,
                task.xp_reward,
                _xp_reason(task),
                task.pk,
                f"Coding vazifa: {task.title}",
                {"difficulty": task.difficulty, "language": task.language},
            )
            if award.awarded:
                record_activity(user_uuid, tasks=1)
                create_notification(
                    user_uuid,
                    "coding",
                    "Coding vazifa bajarildi",
                    f"{task.title}: barcha testlar muvaffaqiyatli o‘tdi.",
                    f"/editor/{task.pk}/",
                    {"task": str(task.pk)},
                )
        update_coding_progress(user_uuid, task.lesson)
    return submission


def run_solution(task: CodingTask, code: str) -> dict:
    """Run only against the first visible test; never expose hidden expectations."""
    if not code.strip():
        raise ExecutionError("Kod bo‘sh bo‘lishi mumkin emas.")
    visible = task.test_cases.filter(is_hidden=False).order_by("order").first()
    from .executor import _matches, execute_raw

    raw = execute_raw(
        task.language,
        code,
        stdin_data=visible.input_data if visible and task.language != CodingTask.Language.SQL else "",
        fixture_sql=visible.input_data if visible and task.language == CodingTask.Language.SQL else task.fixture_sql,
        timeout=task.time_limit_seconds,
        memory_mb=task.memory_limit_mb,
    )
    matched = None
    if visible and not raw.timed_out and raw.exit_code == 0:
        matched = _matches(visible.expected_output, raw.stdout, visible.match_type)
    return {
        "stdout": raw.stdout[: settings.CODE_EXECUTION_MAX_OUTPUT],
        "stderr": raw.stderr[: settings.CODE_EXECUTION_MAX_OUTPUT],
        "exit_code": raw.exit_code,
        "timed_out": raw.timed_out,
        "memory_kb": raw.memory_kb,
        "duration_ms": raw.duration_ms,
        "visible_test_passed": matched,
        "output_limit_exceeded": raw.output_limit_exceeded,
    }
