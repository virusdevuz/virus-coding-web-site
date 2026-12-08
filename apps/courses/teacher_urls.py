from django.urls import path

from . import teacher_views

app_name = "teacher"

urlpatterns = [
    path("teacher/", teacher_views.dashboard, name="dashboard"),
    path("teacher/courses/new/", teacher_views.course_create, name="course_create"),
    path("teacher/courses/<uuid:submission_id>/edit/", teacher_views.course_edit, name="course_edit"),
]
