from __future__ import annotations

from datetime import timedelta

from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.chat.models import ChatRoom
from apps.core.models import ContactMessage, Report, SiteSettings

User = get_user_model()


class PanelFormMixin:
    def style(self):
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "glass-checkbox")
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault("class", "glass-input glass-select")
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault("class", "glass-input")
                field.widget.attrs.setdefault("rows", 6)
            else:
                field.widget.attrs.setdefault("class", "glass-input")


class SiteSettingsForm(PanelFormMixin, forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = [
            "site_name",
            "slogan",
            "hero_title",
            "hero_subtitle",
            "support_email",
            "owner_name",
            "owner_email",
            "owner_phone",
            "owner_github",
            "owner_website",
            "meta_description",
            "registration_open",
            "chat_enabled",
            "qa_enabled",
            "games_enabled",
            "certificates_enabled",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class MaintenanceModeForm(PanelFormMixin, forms.ModelForm):
    duration_minutes = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=10080,
        label="Davomiylik (daqiqa)",
        help_text="Bo‘sh qoldirilsa, tugash vaqti maydoni ishlatiladi. Ikkalasi ham bo‘sh bo‘lsa, sayt qo‘lda o‘chirilguncha yopiq qoladi.",
    )

    class Meta:
        model = SiteSettings
        fields = [
            "maintenance_enabled",
            "maintenance_message",
            "maintenance_starts_at",
            "maintenance_ends_at",
        ]
        widgets = {
            "maintenance_starts_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "maintenance_ends_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "maintenance_message": forms.Textarea(attrs={"rows": 4}),
        }
        labels = {
            "maintenance_enabled": "Texnik xizmatni yoqish",
            "maintenance_message": "Foydalanuvchilarga ko‘rinadigan xabar",
            "maintenance_starts_at": "Boshlanish vaqti",
            "maintenance_ends_at": "Tugash vaqti",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()
        for name in ("maintenance_starts_at", "maintenance_ends_at"):
            self.fields[name].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]

    def clean(self):
        cleaned = super().clean()
        enabled = cleaned.get("maintenance_enabled")
        start = cleaned.get("maintenance_starts_at")
        end = cleaned.get("maintenance_ends_at")
        duration = cleaned.get("duration_minutes")
        now = timezone.now()
        if not enabled:
            cleaned["computed_starts_at"] = None
            cleaned["computed_ends_at"] = None
            return cleaned
        if start is None:
            start = now
        if duration:
            end = start + timedelta(minutes=duration)
        if end is not None:
            if end <= start:
                raise forms.ValidationError("Tugash vaqti boshlanish vaqtidan keyin bo‘lishi kerak.")
            if end <= now:
                raise forms.ValidationError("Tugash vaqti hozirgi vaqtdan keyin bo‘lishi kerak.")
        cleaned["computed_starts_at"] = start
        cleaned["computed_ends_at"] = end
        return cleaned


class AnnouncementForm(PanelFormMixin, forms.Form):
    title = forms.CharField(max_length=200)
    body = forms.CharField(widget=forms.Textarea)
    url = forms.CharField(max_length=500, required=False, initial="/")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()



class SiteAnnouncementForm(PanelFormMixin, forms.ModelForm):
    class_group = forms.ModelChoiceField(queryset=None, required=False, label="Sinf")
    course = forms.ModelChoiceField(queryset=None, required=False, label="Kurs")

    class Meta:
        from apps.core.models import Announcement

        model = Announcement
        fields = [
            "title",
            "body",
            "kind",
            "audience",
            "starts_at",
            "ends_at",
            "is_published",
            "is_pinned",
        ]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 5}),
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.classrooms.models import ClassGroup
        from apps.courses.models import Course

        self.fields["class_group"].queryset = ClassGroup.objects.all()[:500]
        self.fields["course"].queryset = Course.objects.filter(is_published=True)[:500]
        self.fields["starts_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"]
        self.fields["ends_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"]
        self.style()

    def clean(self):
        cleaned = super().clean()
        audience = cleaned.get("audience")
        from apps.core.models import Announcement

        if audience == Announcement.Audience.CLASS and not cleaned.get("class_group"):
            raise forms.ValidationError("Sinf audience uchun sinf tanlanishi kerak.")
        if audience == Announcement.Audience.COURSE and not cleaned.get("course"):
            raise forms.ValidationError("Kurs audience uchun kurs tanlanishi kerak.")
        start, end = cleaned.get("starts_at"), cleaned.get("ends_at")
        if start and end and end <= start:
            raise forms.ValidationError("Tugash vaqti boshlanishdan keyin bo?lishi kerak.")
        return cleaned

class RoleForm(PanelFormMixin, forms.Form):
    role = forms.ChoiceField(choices=User.Role.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class XPAdjustForm(PanelFormMixin, forms.Form):
    username = forms.CharField(max_length=150)
    amount = forms.IntegerField(min_value=-10000, max_value=10000)
    description = forms.CharField(max_length=255)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class MuteForm(PanelFormMixin, forms.Form):
    room = forms.ModelChoiceField(queryset=ChatRoom.objects.all())
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(
            attrs={"list": "mute-username-options", "autocomplete": "off"}
        ),
    )
    minutes = forms.IntegerField(min_value=1, max_value=10080, initial=60)
    reason = forms.CharField(max_length=300, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class TestEmailForm(PanelFormMixin, forms.Form):
    email = forms.EmailField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()


class ReportActionForm(PanelFormMixin, forms.Form):
    status = forms.ChoiceField(choices=Report.Status.choices)
    note = forms.CharField(max_length=1000, required=False)
    assignee = forms.CharField(max_length=150, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style()
