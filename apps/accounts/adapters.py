from __future__ import annotations

import re

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.contrib.auth import get_user_model

User = get_user_model()


def _unique_username(candidate: str) -> str:
    base = re.sub(r"[^\w.@+-]", "", candidate).strip("._-")[:120] or "user"
    username = base
    counter = 1
    while User.objects.using("auth").filter(username__iexact=username).exists():
        counter += 1
        username = f"{base[:110]}_{counter}"
    return username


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
            user.is_email_verified = True
        candidate = data.get("username") or email.split("@")[0] or "virus_coder"
        user.username = _unique_username(candidate)
        language = getattr(request, "LANGUAGE_CODE", "uz")
        if language in dict(settings.LANGUAGES):
            user.language = language
        return user

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        user.is_email_verified = True
        user.is_active = True
        if not user.role:
            user.role = User.Role.STUDENT
        user.save(using="auth")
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
