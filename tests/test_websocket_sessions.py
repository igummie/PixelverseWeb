import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import WebSocketDisconnect
from modules import player_data, ws_runtime

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app


class WebSocketSessionTests(unittest.TestCase):
    def test_leaving_player_broadcast_includes_the_last_world_position(self) -> None:
        world = {
            "players": {
                "leaving": {
                    "x": 4.25,
                    "y": 2.5,
                },
            },
        }
        client = {"id": "leaving", "world_name": "start"}
        broadcast = AsyncMock()

        with patch.object(ws_runtime, "broadcast_to_world", broadcast):
            asyncio.run(ws_runtime.leave_world(client, {"start": world}))

        broadcast.assert_awaited_once_with(
            world,
            {
                "type": "player_left",
                "id": "leaving",
                "x": 4.25,
                "y": 2.5,
            },
        )
        self.assertNotIn("leaving", world["players"])
        self.assertIsNone(client["world_name"])

    def test_claim_session_replaces_before_a_world_is_joined(self) -> None:
        websocket = AsyncMock()
        websocket.receive_text.side_effect = [
            json.dumps({"type": "claim_session", "token": "valid-token"}),
            WebSocketDisconnect(),
        ]
        clients: dict[str, dict] = {}
        active_sessions: dict[tuple[str, int], str] = {}
        sent_messages: list[dict] = []

        async def authenticate_profile(_websocket, _token):
            return {"username": "player"}, ("user", 42), {"is_banned": False}

        async def claim_session(profile_identity, client_id):
            active_sessions[profile_identity] = client_id
            return True

        async def capture_message(_websocket, payload):
            sent_messages.append(payload)

        with (
            patch.object(pixelverse_app, "clients", clients),
            patch.object(pixelverse_app, "active_profile_sessions", active_sessions),
            patch.object(pixelverse_app.secrets, "token_hex", return_value="new-client"),
            patch.object(pixelverse_app, "authenticate_websocket_profile", side_effect=authenticate_profile),
            patch.object(pixelverse_app, "claim_profile_session", side_effect=claim_session) as claim,
            patch.object(pixelverse_app, "ws_send", side_effect=capture_message),
        ):
            asyncio.run(pixelverse_app.websocket_endpoint(websocket))

        claim.assert_awaited_once_with(("user", 42), "new-client")
        self.assertEqual(
            sent_messages[1:],
            [
                {
                    "type": "system_message",
                    "message": pixelverse_app.SESSION_TAKEOVER_MESSAGE,
                },
                {"type": "session_claimed"},
            ],
        )

    def test_claim_replaces_only_the_same_profile_session(self) -> None:
        old_socket = AsyncMock()
        unrelated_socket = AsyncMock()
        new_socket = AsyncMock()
        old_client = {
            "id": "old",
            "profile_type": "user",
            "profile_id": 42,
            "world_name": "start",
            "ws": old_socket,
        }
        unrelated_client = {
            "id": "other",
            "profile_type": "sbox",
            "profile_id": 42,
            "world_name": "start",
            "ws": unrelated_socket,
        }
        new_client = {
            "id": "new",
            "profile_type": "user",
            "profile_id": 42,
            "world_name": None,
            "ws": new_socket,
        }
        clients = {"old": old_client, "other": unrelated_client, "new": new_client}
        active_sessions: dict[tuple[str, int], str] = {}

        with (
            patch.object(pixelverse_app, "clients", clients),
            patch.object(pixelverse_app, "active_profile_sessions", active_sessions),
            patch.object(pixelverse_app, "leave_world", new_callable=AsyncMock) as leave_world,
        ):
            replaced = asyncio.run(pixelverse_app.claim_profile_session(("user", 42), "new"))
            pixelverse_app.release_profile_session(("user", 42), "old")

        self.assertTrue(replaced)
        leave_world.assert_awaited_once_with(old_client, pixelverse_app.world_cache)
        old_socket.close.assert_awaited_once_with(
            code=pixelverse_app.SESSION_REPLACED_CLOSE_CODE,
            reason="Logged in on another client",
        )
        unrelated_socket.close.assert_not_awaited()
        self.assertEqual(active_sessions, {("user", 42): "new"})

        with patch.object(pixelverse_app, "active_profile_sessions", active_sessions):
            pixelverse_app.release_profile_session(("user", 42), "new")
        self.assertNotIn(("user", 42), active_sessions)

    def test_claim_reports_no_replacement_for_a_first_session(self) -> None:
        new_client = {
            "id": "new",
            "profile_type": "user",
            "profile_id": 42,
            "world_name": None,
            "ws": AsyncMock(),
        }
        with (
            patch.object(pixelverse_app, "clients", {"new": new_client}),
            patch.object(pixelverse_app, "active_profile_sessions", {}),
            patch.object(pixelverse_app, "leave_world", new_callable=AsyncMock) as leave_world,
        ):
            replaced = asyncio.run(pixelverse_app.claim_profile_session(("user", 42), "new"))

        self.assertFalse(replaced)
        leave_world.assert_not_awaited()
