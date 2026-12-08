from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from .models import Notification
from .services import mark_all_read


@login_required
@require_GET
def notification_list(request):
    filter_by = request.GET.get("filter", "all")
    notifications = Notification.objects.filter(recipient_uuid=request.user.uuid)
    if filter_by == "unread":
        notifications = notifications.filter(is_read=False)
    paginator = Paginator(notifications, 25)
    page = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "notifications/list.html",
        {"page_obj": page, "notifications": page.object_list, "filter_by": filter_by},
    )


@login_required
@require_POST
def mark_read(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, recipient_uuid=request.user.uuid)
    notification.mark_read()
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "unread": Notification.objects.filter(recipient_uuid=request.user.uuid, is_read=False).count()})
    return redirect(request.POST.get("next") or reverse("notifications:list"))


@login_required
@require_POST
def mark_all(request):
    count = mark_all_read(request.user.uuid)
    messages.success(
        request,
        _("%(count)s ta bildirishnoma o‘qilgan deb belgilandi.") % {"count": count},
    )
    return redirect(request.POST.get("next") or reverse("notifications:list"))


@login_required
@require_GET
def open_notification(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, recipient_uuid=request.user.uuid)
    notification.mark_read()
    target = notification.url or reverse("notifications:list")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("notifications:list")
    return redirect(target)


@login_required
@require_GET
def unread_api(request):
    return JsonResponse(
        {"unread": Notification.objects.filter(recipient_uuid=request.user.uuid, is_read=False).count()}
    )
