from __future__ import annotations

from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Language(models.Model):
    code = models.CharField(max_length=12, unique=True)
    native_name = models.CharField(max_length=80)
    english_name = models.CharField(max_length=80)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "english_name"]

    def __str__(self) -> str:
        return f"{self.native_name} ({self.code})"


class TranslationEntry(models.Model):
    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="entries")
    namespace = models.CharField(max_length=80, default="ui", db_index=True)
    key = models.CharField(max_length=200)
    value = models.TextField()
    is_published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["namespace", "key"]
        constraints = [
            models.UniqueConstraint(fields=["language", "namespace", "key"], name="uniq_translation_entry")
        ]
        indexes = [models.Index(fields=["namespace", "key", "language"])]

    def __str__(self) -> str:
        return f"{self.namespace}.{self.key} [{self.language.code}]"


class ContactTranslation(models.Model):
    """Optional editable translations for marketing pages."""
    language_code = models.CharField(
        max_length=12,
        validators=[RegexValidator(r"^[a-z]{2}(-[a-z]+)?$", "Use a valid language code.")],
    )
    key = models.CharField(max_length=120)
    value = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["language_code", "key"], name="uniq_contact_translation")]

    def __str__(self) -> str:
        return f"{self.key} [{self.language_code}]"
