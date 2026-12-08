from django.urls import path

from . import views

app_name = "certificates"

urlpatterns = [
    path("certificates/", views.certificate_list, name="list"),
    path("certificates/verify/<uuid:certificate_id>/", views.verify, name="verify"),
    path("certificates/<uuid:certificate_id>/download/", views.certificate_download, name="download"),
]
