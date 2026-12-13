from __future__ import annotations

import uuid
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import Report, ReportEvent

SITE_REPORT_UUID = uuid.UUID("00000000-0000-0000-0000-000000000001")
REPORT_DUPLICATE_WINDOW = timedelta(hours=24)
REPORT_RATE_LIMIT = 10
REPORT_RATE_WINDOW_SECONDS = 3600


class ReportError(Exception):
    pass


def record_report_event(report: Report, action: str, *, actor=None, note: str = "") -> ReportEvent:
    return ReportEvent.objects.create(
        report=report,
        actor_uuid=getattr(actor, "uuid", None),
        actor_username=getattr(actor, "username", "") or "",
        action=action,
        note=(note or "")[:2000],
    )


def create_report(
    *,
    reporter,
    target_type: str,
    target_uuid,
    reason: str,
    details: str = "",
    severity: str | None = None,
) -> Report:
    if target_type not in dict(Report.TargetType.choices):
        raise ReportError("Report turi noto‘g‘ri.")
    if reason not in dict(Report.Reason.choices):
        raise ReportError("Report sababi noto‘g‘ri.")
    if not getattr(reporter, "is_authenticated", False):
        raise ReportError("Report yuborish uchun tizimga kiring.")

    rate_key = f"report-rate:{reporter.uuid}"
    try:
        attempts = int(cache.get(rate_key) or 0)
        if attempts >= REPORT_RATE_LIMIT:
            raise ReportError("Juda ko‘p report yuborildi. Bir soatdan keyin qayta urinib ko‘ring.")
        cache.set(rate_key, attempts + 1, timeout=REPORT_RATE_WINDOW_SECONDS)
    except ReportError:
        raise
    except Exception:  # noqa: BLE001
        pass

    if Report.objects.filter(
        reporter_uuid=reporter.uuid,
        target_type=target_type,
        target_uuid=target_uuid,
        reason=reason,
        status__in=[Report.Status.PENDING, Report.Status.REVIEWED],
        created_at__gte=timezone.now() - REPORT_DUPLICATE_WINDOW,
    ).exists():
        raise ReportError("Bu obyekt bo‘yicha shu sabab bilan report allaqachon yuborilgan.")

    report = Report.objects.create(
        reporter_uuid=reporter.uuid,
        reporter_username=reporter.username,
        target_type=target_type,
        target_uuid=target_uuid,
        reason=reason,
        severity=severity or Report.severity_for_reason(reason),
        details=(details or "")[:2000],
    )
    record_report_event(report, ReportEvent.Action.CREATED, actor=reporter, note="Report yaratildi")
    return report


def assign_report(report: Report, actor, assignee) -> Report:
    report.assigned_to_uuid = getattr(assignee, "uuid", None)
    report.assigned_to_username = getattr(assignee, "username", "") or ""
    report.save(update_fields=["assigned_to_uuid", "assigned_to_username", "updated_at"])
    record_report_event(
        report,
        ReportEvent.Action.ASSIGNED,
        actor=actor,
        note=f"Biriktirildi: {report.assigned_to_username or '—'}",
    )
    if report.assigned_to_uuid and actor.uuid != report.assigned_to_uuid:
        try:
            from apps.notifications.services import create_notification

            create_notification(
                report.assigned_to_uuid,
                "announcement",
                "Yangi report biriktirildi",
                f"{report.get_reason_display()} report sizga biriktirildi.",
                "/control-panel/reports/?assigned=mine",
            )
        except Exception:  # noqa: BLE001
            pass
    return report
