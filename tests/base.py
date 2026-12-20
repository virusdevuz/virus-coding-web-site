from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.courses.models import Course, Module
from apps.lessons.models import Lesson

User = get_user_model()


TEST_SETTINGS = override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    EMAIL_HOST_USER="",
    EMAIL_HOST_PASSWORD="",
    SECURE_SSL_REDIRECT=False,
    SITE_URL="http://testserver",
    ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"],
    CODE_EXECUTION_MODE="local",
    DEBUG=True,
    STRICT_DATABASE_MODE=False,
    PRIVATE_MEDIA_ROOT=Path(tempfile.mkdtemp(prefix="virus-coding-private-")),
)


@TEST_SETTINGS
class DualDBTestCase(TestCase):
    databases = {"default", "auth"}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cache.clear()

    def setUp(self):
        cache.clear()


def make_user(username=None, *, email=None, password="Strong!Passw0rd42", role="student", active=True, verified=True, **extra):
    suffix = uuid.uuid4().hex[:8]
    username = username or f"user_{suffix}"
    email = email or f"{username}@example.com"
    user = User.objects.db_manager("auth").create_user(
        username=username,
        email=email,
        password=password,
        is_active=active,
        is_email_verified=verified,
        role=role,
        **extra,
    )
    return user


def make_course(
    slug=None,
    *,
    title="Test Course",
    category="frontend",
    language="python",
    language_code="uz",
    level="beginner",
):
    slug = slug or f"course-{uuid.uuid4().hex[:8]}"
    return Course.objects.create(
        slug=slug,
        title=title,
        subtitle="Test subtitle",
        description="Test description for automated tests.",
        category=category,
        level=level,
        language_code=language_code,
    )


def make_lesson(course, title="Test Lesson", order=1, slug=None):
    module, _ = Module.objects.get_or_create(course=course, order=1, defaults={"title": "Module 1"})
    slug = slug or f"lesson-{order}-{uuid.uuid4().hex[:6]}"
    return Lesson.objects.create(
        course=course,
        module=module,
        slug=slug,
        title=title,
        summary="Test lesson summary",
        content="## Test\n\nContent.",
        objectives=["Objective"],
        key_points=["Point"],
        common_mistakes=["Mistake"],
        order=order,
        xp_reward=20,
    )
