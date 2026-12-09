from __future__ import annotations

import logging
import re

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _

User = get_user_model()
logger = logging.getLogger("apps.accounts.oauth")


def _unique_username(candidate: str) -> str:
    base = re.sub(r"[^\w.@+-]", "", candidate).strip("._-")[:120] or "user"
    username = base
    counter = 1
    while User.objects.using("auth").filter(username__iexact=username).exists():
        counter += 1
        username = f"{base[:110]}_{counter}"
    return username


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _verified_email(sociallogin, data) -> str:
    for address in sociallogin.email_addresses:
        if getattr(address, "verified", False) and address.email:
            return address.email.strip().lower()
    email = (data.get("email") or "").strip().lower()
    verified = _as_bool(data.get("email_verified") or data.get("verified_email"))
    return email if email and verified else ""


def _is_privileged(user) -> bool:
    return bool(
        user.is_staff
        or user.is_superuser
        or user.role == User.Role.ADMINISTRATOR
    )


class VirusAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        try:
            from apps.core.models import SiteSettings

            return SiteSettings.load().registration_open
        except Exception:  # noqa: BLE001
            return super().is_open_for_signup(request)


class VirusSocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        try:
            from apps.core.models import SiteSettings

            return SiteSettings.load().registration_open
        except Exception:  # noqa: BLE001
            return super().is_open_for_signup(request, sociallogin)

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        email = (data.get("email") or "").strip().lower()
        if email:
            user.email = email
        user.is_email_verified = bool(_verified_email(sociallogin, data))
        candidate = data.get("username") or email.split("@")[0] or "virus_coder"
        user.username = _unique_username(candidate)
        language = getattr(request, "LANGUAGE_CODE", "uz")
        if language in dict(settings.LANGUAGES):
            user.language = language
        return user

    def save_user(self, request, sociallogin, form=None):
        is_new = not sociallogin.is_existing
        user = super().save_user(request, sociallogin, form)
        user.is_active = True
        user.is_email_verified = bool(_verified_email(sociallogin, sociallogin.account.extra_data or {}))
        if is_new:
            # A provider login must never grant elevated privileges.
            user.is_staff = False
            user.is_superuser = False
            user.role = User.Role.STUDENT
        elif not user.role:
            user.role = User.Role.STUDENT
        user.save(using="auth")
        if is_new:
            try:
                from apps.gamification.services import ensure_user_xp

                ensure_user_xp(user.uuid)
            except Exception:  # noqa: BLE001
                logger.warning("Could not initialise XP for social user %s", user.uuid)
        try:
            extra = sociallogin.account.extra_data or {}
            picture = extra.get("picture") or extra.get("avatar_url") or ""
            profile = user.profile
            if picture and not profile.avatar:
                profile.avatar_url = picture
                profile.save(using="auth", update_fields=["avatar_url", "updated_at"])
        except Exception:  # noqa: BLE001
            pass
        return user

    def authenticate_by_email(self, sociallogin):
        """Auto-connect a verified Google email to an existing local account.

        Privileged accounts are deliberately excluded: an administrator must
        first authenticate with their password and then link Google explicitly.
        """
        result = super().authenticate_by_email(sociallogin)
        if not result:
            return None
        user, email = result
        if _is_privileged(user):
            return None
        return result

    def pre_social_login(self, request, sociallogin):
        super().pre_social_login(request, sociallogin)
        if request.user.is_authenticated:
            return
        email = _verified_email(sociallogin, sociallogin.account.extra_data or {})
        if not email:
            return
        existing = (
            User.objects.using("auth")
            .filter(email__iexact=email, is_active=True)
            .first()
        )
        if not existing or not _is_privileged(existing):
            return
        from allauth.socialaccount.models import SocialAccount

        if SocialAccount.objects.using("auth").filter(
            user=existing, provider=sociallogin.account.provider
        ).exists():
            return
        messages.error(
            request,
            _(
                "Administrator hisobini Google bilan bog‘lash uchun avval parol bilan kiring. "
                "So‘ng Sozlamalar → Xavfsizlik bo‘limidan Google hisobini ulang."
            ),
        )
        raise ImmediateHttpResponse(redirect("accounts:login"))

    def get_connect_redirect_url(self, request, socialaccount):
        return f"{reverse('dashboard:settings')}?tab=security"
