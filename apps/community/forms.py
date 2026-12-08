from __future__ import annotations

import re

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import QuestionPost

TAG_RE = re.compile(r"^[a-z0-9][a-z0-9+#.-]{0,24}$")


class AskQuestionForm(forms.Form):
    title = forms.CharField(max_length=250, label=_("Savol sarlavhasi"))
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 10}), label=_("Batafsil izoh"))
    category = forms.ChoiceField(choices=QuestionPost.Category.choices, label=_("Kategoriya"))
    tags = forms.CharField(max_length=200, required=False, label=_("Teglar (vergul bilan)"))

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 12:
            raise forms.ValidationError(_("Sarlavha kamida 12 belgidan iborat bo‘lishi kerak."))
        return title

    def clean_body(self):
        body = self.cleaned_data["body"].strip()
        if len(body) < 30:
            raise forms.ValidationError(_("Savolni batafsilroq yozing (kamida 30 belgi)."))
        return body

    def clean_tags(self):
        raw = self.cleaned_data.get("tags", "")
        tags = [tag.strip().lower() for tag in raw.split(",") if tag.strip()]
        tags = list(dict.fromkeys(tags))[:5]
        invalid = [tag for tag in tags if not TAG_RE.match(tag)]
        if invalid:
            raise forms.ValidationError(_("Noto‘g‘ri teg: %(tags)s") % {"tags": ", ".join(invalid)})
        return tags


class AnswerForm(forms.Form):
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 8}), label=_("Javobingiz"), min_length=20)
