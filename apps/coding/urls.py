from django.urls import path

from . import views

app_name = "coding"

urlpatterns = [
    path("challenges/", views.challenges_list, name="challenges"),
    path("editor/", views.editor, name="playground"),
    path("editor/<uuid:task_id>/", views.editor, name="editor"),
    path("api/coding/run/", views.api_run, name="api_run"),
    path("api/coding/submit/", views.api_submit, name="api_submit"),
]
