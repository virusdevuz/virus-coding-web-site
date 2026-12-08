from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

from .user_cache import get_cached_user, set_cached_user

User = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """Case-insensitive email or username authentication against Neon."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get("email") or kwargs.get("identifier")
        if not identifier or password is None:
            return None
        user = (
            User.objects.using("auth")
            .select_related("profile")
            .filter(Q(username__iexact=identifier.strip()) | Q(email__iexact=identifier.strip()))
            .first()
        )
        if user is None:
            User().set_password(password)  # equalize timing somewhat
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def get_user(self, user_id):
        cached = get_cached_user(user_id)
        if cached is not None:
            return cached
        try:
            user = User.objects.using("auth").select_related("profile").get(pk=user_id)
        except User.DoesNotExist:
            return None
        set_cached_user(user)
        return user
