from __future__ import annotations

from django import forms

from apps.coding.models import CodingTask
from apps.courses.models import Course
from apps.lessons.models import Lesson
from apps.quizzes.models import Quiz

from .models import Assignment, AssignmentTemplate, ClassAnnouncement, ClassGroup


class ClassGroupForm(forms.ModelForm):
    class Meta:
        model = ClassGroup
        fields = ["name", "description", "course"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }


class JoinClassForm(forms.Form):
    invite_code = forms.CharField(max_length=12, label="Taklif kodi")


class AssignmentForm(forms.ModelForm):
    template = forms.ModelChoiceField(
        queryset=AssignmentTemplate.objects.none(),
        required=False,
        label="Shablon",
    )

    class Meta:
        model = Assignment
        fields = [
            "title",
            "instructions",
            "kind",
            "course",
            "lesson",
            "quiz",
            "coding_task",
            "due_at",
            "max_score",
            "is_published",
        ]
        widgets = {
            "instructions": forms.Textarea(attrs={"rows": 6}),
            "due_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        teacher_uuid = kwargs.pop("teacher_uuid", None)
        super().__init__(*args, **kwargs)
        if teacher_uuid:
            self.fields["template"].queryset = AssignmentTemplate.objects.filter(
                teacher_uuid=teacher_uuid
            )
        self.fields["due_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"]
        self.fields["quiz"].queryset = Quiz.objects.all()[:500]
        self.fields["lesson"].queryset = Lesson.objects.select_related("course").all()[:1000]
        self.fields["coding_task"].queryset = CodingTask.objects.all()[:500]

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        target = {
            Assignment.Kind.LESSON: cleaned.get("lesson"),
            Assignment.Kind.QUIZ: cleaned.get("quiz"),
            Assignment.Kind.CODING: cleaned.get("coding_task"),
        }.get(kind)
        if kind != Assignment.Kind.CUSTOM and not target:
            raise forms.ValidationError("Tanlangan topshiriq turi uchun resurs biriktirilishi kerak.")
        return cleaned


class AssignmentTemplateForm(forms.ModelForm):
    class Meta:
        model = AssignmentTemplate
        fields = ["title", "instructions", "kind", "max_score"]
        widgets = {"instructions": forms.Textarea(attrs={"rows": 4})}


class SubmissionForm(forms.Form):
    answer_text = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 12}),
        max_length=20000,
        label="Javob yoki kod",
    )


class GradeForm(forms.Form):
    score = forms.IntegerField(min_value=0, max_value=100, label="Baho")
    teacher_comment = forms.CharField(
        required=False,
        max_length=4000,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Izoh",
    )


class ClassAnnouncementForm(forms.ModelForm):
    class Meta:
        model = ClassAnnouncement
        fields = ["title", "body", "is_pinned"]
        widgets = {"body": forms.Textarea(attrs={"rows": 5})}
