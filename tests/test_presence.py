from __future__ import annotations

import asyncio
import json
from urllib.parse import parse_qs, urlsplit

from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from channels.routing import URLRouter
from django.contrib.auth.models import AnonymousUser
from django.test import override_settings
from django.urls import reverse

from apps.presence.routing import websocket_urlpatterns
from apps.presence.services import (
    connect,
    disconnect,
    forget_user,
    guest_presence_id,
    reset_presence_state,
    snapshot,
    user_presence_id,
)

from .base import DualDBTestCase, make_user


@override_settings(PRESENCE_BACKEND="memory")
class PresenceServiceTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        reset_presence_state()

    def test_guest_tabs_are_counted_once_and_close_is_immediate(self):
        presence_id = guest_presence_id("a" * 32)
        self.assertIsNotNone(connect(presence_id, "guest", {"short_id": "aaaa"}))
        self.assertIsNotNone(connect(presence_id, "guest", {"short_id": "aaaa"}))
        current = snapshot()
        self.assertEqual(current["total"], 1)
        self.assertEqual(current["guests"], 1)
        self.assertTrue(current["available"])
        self.assertEqual(current["unique_today"], 1)
        self.assertEqual(current["peak_today"], 1)
        self.assertFalse(disconnect(presence_id))
        self.assertEqual(snapshot()["total"], 1)
        self.assertTrue(disconnect(presence_id))
        self.assertEqual(snapshot()["total"], 0)

    def test_registered_and_guest_counts_are_separate(self):
        user = make_user(username="presence_user")
        connect(
            user_presence_id(user.uuid),
            "user",
            {"username": user.username, "display_name": user.display_name},
        )
        connect(guest_presence_id("b" * 32), "guest", {"short_id": "bbbb"})
        current = snapshot()
        self.assertEqual(current["total"], 2)
        self.assertEqual(current["registered"], 1)
        self.assertEqual(current["guests"], 1)
        self.assertEqual(current["unique_today"], 2)
        self.assertEqual(current["peak_today"], 2)
        self.assertEqual(current["users"][0]["username"], user.username)

    def test_heartbeat_ttl_expires_without_a_close(self):
        presence_id = guest_presence_id("c" * 32)
        self.assertIsNotNone(connect(presence_id, "guest", {"short_id": "cccc"}, now=1000))
        self.assertEqual(snapshot(now=1029)["total"], 1)
        self.assertEqual(snapshot(now=1031)["total"], 0)

    def test_forget_user_removes_and_temporarily_blocks_reconnect(self):
        user = make_user(username="presence_deleted")
        presence_id = user_presence_id(user.uuid)
        connect(presence_id, "user", {"username": user.username})
        self.assertTrue(forget_user(user.uuid))
        self.assertEqual(snapshot()["total"], 0)
        self.assertIsNone(
            connect(presence_id, "user", {"username": user.username})
        )

    def test_reset_clears_state(self):
        connect(guest_presence_id("d" * 32), "guest", {"short_id": "dddd"})
        self.assertEqual(snapshot()["total"], 1)
        reset_presence_state()
        self.assertEqual(snapshot()["total"], 0)

    def test_asgi_lifespan_does_not_clear_presence_for_other_workers(self):
        from unittest.mock import patch

        from config.asgi import lifespan

        connect(guest_presence_id("9" * 32), "guest", {"short_id": "9999"})
        self.assertEqual(snapshot()["total"], 1)

        async def no_keepalive():
            return

        async def scenario():
            for _ in range(2):  # simulate a second worker/container restarting
                messages = iter(
                    [
                        {"type": "lifespan.startup"},
                        {"type": "lifespan.shutdown"},
                    ]
                )
                sent = []

                async def receive():
                    return next(messages)

                async def send(message):
                    sent.append(message)

                with patch("config.asgi._keepalive_loop", new=no_keepalive):
                    await lifespan({}, receive, send)
                self.assertEqual(sent[0]["type"], "lifespan.startup.complete")
                self.assertEqual(sent[-1]["type"], "lifespan.shutdown.complete")
                self.assertEqual(snapshot()["total"], 1)

        async_to_sync(scenario)()
        self.assertEqual(snapshot()["total"], 1)

    def test_disconnecting_one_user_keeps_other_users_presence(self):
        first = guest_presence_id("7" * 32)
        second = guest_presence_id("8" * 32)
        connect(first, "guest", {"short_id": "7777"})
        connect(second, "guest", {"short_id": "8888"})
        self.assertEqual(snapshot()["total"], 2)
        self.assertTrue(disconnect(first))
        current = snapshot()
        self.assertEqual(current["total"], 1)
        self.assertEqual(current["users"][0]["short_id"], "8888")

    def test_account_delete_signal_removes_presence(self):
        user = make_user(username="presence_delete_signal")
        connect(user_presence_id(user.uuid), "user", {"username": user.username})
        self.assertEqual(snapshot()["total"], 1)
        user.delete(using="auth")
        self.assertEqual(snapshot()["total"], 0)


@override_settings(PRESENCE_BACKEND="memory")
class PresenceWebSocketTests(DualDBTestCase):
    def setUp(self):
        super().setUp()
        reset_presence_state()

    async def _connect(self, path: str, user=None):
        from urllib.parse import parse_qs, urlsplit

        split = urlsplit(path)
        headers = [
            (b"origin", b"http://testserver"),
            (b"host", b"testserver"),
        ]
        scope = {
            "type": "websocket",
            "path": split.path,
            "raw_path": split.path.encode(),
            "query_string": split.query.encode(),
            "headers": headers,
            "subprotocols": [],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "query": parse_qs(split.query),
            "user": user or AnonymousUser(),
        }
        router = URLRouter(websocket_urlpatterns)
        communicator = ApplicationCommunicator(router, scope)
        await communicator.send_input({"type": "websocket.connect"})
        message = await communicator.receive_output(timeout=3)
        return communicator, message["type"] == "websocket.accept"

    async def _receive_json(self, communicator, timeout: float = 3):
        message = await communicator.receive_output(timeout=timeout)
        if message["type"] != "websocket.send":
            raise AssertionError(f"Unexpected websocket output: {message['type']}")
        return json.loads(message["text"])

    async def _disconnect(self, communicator):
        await communicator.send_input({"type": "websocket.disconnect", "code": 1000})
        await communicator.wait(timeout=3)

    def test_two_tabs_for_one_guest_are_deduplicated_over_websocket(self):
        async def scenario():
            first, connected = await self._connect(
                "/ws/presence/?guest_id=" + "e" * 32
            )
            self.assertTrue(connected)
            await self._receive_json(first)
            second, connected = await self._connect(
                "/ws/presence/?guest_id=" + "e" * 32
            )
            self.assertTrue(connected)
            await self._receive_json(second)
            current = snapshot()
            self.assertEqual(current["total"], 1)
            self.assertEqual(current["guests"], 1)
            await self._disconnect(first)
            await asyncio.sleep(0.1)
            self.assertEqual(snapshot()["total"], 1)
            await self._disconnect(second)
            await asyncio.sleep(0.1)
            self.assertEqual(snapshot()["total"], 0)

        async_to_sync(scenario)()

    def test_admin_receives_live_updates_and_nonstaff_is_rejected(self):
        admin = make_user(
            username="presence_admin",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )
        regular = make_user(username="presence_regular")

        async def scenario():
            admin_socket, connected = await self._connect(
                "/ws/admin/presence/", admin
            )
            self.assertTrue(connected)
            initial = await self._receive_json(admin_socket)
            self.assertEqual(initial["event"], "presence")
            self.assertEqual(initial["data"]["total"], 0)

            guest, guest_connected = await self._connect(
                "/ws/presence/?guest_id=" + "f" * 32
            )
            self.assertTrue(guest_connected)
            await self._receive_json(guest)
            update = await self._receive_json(admin_socket)
            self.assertEqual(update["event"], "presence")
            self.assertGreaterEqual(update["data"]["guests"], 1)

            await self._disconnect(guest)
            await self._disconnect(admin_socket)

            rejected, connected = await self._connect(
                "/ws/admin/presence/", regular
            )
            self.assertFalse(connected)

        async_to_sync(scenario)()

    def test_heartbeat_keeps_presence_alive_without_duplicate(self):
        async def scenario():
            socket, connected = await self._connect(
                "/ws/presence/?guest_id=" + "1" * 32
            )
            self.assertTrue(connected)
            await self._receive_json(socket)
            await socket.send_input(
                {"type": "websocket.receive", "text": json.dumps({"type": "heartbeat"})}
            )
            pong = await self._receive_json(socket)
            self.assertEqual(pong["event"], "pong")
            self.assertEqual(snapshot()["total"], 1)
            await self._disconnect(socket)

        async_to_sync(scenario)()

    def test_admin_page_and_base_page_expose_presence_surfaces(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'data-presence-ws="/ws/presence/"')

        present_user = make_user(username="presence_visible_user")
        connect(
            user_presence_id(present_user.uuid),
            "user",
            {
                "username": present_user.username,
                "display_name": present_user.display_name,
                "avatar": "https://example.com/presence.png",
            },
        )
        admin = make_user(
            username="presence_admin_page",
            role="administrator",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(admin)
        response = self.client.get(reverse("control_panel:overview"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Onlayn foydalanuvchilar")
        self.assertContains(response, "data-presence-admin")
        self.assertContains(response, "/ws/admin/presence/")
        self.assertContains(response, "data-presence-unique")
        self.assertContains(response, "data-presence-peak")
        self.assertContains(response, "data-presence-search")
        self.assertContains(response, present_user.username)
        self.assertContains(response, "https://example.com/presence.png")
