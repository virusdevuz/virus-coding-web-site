from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("chat/", views.chat_index, name="index"),
    path("chat/requests/", views.message_requests, name="requests"),
    path("chat/requests/start/", views.start_request, name="start_request"),
    path("chat/requests/<uuid:request_uuid>/respond/", views.respond_request, name="respond_request"),
    path("chat/room/<uuid:room_uuid>/", views.room_detail, name="room"),
    path("chat/room/<uuid:room_uuid>/send/", views.send_message_http, name="send_http"),
    path("chat/room/<uuid:room_uuid>/attach/", views.send_attachment_view, name="send_attachment"),
    path("chat/attachments/<int:attachment_id>/", views.attachment_download, name="attachment_download"),
    path("chat/messages/<uuid:message_id>/edit/", views.edit_message_view, name="edit_message"),
    path("chat/messages/<uuid:message_id>/delete/", views.delete_message_view, name="delete_message"),
    path("chat/messages/<uuid:message_id>/react/", views.react_message_view, name="react_message"),
    path("chat/messages/<uuid:message_id>/report/", views.report_message, name="report_message"),
    path("chat/block/<uuid:user_uuid>/", views.block_user_view, name="block_user"),
    path("chat/unblock/<uuid:user_uuid>/", views.unblock_user_view, name="unblock_user"),
]
