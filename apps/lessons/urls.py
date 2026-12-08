from django.urls import path

from . import views

app_name = "lessons"

urlpatterns = [
    path("lessons/<slug:course_slug>/<slug:lesson_slug>/", views.lesson_detail, name="detail"),
    path(
        "lessons/<slug:course_slug>/<slug:lesson_slug>/complete-theory/",
        views.complete_theory,
        name="complete_theory",
    ),
    path("lessons/<slug:course_slug>/<slug:lesson_slug>/tasks/", views.tasks_view, name="tasks"),
]
