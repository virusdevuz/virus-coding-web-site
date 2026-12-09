from __future__ import annotations

import json
import logging
import mimetypes
import uuid

import pyotp
import qrcode
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.utils.translation import gettext as _

from .forms import (
    AccountDeleteForm,
    LoginForm,
    PreferencesForm,
    ProfileDetailsForm,
    ProfileEditForm,
    SignupForm,
    StyledPasswordChangeForm,
    TeacherApplicationForm,
    TwoFactorPasswordForm,
    TwoFactorVerifyForm,
    VerificationCodeForm,
)
from .models import EmailVerification, TeacherApplication, TwoFactorBackupCode, UserProfile
from .services import (
    EmailConfigurationError,
    EmailDeliveryError,
    RateLimitError,
    client_ip,
    clear_login_rate_limit,
    detect_suspicious_login,
    record_login,
    register_failed_login,
    send_verification_code,
    verify_email_code,
)

logger = logging.getLogger("apps.accounts.views")
User = get_user_model()
PENDING_USER_KEY = "pending_user_id"
PRE_2FA_KEY = "pre_2fa_user_id"
PRE_2FA_REMEMBER = "pre_2fa_remember"


def _safe_next(request, fallback="dashboard:home"):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return reverse(fallback)


def _pending_user(request):
    raw = request.session.get(PENDING_USER_KEY)
    if not raw:
        return None
    try:
        return User.objects.using("auth").get(pk=raw)
    except (User.DoesNotExist, ValueError):
        request.session.pop(PENDING_USER_KEY, None)
        return None


def _finish_login(request, user, *, remember=False, backend=None):
    login(request, user, backend=backend or "apps.accounts.backends.EmailOrUsernameBackend")
    from .user_cache import set_cached_user

    set_cached_user(user)
    request.session.set_expiry(60 * 60 * 24 * 30 if remember else 0)
    request.session["_session_ip"] = client_ip(request) or ""
    request.session["_session_user_agent"] = (request.META.get("HTTP_USER_AGENT") or "")[:400]
    User.objects.using("auth").filter(pk=user.pk).update(last_login_ip=client_ip(request), last_seen=timezone.now())
    detect_suspicious_login(user, request)
    record_login(user, request, success=True)
    clear_login_rate_limit(user.email, client_ip(request))
    clear_login_rate_limit(user.username, client_ip(request))
    try:
        from apps.core.models import AuditLog

        AuditLog.objects.create(
            actor_uuid=user.uuid,
            actor_username=user.username,
            action=AuditLog.Action.LOGIN,
            description="Muvaffaqiyatli kirish",
            ip_address=client_ip(request),
        )
    except Exception:  # noqa: BLE001
        pass


@require_http_methods(["GET", "POST"])
def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    try:
        from apps.core.models import SiteSettings

        site_settings = SiteSettings.load()
    except Exception:  # noqa: BLE001
        site_settings = None
    if site_settings and not site_settings.registration_open:
        return render(request, "accounts/registration_closed.html", status=403)
    if request.method == "POST":
        ip = client_ip(request)
        rate_key = f"register:{ip}"
        try:
            attempts = cache.get(rate_key, 0)
            if attempts >= 8:
                messages.error(request, _("Juda ko‘p ro‘yxatdan o‘tish urinishi. Keyinroq qayta urinib ko‘ring."))
                return render(request, "accounts/register.html", {"form": SignupForm(request.POST)})
        except Exception:  # noqa: BLE001
            pass
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.save(using="auth")
            try:
                cache.incr(rate_key)
            except Exception:  # noqa: BLE001
                try:
                    cache.set(rate_key, 1, timeout=3600)
                except Exception:  # noqa: BLE001
                    pass
            request.session[PENDING_USER_KEY] = str(user.uuid)
            request.session.set_expiry(60 * 60 * 24)
            try:
                send_verification_code(user, ip_address=ip)
                messages.success(request, _("Tasdiqlash kodi emailingizga yuborildi."))
            except RateLimitError as exc:
                messages.warning(request, str(exc))
            except (EmailConfigurationError, EmailDeliveryError) as exc:
                messages.error(request, str(exc))
            except Exception as exc:  # noqa: BLE001
                logger.exception("Unexpected verification send error")
                messages.error(request, _("Kod yuborishda kutilmagan xatolik yuz berdi."))
            return redirect("accounts:verify_email")
    else:
        form = SignupForm()
    return render(request, "accounts/register.html", {"form": form})


@require_http_methods(["GET", "POST"])
def verify_email_view(request):
    user = _pending_user(request)
    if not user:
        messages.info(request, _("Avval ro‘yxatdan o‘ting yoki hisobingizga kiring."))
        return redirect("accounts:login")
    if user.is_email_verified and user.is_active:
        request.session.pop(PENDING_USER_KEY, None)
        return redirect("accounts:login")
    if request.method == "POST":
        form = VerificationCodeForm(request.POST)
        if form.is_valid():
            ok, reason = verify_email_code(user, form.cleaned_data["code"])
            if ok:
                request.session.pop(PENDING_USER_KEY, None)
                _finish_login(request, user, remember=False)
                messages.success(request, _("Email tasdiqlandi. Virus-Coding’ga xush kelibsiz!"))
                return redirect("dashboard:home")
            error_messages = {
                "expired": "Kod muddati tugagan. Yangi kod so‘rang.",
                "used": "Bu kod allaqachon ishlatilgan.",
                "too_many_attempts": "Noto‘g‘ri urinishlar limiti tugadi. Yangi kod so‘rang.",
                "invalid": "Kod noto‘g‘ri. Qayta tekshirib ko‘ring.",
                "no_code": "Faol kod topilmadi. Yangi kod so‘rang.",
            }
            form.add_error("code", error_messages.get(reason, "Kodni tasdiqlab bo‘lmadi."))
    else:
        form = VerificationCodeForm()
    latest = EmailVerification.objects.using("auth").filter(user=user, used_at__isnull=True).order_by("-created_at").first()
    return render(
        request,
        "accounts/verify_email.html",
        {"form": form, "pending_user": user, "latest": latest, "resend_wait": 60},
    )


@login_required
@require_POST
def resend_verification_view(request):
    user = request.user
    if user.is_email_verified:
        messages.info(request, _("Email allaqachon tasdiqlangan."))
        return redirect("dashboard:home")
    rate_key = f"verify-resend:{user.uuid}"
    try:
        if cache.get(rate_key):
            messages.warning(request, _("Qayta yuborish uchun 60 soniya kuting."))
            return redirect("accounts:verify_email")
    except Exception:  # noqa: BLE001
        pass
    try:
        send_verification_code(user, ip_address=client_ip(request))
        try:
            cache.set(rate_key, True, 60)
        except Exception:  # noqa: BLE001
            pass
        messages.success(request, _("Yangi tasdiqlash kodi yuborildi."))
    except RateLimitError as exc:
        messages.warning(request, str(exc))
    except (EmailConfigurationError, EmailDeliveryError) as exc:
        messages.error(request, str(exc))
    except Exception:  # noqa: BLE001
        logger.exception("Verification resend failed")
        messages.error(request, _("Kodni qayta yuborishning imkoni bo‘lmadi."))
    return redirect("accounts:verify_email")


@require_POST
def resend_verification_pending_view(request):
    """Resend for an inactive (pending) account, authorized by server-side session."""
    user = _pending_user(request)
    if not user:
        return redirect("accounts:login")
    try:
        send_verification_code(user, ip_address=client_ip(request))
        messages.success(request, _("Yangi tasdiqlash kodi yuborildi."))
    except RateLimitError as exc:
        messages.warning(request, str(exc))
    except (EmailConfigurationError, EmailDeliveryError) as exc:
        messages.error(request, str(exc))
    except Exception:  # noqa: BLE001
        logger.exception("Pending verification resend failed")
        messages.error(request, _("Kod yuborilmadi."))
    return redirect("accounts:verify_email")


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    next_url = request.GET.get("next") or request.POST.get("next") or ""
    if request.method == "POST":
        form = LoginForm(request.POST)
        identifier = request.POST.get("identifier", "").strip()
        ip = client_ip(request)
        if form.is_valid():
            try:
                from .services import check_login_rate_limit

                check_login_rate_limit(identifier, ip)
            except RateLimitError as exc:
                form.add_error(None, str(exc))
                return render(request, "accounts/login.html", {"form": form, "next": next_url}, status=429)
            candidate = (
                User.objects.using("auth")
                .filter(email__iexact=identifier)
                .first()
                or User.objects.using("auth").filter(username__iexact=identifier).first()
            )
            if candidate and not candidate.is_active and not candidate.is_email_verified and candidate.check_password(form.cleaned_data["password"]):
                request.session[PENDING_USER_KEY] = str(candidate.uuid)
                messages.warning(request, _("Emailingizni tasdiqlang. Tasdiqlash sahifasiga yo‘naltirildingiz."))
                return redirect("accounts:verify_email")
            user = authenticate(
                request,
                username=identifier,
                password=form.cleaned_data["password"],
            )
            if user is None:
                register_failed_login(identifier, ip)
                messages.error(request, _("Email/username yoki parol noto‘g‘ri."))
            elif not user.is_active:
                messages.error(request, _("Hisob faol emas. Administrator bilan bog‘laning."))
            else:
                remember = form.cleaned_data.get("remember_me", False)
                if user.two_factor_enabled:
                    request.session[PRE_2FA_KEY] = str(user.uuid)
                    request.session[PRE_2FA_REMEMBER] = remember
                    request.session["pre_2fa_next"] = next_url
                    request.session.set_expiry(300)
                    return redirect("accounts:two_factor_login")
                _finish_login(request, user, remember=remember)
                messages.success(request, _("Xush kelibsiz, %(name)s!") % {"name": user.display_name})
                return redirect(next_url or reverse("dashboard:home"))
    else:
        form = LoginForm()
    return render(request, "accounts/login.html", {"form": form, "next": next_url})


@require_http_methods(["GET", "POST"])
def two_factor_login_view(request):
    raw = request.session.get(PRE_2FA_KEY)
    if not raw:
        return redirect("accounts:login")
    user = User.objects.using("auth").filter(pk=raw, is_active=True, two_factor_enabled=True).first()
    if not user:
        request.session.pop(PRE_2FA_KEY, None)
        return redirect("accounts:login")
    attempts = int(request.session.get("pre_2fa_attempts", 0))
    if attempts >= 5:
        request.session.pop(PRE_2FA_KEY, None)
        request.session.pop("pre_2fa_attempts", None)
        messages.error(request, _("Juda ko‘p noto‘g‘ri 2FA urinishi. Qaytadan kiring."))
        return redirect("accounts:login")
    if request.method == "POST":
        form = TwoFactorVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data["code"].strip()
            valid = False
            if user.totp_secret:
                try:
                    valid = pyotp.TOTP(user.totp_secret).verify(code.replace(" ", ""), valid_window=1)
                except Exception:  # noqa: BLE001
                    valid = False
            if not valid:
                from .services import consume_backup_code

                valid = consume_backup_code(user, code)
            if valid:
                request.session.pop("pre_2fa_attempts", None)
                remember = bool(request.session.pop(PRE_2FA_REMEMBER, False))
                next_url = request.session.pop("pre_2fa_next", "")
                request.session.pop(PRE_2FA_KEY, None)
                _finish_login(request, user, remember=remember)
                messages.success(request, _("Ikki faktorli autentifikatsiya tasdiqlandi."))
                return redirect(next_url or reverse("dashboard:home"))
            form.add_error("code", "Kod noto‘g‘ri yoki muddati o‘tgan.")
    else:
        form = TwoFactorVerifyForm()
    return render(request, "accounts/two_factor_login.html", {"form": form, "user": user})


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        try:
            from apps.core.models import AuditLog

            AuditLog.objects.create(
                actor_uuid=request.user.uuid,
                actor_username=request.user.username,
                action=AuditLog.Action.LOGOUT,
                ip_address=client_ip(request),
            )
        except Exception:  # noqa: BLE001
            pass
    logout(request)
    messages.info(request, _("Hisobdan chiqdingiz."))
    return redirect("core:home")


@login_required
@require_http_methods(["GET", "POST"])
def two_factor_setup_view(request):
    user = request.user
    if user.two_factor_enabled:
        return render(request, "accounts/two_factor_manage.html", {"enabled": True})
    if not user.totp_secret:
        user.totp_secret = pyotp.random_base32()
        user.save(using="auth", update_fields=["totp_secret"])
    uri = pyotp.TOTP(user.totp_secret).provisioning_uri(name=user.email, issuer_name=settings.SITE_NAME)
    qr = qrcode.make(uri)
    import base64
    from io import BytesIO

    buffer = BytesIO()
    qr.save(buffer, format="PNG")
    qr_data = base64.b64encode(buffer.getvalue()).decode("ascii")
    form = TwoFactorVerifyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"].strip()
        if pyotp.TOTP(user.totp_secret).verify(code, valid_window=1):
            user.two_factor_enabled = True
            user.save(using="auth", update_fields=["two_factor_enabled"])
            from .services import generate_backup_codes

            request.session["new_backup_codes"] = generate_backup_codes(user)
            messages.success(request, _("Ikki faktorli himoya yoqildi. Backup kodlarni xavfsiz joyda saqlang."))
            return redirect("accounts:two_factor_recovery_codes")
        form.add_error("code", "Kod noto‘g‘ri. Authenticator vaqtini tekshiring.")
    return render(
        request,
        "accounts/two_factor_setup.html",
        {"form": form, "qr_data": qr_data, "secret": user.totp_secret},
    )


@login_required
@require_GET
def two_factor_recovery_view(request):
    codes = request.session.pop("new_backup_codes", None)
    if not codes:
        messages.info(request, _("Backup kodlar faqat o‘rnatish paytida bir marta ko‘rsatiladi."))
        return redirect("dashboard:settings")
    return render(request, "accounts/two_factor_recovery.html", {"codes": codes})


@login_required
@require_http_methods(["GET", "POST"])
def two_factor_disable_view(request):
    if not request.user.two_factor_enabled:
        return redirect("accounts:two_factor_setup")
    form = TwoFactorPasswordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not request.user.check_password(form.cleaned_data["password"]):
            form.add_error("password", "Parol noto‘g‘ri.")
        else:
            request.user.two_factor_enabled = False
            request.user.totp_secret = ""
            request.user.save(using="auth", update_fields=["two_factor_enabled", "totp_secret"])
            TwoFactorBackupCode.objects.using("auth").filter(user=request.user).delete()
            messages.success(request, _("Ikki faktorli himoya o‘chirildi."))
            return redirect("dashboard:settings")
    return render(request, "accounts/two_factor_disable.html", {"form": form})


@login_required
@require_GET
def account_export_view(request):
    user = request.user
    profile = getattr(user, "profile", None)
    payload: dict = {
        "account": {
            "uuid": str(user.uuid),
            "username": user.username,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "date_joined": user.date_joined.isoformat(),
            "language": user.language,
            "email_verified": user.is_email_verified,
        },
        "profile": {},
        "security": {
            "two_factor_enabled": user.two_factor_enabled,
            "login_history": [],
        },
        "learning": {},
        "gamification": {},
    }
    if profile:
        payload["profile"] = {
            "bio": profile.bio,
            "country": profile.country,
            "website": profile.website,
            "github": profile.github,
            "theme": profile.theme,
            "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
        }
    payload["security"]["login_history"] = list(
        user.login_history.values("ip_address", "user_agent", "success", "reason", "created_at")[:100]
    )
    try:
        from allauth.socialaccount.models import SocialAccount

        payload["security"]["connected_accounts"] = [
            {
                "provider": account.provider,
                "email": (account.extra_data or {}).get("email", ""),
                "name": (account.extra_data or {}).get("name", ""),
                "picture": (account.extra_data or {}).get("picture", ""),
                "linked_at": account.date_joined,
                "last_login": account.last_login,
            }
            for account in SocialAccount.objects.using("auth").filter(user=user)
        ]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Account export social data failure: %s", type(exc).__name__)
        payload["security"]["connected_accounts"] = []
    try:
        from apps.gamification.models import UserAchievement, UserXP, XPTransaction
        from apps.lessons.models import Enrollment, UserProgress

        xp = UserXP.objects.filter(user_uuid=user.uuid).first()
        payload["gamification"] = {
            "total_xp": xp.total_xp if xp else 0,
            "transactions": list(
                XPTransaction.objects.filter(user_uuid=user.uuid).values("amount", "reason", "description", "created_at")[:500]
            ),
            "achievements": list(
                UserAchievement.objects.filter(user_uuid=user.uuid).values("achievement__title", "unlocked_at")
            ),
        }
        payload["learning"] = {
            "enrollments": list(
                Enrollment.objects.filter(user_uuid=user.uuid).values("course__title", "is_completed", "created_at")
            ),
            "progress": list(
                UserProgress.objects.filter(user_uuid=user.uuid).values(
                    "lesson__title", "quiz_passed", "coding_completed", "completed_at"
                )[:1000]
            ),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("Account export partial data failure: %s", type(exc).__name__)
    response = HttpResponse(
        json.dumps(payload, default=str, indent=2, ensure_ascii=False),
        content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="virus-coding-{user.username}-export.json"'
    return response


@login_required
@require_POST
def google_disconnect_view(request):
    from allauth.socialaccount.internal.flows.connect import validate_disconnect
    from allauth.socialaccount.models import SocialAccount

    account = (
        SocialAccount.objects.using("auth")
        .filter(user=request.user, provider="google")
        .first()
    )
    if not account:
        raise Http404
    try:
        validate_disconnect(request, account)
    except ValidationError:
        messages.error(
            request,
            _(
                "Google akkauntni uzib bo‘lmaydi: bu hisobga kirishning yagona usuli. "
                "Avval parol o‘rnating yoki boshqa kirish usulini ulang."
            ),
        )
        return redirect("/settings/?tab=security")
    account.delete()
    messages.success(request, _("Google akkaunt uzildi."))
    return redirect("/settings/?tab=security")


@login_required
@require_http_methods(["GET", "POST"])
def delete_account_view(request):
    form = AccountDeleteForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        password = form.cleaned_data.get("password") or ""
        if request.user.has_usable_password() and not request.user.check_password(password):
            form.add_error("password", "Parol noto‘g‘ri.")
        else:
            user = request.user
            try:
                from apps.core.services import anonymize_deleted_user

                anonymize_deleted_user(user.uuid)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Account anonymization failed")
                messages.error(request, _("Hisobni o‘chirishda xatolik yuz berdi. Qo‘llab-quvvatlashga murojaat qiling."))
                return render(request, "accounts/delete_account.html", {"form": form}, status=500)
            logout(request)
            user.delete(using="auth")
            messages.success(request, _("Hisobingiz va shaxsiy ma’lumotlaringiz o‘chirildi."))
            return redirect("core:home")
    return render(request, "accounts/delete_account.html", {"form": form})


@login_required
@require_GET
def login_history_view(request):
    history = request.user.login_history.all()[:50]
    return render(request, "accounts/login_history.html", {"history": history})


@login_required
@require_http_methods(["GET", "POST"])
def teacher_apply(request):
    latest = (
        TeacherApplication.objects.filter(user=request.user)
        .order_by("-created_at")
        .first()
    )
    pending = (
        latest
        if latest and latest.status == TeacherApplication.Status.PENDING
        else None
    )
    is_teacher = request.user.is_teacher
    is_admin = request.user.is_administrator
    form = None

    if not is_teacher and not is_admin:
        if pending:
            if request.method == "POST":
                messages.error(
                    request,
                    _("Sizda ko‘rib chiqilayotgan anketa bor. Javob kelguncha yangi anketa yuborib bo‘lmaydi."),
                )
        elif request.method == "POST":
            form = TeacherApplicationForm(request.POST, request.FILES, user=request.user)
            if form.is_valid():
                try:
                    application = form.save()
                except IntegrityError:
                    messages.error(
                        request,
                        _("Sizda allaqachon ko‘rib chiqilayotgan anketa bor."),
                    )
                    return redirect("accounts:teacher_apply")
                from apps.notifications.services import create_notification

                create_notification(
                    request.user.uuid,
                    "announcement",
                    _("Ustozlik anketangiz qabul qilindi"),
                    _("Anketangiz ko‘rib chiqish uchun yuborildi. Javobni shu sahifada kuzatib boring."),
                    reverse("accounts:teacher_apply"),
                    {"application_id": str(application.pk)},
                )
                messages.success(
                    request,
                    _("Anketangiz yuborildi. Ko‘rib chiqilgach, natija shu sahifada ko‘rinadi."),
                )
                return redirect("accounts:teacher_apply")
        else:
            form = TeacherApplicationForm(user=request.user)

    history = list(
        TeacherApplication.objects.filter(user=request.user).order_by("-created_at")[:10]
    )
    return render(
        request,
        "accounts/teacher_application.html",
        {
            "form": form,
            "pending": pending,
            "latest": latest,
            "history": history,
            "is_teacher": is_teacher,
            "is_admin": is_admin,
        },
    )


@login_required
@require_GET
def teacher_application_document(request, application_id, side):
    application = get_object_or_404(
        TeacherApplication.objects.select_related("user"), pk=application_id
    )
    if not (
        request.user.is_administrator or request.user.pk == application.user_id
    ):
        raise PermissionDenied("Bu hujjatni ko‘rish huquqi yo‘q.")
    if side == "front":
        document = application.passport_front
    elif side == "back":
        document = application.passport_back
    else:
        raise Http404
    if not document:
        raise Http404
    try:
        file_handle = document.open("rb")
    except (FileNotFoundError, ValueError):
        raise Http404
    content_type = mimetypes.guess_type(document.name)[0] or "image/jpeg"
    response = FileResponse(file_handle, content_type=content_type)
    filename = document.name.rsplit("/", 1)[-1]
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    return response
