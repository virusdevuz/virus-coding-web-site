from __future__ import annotations

import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import FileExtensionValidator, MaxValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .storage import private_document_storage
from .validators import IDENTITY_IMAGE_EXTENSIONS, validate_identity_document

LANGUAGE_CODES = ["uz", "en", "ru"]
LANGUAGE_CHOICES = [(code, code) for code in LANGUAGE_CODES]


def teacher_passport_upload_to(instance, filename: str) -> str:
    suffix = f".{filename.rsplit('.', 1)[1].lower()}" if "." in filename else ""
    return f"teacher-applications/{instance.user_id}/{uuid.uuid4().hex}{suffix}"


class UserManager(DjangoUserManager):
    use_in_migrations = True

    def create_user(self, username, email=None, password=None, **extra_fields):
        if not username:
            raise ValueError("Username is required.")
        if not email:
            raise ValueError("Email is required.")
        email = self.normalize_email(email).lower()
        user = self.model(username=username.strip(), email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_email_verified", True)
        extra_fields.setdefault("role", User.Role.ADMINISTRATOR)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Superuser must have is_staff=True and is_superuser=True.")
        return self.create_user(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", _("Foydalanuvchi")
        TEACHER = "teacher", _("Ustoz")
        ADMINISTRATOR = "administrator", _("Administrator")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(_("email address"), unique=True)
    role = models.CharField(max_length=24, choices=Role.choices, default=Role.STUDENT, db_index=True)
    language = models.CharField(max_length=10, choices=LANGUAGE_CHOICES, default="uz")
    is_email_verified = models.BooleanField(default=False)
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True, default="")
    last_seen = models.DateTimeField(null=True, blank=True, db_index=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UserManager()

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["-date_joined"]
        constraints = [
            models.UniqueConstraint(Lower("username"), name="uniq_username_case_insensitive"),
            models.UniqueConstraint(Lower("email"), name="uniq_email_case_insensitive"),
        ]

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        self.username = (self.username or "").strip()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.username

    @property
    def uuid(self):
        """Alias for the UUID primary key used by cross-database models."""
        return self.id

    @property
    def display_name(self) -> str:
        return self.get_full_name() or self.username

    @property
    def is_minor(self) -> bool:
        profile = getattr(self, "profile", None)
        return bool(profile and profile.is_minor)

    @property
    def control_panel_access(self) -> bool:
        return self.is_superuser or self.role == self.Role.ADMINISTRATOR

    @property
    def is_teacher(self) -> bool:
        return self.role == self.Role.TEACHER

    @property
    def is_administrator(self) -> bool:
        return self.is_superuser or self.role == self.Role.ADMINISTRATOR

    @property
    def avatar_url(self) -> str:
        profile = getattr(self, "profile", None)
        if not profile:
            return ""
        if profile.avatar:
            try:
                return profile.avatar.url
            except ValueError:
                return ""
        return profile.avatar_url or ""

    @property
    def initials(self) -> str:
        bits = [part for part in (self.first_name, self.last_name) if part]
        if bits:
            return "".join(part[0].upper() for part in bits[:2])
        return self.username[:2].upper()


class UserProfile(models.Model):
    class Theme(models.TextChoices):
        DARK = "dark", _("Dark")
        LIGHT = "light", _("Light")
        SYSTEM = "system", _("System")

    class Gender(models.TextChoices):
        MALE = "male", _("Erkak")
        FEMALE = "female", _("Ayol")
        OTHER = "other", _("Boshqa")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    bio = models.TextField(max_length=500, blank=True)
    avatar = models.ImageField(
        upload_to="avatars/%Y/%m/",
        null=True,
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    avatar_url = models.URLField(max_length=500, blank=True)
    country = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=40, blank=True, verbose_name=_("Telefon raqami"))
    skills = models.TextField(
        max_length=500,
        blank=True,
        verbose_name=_("Malaka va ko‘nikmalar"),
        help_text=_("Vergul bilan ajratib yozing, masalan: Python, Django, SQL."),
    )
    show_contact_info = models.BooleanField(
        default=True,
        verbose_name=_("Email va telefonni ommaviy profilda ko‘rsatish"),
    )
    website = models.URLField(blank=True)
    github = models.URLField(blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    theme = models.CharField(max_length=10, choices=Theme.choices, default=Theme.DARK)
    email_notifications = models.BooleanField(default=True)
    public_leaderboard = models.BooleanField(default=True)
    allow_private_messages = models.BooleanField(default=False)
    show_online_status = models.BooleanField(default=False)
    daily_goal_minutes = models.PositiveSmallIntegerField(default=30)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Profile of {self.user.username}"

    @property
    def is_minor(self) -> bool:
        if not self.date_of_birth:
            return False
        today = timezone.localdate()
        age = today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )
        return age < 18

    @property
    def skill_list(self) -> list[str]:
        if not self.skills:
            return []
        items = self.skills.replace("\n", ",").split(",")
        return [item.strip() for item in items if item.strip()][:20]

    @property
    def public_birth_date(self) -> str:
        if not self.date_of_birth:
            return ""
        if self.is_minor:
            return self.date_of_birth.strftime("%m.%Y")
        return self.date_of_birth.strftime("%d.%m.%Y")


class TeacherApplication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Ko‘rib chiqilmoqda")
        ACCEPTED = "accepted", _("Qabul qilindi")
        REJECTED = "rejected", _("Rad etildi")

    class Subject(models.TextChoices):
        FRONTEND = "frontend", _("Frontend")
        BACKEND = "backend", _("Backend")
        FULLSTACK = "fullstack", _("Full Stack")
        PYTHON = "python", _("Python")
        JAVASCRIPT = "javascript", _("JavaScript")
        DATABASE = "database", _("SQL va ma’lumotlar bazasi")
        DEVOPS = "devops", _("DevOps")
        OTHER = "other", _("Boshqa")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="teacher_applications",
    )
    first_name = models.CharField(max_length=80, verbose_name=_("Ism"))
    last_name = models.CharField(max_length=80, verbose_name=_("Familiya"))
    birth_date = models.DateField(verbose_name=_("Tug‘ilgan sana"))
    subject = models.CharField(
        max_length=24,
        choices=Subject.choices,
        verbose_name=_("Qaysi fandan ustoz bo‘lishni xohlaysiz?"),
    )
    subject_other = models.CharField(
        max_length=120,
        blank=True,
        verbose_name=_("Boshqa fan nomi"),
    )
    experience_years = models.PositiveSmallIntegerField(
        default=0,
        validators=[MaxValueValidator(60)],
        verbose_name=_("Tajriba (yil)"),
    )
    qualification = models.TextField(
        max_length=1500,
        verbose_name=_("Malaka va ko‘nikmalar"),
    )
    motivation = models.TextField(
        max_length=2500,
        verbose_name=_("Nima uchun ustoz bo‘lishni xohlaysiz?"),
    )
    passport_front = models.ImageField(
        upload_to=teacher_passport_upload_to,
        storage=private_document_storage,
        validators=[FileExtensionValidator(IDENTITY_IMAGE_EXTENSIONS), validate_identity_document],
        verbose_name=_("Pasport old tomoni"),
    )
    passport_back = models.ImageField(
        upload_to=teacher_passport_upload_to,
        storage=private_document_storage,
        validators=[FileExtensionValidator(IDENTITY_IMAGE_EXTENSIONS), validate_identity_document],
        verbose_name=_("Pasport orqa tomoni"),
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name=_("Holat"),
    )
    rejection_reason = models.TextField(blank=True, verbose_name=_("Rad etish sababi"))
    reviewed_by_uuid = models.UUIDField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("ustozlik anketasi")
        verbose_name_plural = _("ustozlik anketalari")
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="pending"),
                name="uniq_pending_teacher_application",
            )
        ]

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name} — {self.get_status_display()}"

    @property
    def delete_after(self):
        return (self.created_at or timezone.now()) + timedelta(days=90)

    @property
    def display_subject(self) -> str:
        if self.subject == self.Subject.OTHER and self.subject_other:
            return self.subject_other
        return self.get_subject_display()


class EmailVerification(models.Model):
    class Purpose(models.TextChoices):
        SIGNUP = "signup", _("Sign up")
        EMAIL_CHANGE = "email_change", _("Email change")
        SENSITIVE_ACTION = "sensitive_action", _("Sensitive action")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="verification_codes")
    code_hash = models.CharField(max_length=256)
    purpose = models.CharField(max_length=24, choices=Purpose.choices, default=Purpose.SIGNUP)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
    last_sent_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "purpose", "used_at"]),
            models.Index(fields=["expires_at", "used_at"]),
        ]

    @classmethod
    def issue(cls, user, purpose="signup", ip_address=None) -> tuple["EmailVerification", str]:
        cls.objects.filter(user=user, purpose=purpose, used_at__isnull=True).update(used_at=timezone.now())
        raw_code = f"{secrets.randbelow(1_000_000):06d}"
        ttl = int(getattr(settings, "AUTH_SECURITY", {}).get("VERIFICATION_TTL_SECONDS", 300))
        record = cls.objects.create(
            user=user,
            purpose=purpose,
            code_hash=make_password(raw_code),
            expires_at=timezone.now() + timedelta(seconds=ttl),
            ip_address=ip_address,
        )
        return record, raw_code

    def verify(self, raw_code: str) -> tuple[bool, str]:
        max_attempts = int(getattr(settings, "AUTH_SECURITY", {}).get("VERIFICATION_MAX_ATTEMPTS", 5))
        if self.used_at:
            return False, "used"
        if self.expires_at <= timezone.now():
            return False, "expired"
        if self.attempts >= max_attempts:
            return False, "too_many_attempts"
        if not check_password(raw_code.strip(), self.code_hash):
            self.attempts += 1
            self.save(update_fields=["attempts"])
            return False, "too_many_attempts" if self.attempts >= max_attempts else "invalid"
        self.used_at = timezone.now()
        self.save(update_fields=["used_at"])
        return True, "ok"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def can_resend(self) -> bool:
        cooldown = int(getattr(settings, "AUTH_SECURITY", {}).get("VERIFICATION_RESEND_SECONDS", 60))
        return (timezone.now() - self.last_sent_at).total_seconds() >= cooldown


class LoginHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="login_history"
    )
    username_attempted = models.CharField(max_length=150, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)
    success = models.BooleanField(default=False)
    reason = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "success", "created_at"])]


class AuthSecurityLog(models.Model):
    class Severity(models.TextChoices):
        INFO = "info", _("Info")
        WARNING = "warning", _("Warning")
        CRITICAL = "critical", _("Critical")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="security_logs"
    )
    event = models.CharField(max_length=100, db_index=True)
    severity = models.CharField(max_length=12, choices=Severity.choices, default=Severity.INFO)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class TwoFactorBackupCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="backup_codes")
    code_hash = models.CharField(max_length=256)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    @property
    def is_used(self) -> bool:
        return self.used_at is not None


def mark_backup_used(code: "TwoFactorBackupCode"):
    code.used_at = timezone.now()
    code.save(update_fields=["used_at"])
