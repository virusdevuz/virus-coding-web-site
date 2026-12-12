from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("api/analytics/pwa/", views.pwa_event, name="pwa_event"),
]
