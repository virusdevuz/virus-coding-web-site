from __future__ import annotations

from urllib.parse import urlparse

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.email import email_branding

from .models import TeacherApplication, UserProfile
from .services import validate_avatar

User = get_user_model()

INPUT_CLASS = (
    "glass-input w-full rounded-xl border border-white/10 bg-white/5 px-4 py-3 "
    "text-slate-100 placeholder-slate-500 outline-none transition"
)


class GlassFormMixin:
    def _style_fields(self):
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "glass-checkbox")
                continue
            if isinstance(field.widget, (forms.FileInput,)):
                field.widget.attrs.setdefault("class", "file-input")
                continue
            field.widget.attrs.setdefault("class", INPUT_CLASS)
            field.widget.attrs.setdefault("autocomplete", "off")
            if field.required:
                field.widget.attrs.setdefault("aria-required", "true")


class SitePasswordResetForm(PasswordResetForm):
    """Build reset links from SITE_URL instead of the Sites table.

    The local Sites row often stores ``localhost`` without the development
    port, which produced unusable links. SITE_URL is the canonical public
    address and may include a port or HTTPS scheme.
    """

    def save(self, *args, **kwargs):
        site_url = (getattr(settings, "SITE_URL", "") or "").strip()
        if site_url and not kwargs.get("domain_override"):
            parsed = urlparse(site_url)
            domain = parsed.netloc or parsed.path.lstrip("/")
            use_https = parsed.scheme == "https"
            request = kwargs.get("request")
            if parsed.hostname in {"localhost", "127.0.0.1", "::1"} and request is not None:
                # Keep local/LAN reset links usable when SITE_URL is a loopback
                # address, while production canonical URLs still win.
                domain = request.get_host()
                use_https = use_https or request.is_secure()
            if domain:
                kwargs["domain_override"] = domain
                kwargs["use_https"] = use_https
        domain = kwargs.get("domain_override")
        if domain:
            scheme = "https" if kwargs.get("use_https") else "http"
            brand = email_branding(base_url=f"{scheme}://{domain}")
        else:
            brand = email_branding()
        extra = dict(kwargs.get("extra_email_context") or {})
        extra.update(brand)
        kwargs["extra_email_context"] = extra
        return super().save(*args, **kwargs)


class SignupForm(GlassFormMixin, UserCreationForm):
    email = forms.EmailField(label=_("Email"), max_length=254)
    terms = forms.BooleanField(
        label=_("Foydalanish shartlari va maxfiylik siyosatiga roziman"),
        error_messages={"required": _("Davom etish uchun shartlarga rozilik bering.")},
    )
    website = forms.CharField(required=False, widget=forms.HiddenInput, label="")

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["username"].help_text = _("3–150 belgi. Harflar, raqamlar va @/./+/-/_ ishlatiladi.")
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password1"].widget.attrs["data-password-strength"] = "true"

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.using("auth").filter(username__iexact=username).exists():
            raise ValidationError(_("Bu username allaqachon band."))
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.using("auth").filter(email__iexact=email).exists():
            raise ValidationError(_("Bu email bilan hisob mavjud."))
        return email

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise ValidationError(_("Forma qabul qilinmadi."))
        return ""

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.is_active = False
        user.is_email_verified = False
        if commit:
            user.save(using="auth")
        return user


class LoginForm(GlassFormMixin, forms.Form):
    identifier = forms.CharField(label=_("Email yoki username"), max_length=254)
    password = forms.CharField(label=_("Parol"), strip=False, widget=forms.PasswordInput)
    remember_me = forms.BooleanField(label=_("Meni eslab qol"), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["identifier"].widget.attrs["autocomplete"] = "username"
        self.fields["password"].widget.attrs["autocomplete"] = "current-password"
        self.fields["password"].widget.attrs["data-password-toggle"] = "true"


class VerificationCodeForm(GlassFormMixin, forms.Form):
    code = forms.CharField(
        label=_("6 xonali kod"),
        min_length=6,
        max_length=6,
        widget=forms.TextInput(
            attrs={
                "inputmode": "numeric",
                "pattern": r"\d{6}",
                "autocomplete": "one-time-code",
                "maxlength": "6",
                "placeholder": "••••••",
                "class": INPUT_CLASS + " text-center text-2xl tracking-[0.6em] font-mono",
            }
        ),
    )

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit() or len(code) != 6:
            raise ValidationError(_("Kod 6 ta raqamdan iborat bo‘lishi kerak."))
        return code


class TwoFactorVerifyForm(GlassFormMixin, forms.Form):
    code = forms.CharField(label=_("Authenticator kodi yoki backup kod"), max_length=20)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["code"].widget.attrs.update(
            {"autocomplete": "one-time-code", "placeholder": "123456", "autofocus": True}
        )


class ProfileEditForm(GlassFormMixin, forms.ModelForm):
    avatar = forms.ImageField(required=False, label=_("Avatar"))
    email = forms.EmailField(label=_("Email"), disabled=True)

    class Meta:
        model = UserProfile
        fields = [
            "avatar",
            "bio",
            "country",
            "phone",
            "skills",
            "show_contact_info",
            "website",
            "github",
            "date_of_birth",
            "gender",
        ]

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user")
        super().__init__(*args, **kwargs)
        self.fields["email"].initial = self.user.email
        self._style_fields()
        self.fields["phone"].widget.attrs.update({"type": "tel", "autocomplete": "tel"})
        self.fields["skills"].widget.attrs["rows"] = 3
        self.fields["bio"].widget.attrs["rows"] = 3

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        validate_avatar(avatar)
        return avatar

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.cleaned_data.get("avatar"):
            profile.avatar_url = ""
        if commit:
            profile.save(using="auth")
        return profile


class ProfileDetailsForm(GlassFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        for field in self.fields.values():
            field.widget.attrs.setdefault("autocomplete", "name")


class PreferencesForm(GlassFormMixin, forms.ModelForm):
    language = forms.ChoiceField(choices=settings.LANGUAGES, label=_("Til"))
    theme = forms.ChoiceField(choices=UserProfile.Theme.choices, label=_("Mavzu"))

    class Meta:
        model = UserProfile
        fields = [
            "theme",
            "language",
            "email_notifications",
            "public_leaderboard",
            "allow_private_messages",
            "show_online_status",
            "daily_goal_minutes",
        ]

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user")
        super().__init__(*args, **kwargs)
        self.fields["language"].initial = self.user.language
        self._style_fields()
        self.fields["daily_goal_minutes"].widget.attrs.update({"min": 5, "max": 480})

    def save(self, commit=True):
        profile = super().save(commit=False)
        language = self.cleaned_data["language"]
        self.user.language = language
        self.user.save(using="auth", update_fields=["language"])
        if commit:
            profile.save(using="auth")
        return profile


class StyledPasswordChangeForm(GlassFormMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["old_password"].widget.attrs["autocomplete"] = "current-password"
        self.fields["new_password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["new_password2"].widget.attrs["autocomplete"] = "new-password"


class TwoFactorPasswordForm(GlassFormMixin, forms.Form):
    password = forms.CharField(label=_("Parol"), strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class AccountDeleteForm(GlassFormMixin, forms.Form):
    password = forms.CharField(
        label=_("Parol"),
        strip=False,
        required=False,
        widget=forms.PasswordInput,
    )
    confirmation = forms.CharField(label=_("Tasdiqlash uchun DELETE yozing"), max_length=10)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_password(self):
        value = self.cleaned_data.get("password") or ""
        if self.user and self.user.has_usable_password() and not value:
            raise ValidationError(_("Hisobni o‘chirish uchun parolni kiriting."))
        return value

    def clean_confirmation(self):
        value = self.cleaned_data["confirmation"].strip()
        if value != "DELETE":
            raise ValidationError(_("Tasdiqlash uchun aynan DELETE so‘zini kiriting."))
        return value


class TeacherApplicationForm(GlassFormMixin, forms.ModelForm):
    class Meta:
        model = TeacherApplication
        fields = [
            "first_name",
            "last_name",
            "birth_date",
            "subject",
            "subject_other",
            "experience_years",
            "qualification",
            "motivation",
            "passport_front",
            "passport_back",
        ]
        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "qualification": forms.Textarea(attrs={"rows": 4}),
            "motivation": forms.Textarea(attrs={"rows": 5}),
            "subject_other": forms.TextInput(attrs={"placeholder": _("Masalan: Kiberxavfsizlik")}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user")
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["birth_date"].widget.attrs["max"] = timezone.localdate().isoformat()
        for field in ("passport_front", "passport_back"):
            self.fields[field].widget.attrs["accept"] = "image/jpeg,image/png,image/webp"
        self.fields["experience_years"].widget.attrs.update({"min": 0, "max": 60})
        if not self.is_bound:
            self.fields["first_name"].initial = self.fields["first_name"].initial or self.user.first_name
            self.fields["last_name"].initial = self.fields["last_name"].initial or self.user.last_name
            profile = getattr(self.user, "profile", None)
            if profile and profile.date_of_birth and not self.fields["birth_date"].initial:
                self.fields["birth_date"].initial = profile.date_of_birth.isoformat()

    def clean_birth_date(self):
        value = self.cleaned_data["birth_date"]
        if value > timezone.localdate():
            raise ValidationError(_("Tug‘ilgan sana kelajakda bo‘lishi mumkin emas."))
        return value

    def clean(self):
        cleaned = super().clean()
        if TeacherApplication.objects.filter(
            user=self.user, status=TeacherApplication.Status.PENDING
        ).exists():
            raise ValidationError(
                _("Sizda ko‘rib chiqilayotgan anketa bor. Javob kelguncha yangi anketa yuborib bo‘lmaydi.")
            )
        if cleaned.get("subject") == TeacherApplication.Subject.OTHER:
            if not (cleaned.get("subject_other") or "").strip():
                self.add_error("subject_other", _("Boshqa fan nomini yozing."))
        else:
            cleaned["subject_other"] = ""
        return cleaned

    def save(self, commit=True):
        application = super().save(commit=False)
        application.user = self.user
        if commit:
            application.save()
        return application


class TeacherApplicationRejectForm(GlassFormMixin, forms.Form):
    reason = forms.CharField(
        label=_("Rad etish sababi"),
        max_length=1500,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": _("Nima uchun anketa rad etilayotganini yozing…"),
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_reason(self):
        value = (self.cleaned_data["reason"] or "").strip()
        if len(value) < 5:
            raise ValidationError(_("Rad etish sababini kamida 5 belgi bilan yozing."))
        return value
