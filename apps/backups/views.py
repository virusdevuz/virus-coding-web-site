from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.control_panel.views import _panel_context, panel_required
from apps.core.models import AuditLog
from apps.core.services import audit

from .models import BackupRun
from .services import _plan
from .tasks import run_platform_backup


@panel_required("backups")
@require_GET
def backup_list(request):
    page = Paginator(BackupRun.objects.all(), 25).get_page(request.GET.get("page"))
    context = _panel_context(request)
    context.update(
        {
            "runs": page.object_list,
            "page_obj": page,
            "last_run": BackupRun.objects.order_by("-started_at").first(),
            "plan": _plan(),
            "daily_retention": settings.BACKUP_DAILY_RETENTION,
            "weekly_retention": settings.BACKUP_WEEKLY_RETENTION,
            "monthly_retention": settings.BACKUP_MONTHLY_RETENTION,
        }
    )
    return render(request, "control_panel/backups.html", context)


@panel_required("backups")
@require_POST
def trigger_backup(request):
    try:
        run_platform_backup.delay("manual", request.user.uuid)
    except Exception as exc:  # noqa: BLE001
        messages.error(request, f"Backup taskini navbatga qo‘yish imkonsiz: {type(exc).__name__}.")
    else:
        audit(
            request,
            AuditLog.Action.CREATE,
            target_type="backup",
            description="Manual backup queued",
        )
        messages.success(request, "Backup navbatga qo‘yildi.")
    return redirect("control_panel:backups")
