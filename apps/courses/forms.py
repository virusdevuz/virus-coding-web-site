from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.courses.models import Course


class CourseSubmissionForm(forms.Form):
    title = forms.CharField(max_length=200, label=_("Kurs nomi"))
    goal = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}), label=_("Kurs maqsadi"))
    total_hours = forms.IntegerField(min_value=1, max_value=1000, label=_("Jami soat"))
    language_code = forms.ChoiceField(
        choices=[("", _("Kurs tilini tanlang")), *Course.Language.choices],
        label=_("Kurs tili"),
    )
    category = forms.ChoiceField(choices=Course.Category.choices, label=_("Yo‘nalish"))
    level = forms.ChoiceField(choices=Course.Level.choices, label=_("Daraja"))
    payload = forms.CharField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.HiddenInput):
                continue
            if isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "glass-input glass-select"
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs["class"] = "glass-input"
            else:
                field.widget.attrs["class"] = "glass-input"
