from django.urls import path

from . import views

app_name = "quizzes"

urlpatterns = [
    path("lessons/<slug:course_slug>/<slug:lesson_slug>/quiz/", views.take_quiz, name="take"),
]
