from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _


class ContactForm(forms.Form):
    name = forms.CharField(max_length=120, label=_("Ism"))
    email = forms.EmailField(label=_("Email"))
    subject = forms.CharField(max_length=200, label=_("Mavzu"))
    message = forms.CharField(max_length=5000, widget=forms.Textarea, label=_("Xabar"))
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError(_("Spam aniqlandi."))
        return ""
