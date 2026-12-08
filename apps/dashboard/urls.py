from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("dashboard/", views.dashboard_home, name="home"),
    path("profile/<str:username>/", views.public_profile, name="profile"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/sessions/", views.sessions_view, name="sessions"),
    path("settings/sessions/<str:session_key>/revoke/", views.revoke_session, name="revoke_session"),
]
