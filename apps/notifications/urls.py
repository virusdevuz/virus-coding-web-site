from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("notifications/", views.notification_list, name="list"),
    path("notifications/<uuid:notification_id>/read/", views.mark_read, name="mark_read"),
    path("notifications/<uuid:notification_id>/open/", views.open_notification, name="open"),
    path("notifications/read-all/", views.mark_all, name="mark_all"),
    path("api/notifications/unread/", views.unread_api, name="unread_api"),
]
