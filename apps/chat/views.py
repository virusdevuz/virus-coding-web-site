from __future__ import annotations

import logging

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _

from apps.core.models import Report
from apps.core.reports import ReportError, create_report
from apps.core.services import sanitize_plain_text

from .models import (
    BlockedUser,
    ChatMembership,
    ChatRoom,
    Message,
    MessageAttachment,
    MessageReaction,
    MessageRequest,
)
from .services import (
    ChatError,
    block_user,
    broadcast_room_event,
    can_access_room,
    can_post,
    delete_message,
    edit_message,
    ensure_global_rooms,
    is_blocked,
    mark_read,
    message_payload,
    respond_message_request,
    room_for_slug,
    send_attachment_message,
    send_message,
    send_message_request,
    toggle_reaction,
    unblock_user,
)

logger = logging.getLogger("apps.chat.views")
User = get_user_model()


def _get_room_or_404(room_uuid):
    from .models import ChatRoom

    room = ChatRoom.objects.filter(pk=room_uuid, is_active=True).first()
    if not room:
        raise Http404("Kanal topilmadi.")
    return room


def _can_access(user, room):
    if not can_access_room(user, room):
        raise Http404
    return True


@login_required
def chat_index(request):
    ensure_global_rooms()
    public_rooms = list(ChatRoom.objects.filter(kind=ChatRoom.Kind.CHANNEL, is_active=True).order_by("order"))
    memberships = {
        row.room_id: row
        for row in ChatMembership.objects.filter(user_uuid=request.user.uuid).select_related("room")
    }
    private_rooms = list(
        ChatRoom.objects.filter(kind=ChatRoom.Kind.PRIVATE, memberships__user_uuid=request.user.uuid, is_active=True)
        .distinct()
        .order_by("-last_message_at")
    )
    for room in public_rooms + private_rooms:
        room.last_message_obj = room.messages.filter(is_deleted=False).order_by("-created_at").first()
        membership = memberships.get(room.pk)
        if membership:
            room.unread_count = room.messages.filter(created_at__gt=membership.last_read_at, is_deleted=False).count()
        else:
            room.unread_count = 0
    incoming_requests = MessageRequest.objects.filter(
        to_user_uuid=request.user.uuid, status=MessageRequest.Status.PENDING
    ).count()
    outgoing_requests = MessageRequest.objects.filter(
        from_user_uuid=request.user.uuid, status=MessageRequest.Status.PENDING
    ).count()
    return render(
        request,
        "chat/index.html",
        {
            "public_rooms": public_rooms,
            "private_rooms": private_rooms,
            "incoming_requests": incoming_requests,
            "outgoing_requests": outgoing_requests,
        },
    )


@login_required
@require_GET
def room_detail(request, room_uuid):
    room = _get_room_or_404(room_uuid)
    _can_access(request.user, room)
    membership, _created = ChatMembership.objects.get_or_create(room=room, user_uuid=request.user.uuid)
    if membership.muted_until and membership.muted_until <= timezone.now():
        membership.muted_until = None
        membership.mute_reason = ""
        membership.save(update_fields=["muted_until", "mute_reason", "updated_at"])
    query = request.GET.get("q", "").strip()
    messages_qs = room.messages.select_related("reply_to").prefetch_related("reactions", "attachments")
    if query:
        messages_qs = messages_qs.filter(content__icontains=query, is_deleted=False).order_by("-created_at")[:80]
        messages_qs = reversed(list(messages_qs))
    else:
        messages_qs = list(messages_qs.order_by("-created_at")[:80])[::-1]
    chat_messages = list(messages_qs)
    for item in chat_messages:
        counts = {}
        mine = set()
        for reaction in item.reactions.all():
            counts[reaction.emoji] = counts.get(reaction.emoji, 0) + 1
            if reaction.user_uuid == request.user.uuid:
                mine.add(reaction.emoji)
        item.reaction_summary = counts
        item.my_reactions = mine
        item.is_mine = bool(item.sender_uuid and item.sender_uuid == request.user.uuid)
    mark_read(request.user, room)
    allowed, reason = can_post(request.user, room)
    other_member = None
    other_online = False
    if room.kind == ChatRoom.Kind.PRIVATE:
        other_membership = ChatMembership.objects.filter(room=room).exclude(user_uuid=request.user.uuid).first()
        if other_membership:
            other_member = User.objects.using("auth").select_related("profile").filter(pk=other_membership.user_uuid).first()
            other_profile = getattr(other_member, "profile", None) if other_member else None
            try:
                other_online = bool(
                    other_profile
                    and other_profile.show_online_status
                    and cache.get(f"online:{other_membership.user_uuid}")
                )
            except Exception:  # noqa: BLE001
                other_online = False
    from django.urls import reverse

    chat_config = {
        "wsUrl": f"/ws/chat/{room.slug}/",
        "roomId": str(room.pk),
        "roomName": room.name,
        "userUuid": str(request.user.uuid),
        "username": request.user.username,
        "canPost": allowed,
        "reactBase": "/chat/messages/",
        "editUrlTemplate": "/chat/messages/{id}/edit/",
        "deleteUrlTemplate": "/chat/messages/{id}/delete/",
        "reportUrlTemplate": "/chat/messages/{id}/report/",
        "reactUrlTemplate": "/chat/messages/{id}/react/",
    }
    return render(
        request,
        "chat/room.html",
        {
            "room": room,
            "chat_messages": chat_messages,
            "query": query,
            "can_post_message": allowed,
            "post_block_reason": reason,
            "muted_until": membership.muted_until,
            "mute_reason": membership.mute_reason,
            "other_member": other_member,
            "other_online": other_online,
            "chat_enabled": True,
            "chat_config": chat_config,
        },
    )


@login_required
@require_POST
def send_message_http(request, room_uuid):
    room = _get_room_or_404(room_uuid)
    _can_access(request.user, room)
    content = request.POST.get("content", "")
    message_type = request.POST.get("message_type", "text")
    reply_to_id = request.POST.get("reply_to")
    reply_to = Message.objects.filter(pk=reply_to_id, room=room).first() if reply_to_id else None
    try:
        message = send_message(
            request.user,
            room,
            content,
            reply_to=reply_to,
            message_type=message_type if message_type in {"text", "code"} else "text",
            code_language=request.POST.get("code_language", ""),
        )
        broadcast_room_event(
            room.pk,
            {"type": "chat.message", "payload": message_payload(message, viewer_uuid=None)},
        )
    except ChatError as exc:
        messages.error(request, _(str(exc)))
    return redirect("chat:room", room_uuid=room.pk)


@login_required
@require_POST
def send_attachment_view(request, room_uuid):
    room = _get_room_or_404(room_uuid)
    _can_access(request.user, room)
    reply_to = None
    if request.POST.get("reply_to"):
        reply_to = Message.objects.filter(pk=request.POST.get("reply_to"), room=room).first()
    try:
        message = send_attachment_message(
            request.user,
            room,
            request.FILES.get("attachment"),
            content=request.POST.get("content", ""),
            reply_to=reply_to,
        )
        broadcast_room_event(
            room.pk,
            {"type": "chat.message", "payload": message_payload(message, viewer_uuid=None)},
        )
        messages.success(request, _("Fayl yuborildi."))
    except ChatError as exc:
        messages.error(request, _(str(exc)))
    return redirect("chat:room", room_uuid=room.pk)


@login_required
@require_GET
def attachment_download(request, attachment_id):
    attachment = get_object_or_404(
        MessageAttachment.objects.select_related("message", "message__room"),
        pk=attachment_id,
    )
    _can_access(request.user, attachment.message.room)
    response = FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_name,
        content_type="application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def edit_message_view(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    _can_access(request.user, message.room)
    try:
        content = request.POST.get("content") or (request_json(request).get("content", ""))
        updated = edit_message(request.user, message, content)
        broadcast_room_event(
            message.room_id,
            {
                "type": "chat.message_updated",
                "message": message_payload(updated, viewer_uuid=None),
            },
        )
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "content": updated.content})
        messages.success(request, _("Xabar tahrirlandi."))
    except ChatError as exc:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "error": _(str(exc))}, status=403)
        messages.error(request, _(str(exc)))
    return redirect("chat:room", room_uuid=message.room_id)


@login_required
@require_POST
def delete_message_view(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    _can_access(request.user, message.room)
    try:
        deleted = delete_message(request.user, message)
        broadcast_room_event(
            message.room_id,
            {
                "type": "chat.message_deleted",
                "message_id": str(message.pk),
            },
        )
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": True})
        messages.success(request, _("Xabar o‘chirildi."))
    except ChatError as exc:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "error": _(str(exc))}, status=403)
        messages.error(request, _(str(exc)))
    return redirect("chat:room", room_uuid=message.room_id)


@login_required
@require_POST
def react_message_view(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    _can_access(request.user, message.room)
    payload = request_json(request)
    emoji = request.POST.get("emoji") or payload.get("emoji", "")
    try:
        result = toggle_reaction(request.user, message, emoji)
        broadcast_room_event(
            message.room_id,
            {
                "type": "chat.reaction",
                "message_id": str(message.pk),
                "reactions": result["reactions"],
                "user_id": str(request.user.uuid),
            },
        )
        return JsonResponse({"ok": True, **result})
    except ChatError as exc:
        return JsonResponse({"ok": False, "error": _(str(exc))}, status=400)


@login_required
@require_GET
def message_requests(request):
    incoming = MessageRequest.objects.filter(
        to_user_uuid=request.user.uuid
    ).exclude(status=MessageRequest.Status.BLOCKED)[:100]
    outgoing = MessageRequest.objects.filter(from_user_uuid=request.user.uuid).exclude(
        status=MessageRequest.Status.BLOCKED
    )[:100]
    incoming_users = {str(row.from_user_uuid): row for row in incoming}
    users = User.objects.using("auth").filter(
        id__in=list(incoming_users.keys()) + [str(row.to_user_uuid) for row in outgoing]
    )
    user_map = {str(user.uuid): user for user in users}
    for row in incoming:
        row.other_user = user_map.get(str(row.from_user_uuid))
    for row in outgoing:
        row.other_user = user_map.get(str(row.to_user_uuid))
    blocked = BlockedUser.objects.filter(blocker_uuid=request.user.uuid)
    blocked_ids = list(blocked.values_list("blocked_uuid", flat=True))
    blocked_users = User.objects.using("auth").filter(id__in=blocked_ids)
    return render(
        request,
        "chat/requests.html",
        {
            "incoming": incoming,
            "outgoing": outgoing,
            "blocked_users": blocked_users,
        },
    )


@login_required
@require_POST
def start_request(request):
    username = request.POST.get("username", "").strip()
    target = User.objects.using("auth").filter(username__iexact=username, is_active=True).first()
    if not target:
        messages.error(request, _("Foydalanuvchi topilmadi."))
        return redirect("chat:requests")
    try:
        if is_blocked(request.user.uuid, target.uuid):
            raise ChatError("Bu foydalanuvchi bilan aloqa yopilgan.")
        send_message_request(request.user, target.uuid, request.POST.get("message", ""))
        messages.success(request, _("Shaxsiy suhbat so‘rovi yuborildi."))
    except ChatError as exc:
        messages.error(request, _(str(exc)))
    return redirect("chat:requests")


@login_required
@require_POST
def respond_request(request, request_uuid):
    accept = request.POST.get("action") == "accept"
    try:
        room, _created = respond_message_request(request.user, request_uuid, accept)
        if accept and room:
            messages.success(request, _("So‘rov qabul qilindi. Suhbat ochildi."))
            return redirect("chat:room", room_uuid=room.pk)
        messages.info(request, _("So‘rov rad etildi."))
    except ChatError as exc:
        messages.error(request, _(str(exc)))
    return redirect("chat:requests")


@login_required
@require_POST
def block_user_view(request, user_uuid):
    try:
        block_user(request.user, user_uuid)
        messages.success(request, _("Foydalanuvchi bloklandi."))
    except ChatError as exc:
        messages.error(request, _(str(exc)))
    return redirect(request.POST.get("next") or reverse("chat:requests"))


@login_required
@require_POST
def unblock_user_view(request, user_uuid):
    unblock_user(request.user, user_uuid)
    messages.success(request, _("Foydalanuvchi blokdan chiqarildi."))
    return redirect(request.POST.get("next") or reverse("chat:requests"))


@login_required
@require_POST
def report_message(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    _can_access(request.user, message.room)
    reason = request.POST.get("reason", Report.Reason.SPAM)
    if reason not in dict(Report.Reason.choices):
        reason = Report.Reason.OTHER
    try:
        create_report(
            reporter=request.user,
            target_type=Report.TargetType.MESSAGE,
            target_uuid=message.pk,
            reason=reason,
            details=sanitize_plain_text(request.POST.get("details", ""))[:2000],
        )
    except ReportError as exc:
        messages.error(request, _(str(exc)))
        return redirect("chat:room", room_uuid=message.room_id)
    messages.success(request, _("Xabar moderatsiyaga yuborildi."))
    return redirect("chat:room", room_uuid=message.room_id)


def request_json(request):
    import json

    if request.content_type == "application/json":
        try:
            return json.loads(request.body or b"{}")
        except (ValueError, TypeError):
            return {}
    return request.POST
