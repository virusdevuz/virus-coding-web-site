from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone, translation
from django.utils.translation import gettext

from .models import AuthSecurityLog, EmailVerification, LoginHistory
from apps.core.email import email_branding

logger = logging.getLogger("apps.accounts.services")


class EmailConfigurationError(RuntimeError):
    pass


class EmailDeliveryError(RuntimeError):
    pass


@dataclass
class RateLimitError(Exception):
    retry_after: int = 60

    def __str__(self) -> str:
        return gettext("Juda ko‘p urinish. %(seconds)s soniyadan keyin qayta urinib ko‘ring.") % {
            "seconds": self.retry_after
        }


def client_ip(request) -> str | None:
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR") or None


def user_agent(request) -> str:
    if request is None:
        return ""
    return (request.META.get("HTTP_USER_AGENT") or "")[:400]


def _hash_identifier(identifier: str) -> str:
    return hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()[:32]


def check_login_rate_limit(identifier: str, ip: str | None) -> None:
    window = int(settings.AUTH_SECURITY["LOGIN_WINDOW_SECONDS"])
    max_attempts = int(settings.AUTH_SECURITY["MAX_LOGIN_ATTEMPTS"])
    key = f"login-fail:{_hash_identifier(identifier)}:{ip or 'unknown'}"
    try:
        attempts = int(cache.get(key, 0))
        if attempts >= max_attempts:
            ttl = cache.ttl(key) if hasattr(cache, "ttl") else window
            raise RateLimitError(retry_after=max(30, ttl or window))
    except RateLimitError:
        raise
    except Exception as exc:  # Redis failure must not disable brute-force protection.
        logger.warning("Cache unavailable during login rate check; using database fallback: %s", type(exc).__name__)
        since = timezone.now() - timedelta(seconds=window)
        failures = LoginHistory.objects.using("auth").filter(
            ip_address=ip, success=False, created_at__gte=since
        ).count()
        if failures >= max_attempts:
            raise RateLimitError(retry_after=window)


def register_failed_login(identifier: str, ip: str | None) -> None:
    window = int(settings.AUTH_SECURITY["LOGIN_WINDOW_SECONDS"])
    key = f"login-fail:{_hash_identifier(identifier)}:{ip or 'unknown'}"
    try:
        try:
            attempts = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=window)
            attempts = 1
        if attempts == 1:
            cache.expire(key, window)
    except Exception:  # noqa: BLE001
        pass
    LoginHistory.objects.using("auth").create(
        username_attempted=identifier[:150],
        ip_address=ip,
        user_agent="",
        success=False,
        reason="invalid_credentials",
    )
    AuthSecurityLog.objects.using("auth").create(
        event="login_failed",
        severity=AuthSecurityLog.Severity.WARNING,
        ip_address=ip,
        metadata={"identifier_hash": _hash_identifier(identifier)},
    )


def clear_login_rate_limit(identifier: str, ip: str | None) -> None:
    try:
        cache.delete(f"login-fail:{_hash_identifier(identifier)}:{ip or 'unknown'}")
    except Exception:  # noqa: BLE001
        pass


def record_login(user, request, success: bool = True, reason: str = "") -> None:
    LoginHistory.objects.using("auth").create(
        user=user,
        username_attempted=user.username if user else "",
        ip_address=client_ip(request),
        user_agent=user_agent(request),
        success=success,
        reason=reason,
    )


def detect_suspicious_login(user, request) -> bool:
    ip = client_ip(request)
    ua = user_agent(request)
    previous = LoginHistory.objects.using("auth").filter(user=user, success=True).order_by("-created_at")[:20]
    previous = list(previous)
    if not previous:
        return False
    known_ips = {row.ip_address for row in previous if row.ip_address}
    known_agents = {row.user_agent for row in previous if row.user_agent}
    suspicious = (ip and known_ips and ip not in known_ips) or (ua and known_agents and ua not in known_agents)
    if suspicious:
        AuthSecurityLog.objects.using("auth").create(
            user=user,
            event="suspicious_login",
            severity=AuthSecurityLog.Severity.WARNING,
            ip_address=ip,
            user_agent=ua,
            metadata={"known_ips": len(known_ips), "known_agents": len(known_agents)},
        )
        logger.warning("Suspicious login detected for user %s", user.pk)
        try:
            from apps.notifications.services import create_notification

            with translation.override(user.language or "uz"):
                create_notification(
                    user.uuid,
                    "security",
                    gettext("Yangi qurilmadan kirish"),
                    gettext(
                        "Hisobingizga yangi IP yoki qurilmadan kirildi. Agar bu siz bo‘lmasangiz, parolni almashtiring."
                    ),
                    "/settings/#security",
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not create suspicious login notification: %s", type(exc).__name__)
        _send_security_alert_email(user, ip, ua)
    return bool(suspicious)


def _send_security_alert_email(user, ip, ua) -> None:
    if not user.email:
        return
    try:
        with translation.override(user.language or "uz"):
            subject = translation.gettext("Virus-Coding: yangi kirish aniqlandi")
            brand = email_branding()
            context = {
                "user": user,
                "ip": ip or "noma’lum",
                "agent": ua or "noma’lum",
                "time": timezone.now(),
                **brand,
            }
            text = render_to_string("emails/security_alert.txt", context)
            html = render_to_string("emails/security_alert.html", context)
        message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [user.email])
        message.attach_alternative(html, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Security alert email failed: %s", type(exc).__name__)


def _assert_email_ready() -> None:
    if settings.EMAIL_BACKEND.endswith("smtp.EmailBackend"):
        if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD:
            raise EmailConfigurationError(
                gettext(
                    "Gmail SMTP sozlanmagan. Administrator EMAIL_HOST_USER va EMAIL_HOST_PASSWORD qiymatlarini kiritishi kerak."
                )
            )


def send_verification_code(user, *, purpose: EmailVerification.Purpose = EmailVerification.Purpose.SIGNUP, ip_address=None) -> EmailVerification:
    cooldown = int(settings.AUTH_SECURITY["VERIFICATION_RESEND_SECONDS"])
    latest = (
        EmailVerification.objects.using("auth")
        .filter(user=user, purpose=purpose, used_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if latest:
        elapsed = (timezone.now() - latest.last_sent_at).total_seconds()
        if elapsed < cooldown:
            raise RateLimitError(retry_after=int(cooldown - elapsed) + 1)
    _assert_email_ready()
    record, code = EmailVerification.issue(user, purpose=purpose, ip_address=ip_address)
    ttl_minutes = max(1, int(settings.AUTH_SECURITY["VERIFICATION_TTL_SECONDS"]) // 60)
    try:
        with translation.override(user.language or "uz"):
            subject = translation.gettext("Virus-Coding tasdiqlash kodi")
            brand = email_branding()
            text_body = render_to_string(
                "emails/verification_code.txt",
                {"user": user, "code": code, "ttl_minutes": ttl_minutes, **brand},
            )
            html_body = render_to_string(
                "emails/verification_code.html",
                {"user": user, "code": code, "ttl_minutes": ttl_minutes, **brand},
            )
        message = EmailMultiAlternatives(subject, text_body, settings.DEFAULT_FROM_EMAIL, [user.email])
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:  # noqa: BLE001
        record.used_at = timezone.now()
        record.save(update_fields=["used_at"])
        AuthSecurityLog.objects.using("auth").create(
            user=user,
            event="verification_email_failed",
            severity=AuthSecurityLog.Severity.CRITICAL,
            ip_address=ip_address,
            metadata={"error": type(exc).__name__},
        )
        logger.exception("Verification email delivery failed for user %s", user.pk)
        raise EmailDeliveryError(
            gettext("Tasdiqlash emailini yuborib bo‘lmadi. Keyinroq qayta urinib ko‘ring.")
        ) from exc
    AuthSecurityLog.objects.using("auth").create(
        user=user,
        event="verification_email_sent",
        severity=AuthSecurityLog.Severity.INFO,
        ip_address=ip_address,
        metadata={"purpose": purpose},
    )
    return record


def verify_email_code(user, raw_code: str) -> tuple[bool, str]:
    record = (
        EmailVerification.objects.using("auth")
        .filter(user=user, purpose=EmailVerification.Purpose.SIGNUP, used_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if not record:
        return False, "no_code"
    ok, reason = record.verify(raw_code)
    if not ok:
        AuthSecurityLog.objects.using("auth").create(
            user=user,
            event="verification_code_rejected",
            severity=AuthSecurityLog.Severity.WARNING,
            metadata={"reason": reason, "attempts": record.attempts},
        )
        return False, reason
    user.is_email_verified = True
    user.is_active = True
    user.save(using="auth", update_fields=["is_email_verified", "is_active"])
    try:
        from allauth.account.models import EmailAddress

        EmailAddress.objects.using("auth").update_or_create(
            user=user,
            email=user.email,
            defaults={"verified": True, "primary": True},
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not mirror verified email to allauth: %s", type(exc).__name__)
    AuthSecurityLog.objects.using("auth").create(
        user=user,
        event="email_verified",
        severity=AuthSecurityLog.Severity.INFO,
    )
    return True, "ok"


def generate_backup_codes(user) -> list[str]:
    from django.contrib.auth.hashers import make_password

    from .models import TwoFactorBackupCode

    TwoFactorBackupCode.objects.using("auth").filter(user=user, used_at__isnull=True).delete()
    codes = []
    for _ in range(8):
        raw = secrets.token_hex(4).upper()
        codes.append(f"{raw[:4]}-{raw[4:]}")
        TwoFactorBackupCode.objects.using("auth").create(user=user, code_hash=make_password(raw))
    return codes


def consume_backup_code(user, raw_code: str) -> bool:
    from django.contrib.auth.hashers import check_password

    from .models import TwoFactorBackupCode

    normalized = raw_code.replace("-", "").strip().upper()
    for code in TwoFactorBackupCode.objects.using("auth").filter(user=user, used_at__isnull=True):
        if check_password(normalized, code.code_hash):
            code.used_at = timezone.now()
            code.save(using="auth", update_fields=["used_at"])
            return True
    return False


def validate_avatar(upload) -> None:
    if not upload:
        return
    if upload.size > 2 * 1024 * 1024:
        raise ValidationError(gettext("Avatar hajmi 2 MB dan oshmasligi kerak."))
    if getattr(upload, "content_type", "") not in {"image/jpeg", "image/png", "image/webp"}:
        raise ValidationError(gettext("Avatar JPG, PNG yoki WEBP formatida bo‘lishi kerak."))
