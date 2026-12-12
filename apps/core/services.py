from __future__ import annotations

import logging
import re
import uuid

import bleach
import markdown
from django.db import transaction
from django.utils.safestring import mark_safe

logger = logging.getLogger("apps.core.services")

DELETED_USER_UUID = uuid.UUID("00000000-0000-0000-0000-000000000000")
ALLOWED_TAGS = [
    "p", "br", "strong", "em", "u", "s", "ul", "ol", "li", "blockquote",
    "pre", "code", "h2", "h3", "h4", "h5", "h6", "a", "hr", "table", "thead",
    "tbody", "tr", "th", "td", "img", "div", "span", "del", "sup", "sub",
]
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "target", "rel"],
    "code": ["class"],
    "pre": ["class"],
    "img": ["src", "alt", "title", "width", "height", "loading"],
    "div": ["class"],
    "span": ["class"],
    "th": ["align"],
    "td": ["align"],
}
ALLOWED_PROTOCOLS = ["http", "https", "mailto"]


def render_markdown(text: str) -> str:
    """Render admin/community Markdown with explicit XSS sanitization."""
    if not text:
        return ""
    raw_html = markdown.markdown(
        text,
        extensions=["fenced_code", "tables", "sane_lists", "nl2br"],
        output_format="html5",
    )
    cleaned = bleach.clean(
        raw_html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
    )
    cleaned = bleach.linkify(cleaned)
    return mark_safe(cleaned)


def sanitize_plain_text(value: str) -> str:
    """Strip control characters from chat/plain user input before persistence."""
    value = (value or "").replace("\x00", "")
    value = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
    return value.strip()


def audit(request, action: str, *, target_type="", target_uuid="", description="", metadata=None):
    try:
        from .models import AuditLog

        actor = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
        return AuditLog.objects.create(
            actor_uuid=actor.uuid if actor else None,
            actor_username=actor.username if actor else "",
            action=action,
            target_type=str(target_type)[:80],
            target_uuid=str(target_uuid)[:80],
            description=description[:500],
            ip_address=request.META.get("REMOTE_ADDR"),
            metadata=metadata or {},
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Audit log failed: %s", type(exc).__name__)
        return None


def anonymize_deleted_user(user_uuid) -> None:
    """Remove/anonymize personal data while retaining referential integrity.

    Cross-database FKs do not exist, so this cleanup is explicit and idempotent.
    """
    from apps.chat.models import (
        ChatMembership,
        Message,
        MessageReaction,
        MessageReadReceipt,
        MessageRequest,
    )
    from apps.classrooms.models import (
        AssignmentSubmission,
        AssignmentTemplate,
        ClassAnnouncement,
        ClassGroup,
        ClassMembership,
    )
    from apps.community.models import QuestionAnswer, QuestionPost, Vote
    from apps.coding.models import CodeSubmission
    from apps.core.models import Announcement, AuditLog, Report, ReportEvent
    from apps.analytics.models import AnalyticsEvent
    from apps.certificates.models import Certificate
    from apps.games.models import GameResult
    from apps.gamification.models import DailyActivity, UserAchievement, UserXP, XPTransaction
    from apps.lessons.models import Enrollment, UserProgress
    from apps.notifications.models import Notification
    from apps.quizzes.models import ReviewItem

    from apps.chat.models import BlockedUser

    marker = "O‘chirilgan foydalanuvchi"
    with transaction.atomic(using="default"):
        Message.objects.filter(sender_uuid=user_uuid).delete()
        MessageReaction.objects.filter(user_uuid=user_uuid).delete()
        MessageReadReceipt.objects.filter(user_uuid=user_uuid).delete()
        ChatMembership.objects.filter(user_uuid=user_uuid).delete()
        MessageRequest.objects.filter(from_user_uuid=user_uuid).delete()
        MessageRequest.objects.filter(to_user_uuid=user_uuid).delete()
        BlockedUser.objects.filter(blocker_uuid=user_uuid).delete()
        BlockedUser.objects.filter(blocked_uuid=user_uuid).delete()
        QuestionPost.objects.filter(author_uuid=user_uuid).update(
            author_uuid=DELETED_USER_UUID, author_username=marker
        )
        QuestionAnswer.objects.filter(author_uuid=user_uuid).update(
            author_uuid=DELETED_USER_UUID, author_username=marker
        )
        Vote.objects.filter(user_uuid=user_uuid).delete()
        Notification.objects.filter(recipient_uuid=user_uuid).delete()
        AssignmentSubmission.objects.filter(student_uuid=user_uuid).delete()
        ClassMembership.objects.filter(student_uuid=user_uuid).delete()
        ClassGroup.objects.filter(teacher_uuid=user_uuid).delete()
        ClassAnnouncement.objects.filter(teacher_uuid=user_uuid).delete()
        AssignmentTemplate.objects.filter(teacher_uuid=user_uuid).delete()
        CodeSubmission.objects.filter(user_uuid=user_uuid).delete()
        GameResult.objects.filter(user_uuid=user_uuid).delete()
        UserAchievement.objects.filter(user_uuid=user_uuid).delete()
        XPTransaction.objects.filter(user_uuid=user_uuid).delete()
        UserXP.objects.filter(user_uuid=user_uuid).delete()
        DailyActivity.objects.filter(user_uuid=user_uuid).delete()
        UserProgress.objects.filter(user_uuid=user_uuid).delete()
        Enrollment.objects.filter(user_uuid=user_uuid).delete()
        Certificate.objects.filter(user_uuid=user_uuid).delete()
        Report.objects.filter(reporter_uuid=user_uuid).update(
            reporter_uuid=DELETED_USER_UUID,
            reporter_username=marker,
        )
        ReportEvent.objects.filter(actor_uuid=user_uuid).update(
            actor_uuid=DELETED_USER_UUID,
            actor_username=marker,
        )
        ReviewItem.objects.filter(user_uuid=user_uuid).delete()
        AnalyticsEvent.objects.filter(user_uuid=user_uuid).update(user_uuid=None)
        AuditLog.objects.filter(actor_uuid=user_uuid).update(
            actor_uuid=DELETED_USER_UUID,
            actor_username=marker,
            ip_address=None,
        )
        Announcement.objects.filter(created_by_uuid=user_uuid).update(
            created_by_uuid=None,
            created_by_username=marker,
        )
    logger.info("Anonymized main-database personal data for user %s", user_uuid)
