from __future__ import annotations

from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from django.test import SimpleTestCase

from .base import DualDBTestCase


class WebSocketHandshakeTests(SimpleTestCase):
    def test_anonymous_websocket_is_rejected(self):
        from config.asgi import application

        async def scenario():
            scope = {
                "type": "websocket",
                "path": "/ws/chat/general/",
                "raw_path": b"/ws/chat/general/",
                "query_string": b"",
                "headers": [(b"origin", b"http://testserver"), (b"host", b"testserver")],
                "subprotocols": [],
                "server": ("testserver", 80),
                "client": ("127.0.0.1", 12345),
            }
            communicator = ApplicationCommunicator(application, scope)
            await communicator.send_input({"type": "websocket.connect"})
            message = await communicator.receive_output(timeout=3)
            return message

        message = async_to_sync(scenario)()
        self.assertEqual(message["type"], "websocket.close")
        self.assertEqual(message["code"], 4401)


class WebSocketPermissionTests(DualDBTestCase):
    def test_authenticated_private_room_permission_policy(self):
        from apps.chat.models import ChatRoom
        from apps.chat.services import can_access_room

        from .base import make_user

        owner = make_user(username="ws_owner")
        stranger = make_user(username="ws_stranger")
        room = ChatRoom.objects.create(slug="ws-private", name="Private", kind=ChatRoom.Kind.PRIVATE)
        self.assertFalse(can_access_room(owner, room))
        self.assertFalse(can_access_room(stranger, room))
