import asyncio
from contextlib import contextmanager
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from modules import player_data

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app
from modules.chat_commands import process_chat_command


class UserEditorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path_patch = patch.object(player_data, "DB_PATH", Path(self.temp_dir.name) / "game.db")
        self.db_path_patch.start()
        self.user_editor_pin = "test-user-editor-pin"
        self.user_editor_pin_patch = patch.object(pixelverse_app, "USER_DELETE_PIN", self.user_editor_pin)
        self.user_editor_pin_patch.start()
        self.connection_patch = patch.object(player_data, "get_db", self.open_database)
        self.connection_patch.start()
        self.app_connection_patch = patch.object(pixelverse_app, "get_db", self.open_database)
        self.app_connection_patch.start()
        player_data.initialize_db()
        self.request = Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/tools/users",
            "raw_path": b"/api/tools/users",
            "query_string": b"",
            "headers": [
                (b"x-pixelverse-user-editor-pin", self.user_editor_pin.encode()),
            ],
            "server": ("testserver", 80),
            "client": ("testclient", 1234),
        })

    def tearDown(self) -> None:
        self.app_connection_patch.stop()
        self.connection_patch.stop()
        self.user_editor_pin_patch.stop()
        self.db_path_patch.stop()
        self.temp_dir.cleanup()

    def request_with_editor_pin(self, pin: str) -> Request:
        scope = dict(self.request.scope)
        scope["headers"] = [(b"x-pixelverse-user-editor-pin", pin.encode())]
        return Request(scope)

    @contextmanager
    def open_database(self):
        connection = sqlite3.connect(Path(self.temp_dir.name) / "game.db")
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_user(self, username: str, permission_level: str = "Player", is_banned: bool = False) -> int:
        with player_data.get_db() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users
                    (username, password_hash, permission_level, is_banned, created_at)
                VALUES (?, ?, ?, ?, 1)
                """,
                (username, player_data.hash_password("pass1234"), permission_level, int(is_banned)),
            )
            return int(cursor.lastrowid)

    def create_guest(self, username: str, permission_level: str = "Player") -> int:
        with player_data.get_db() as conn:
            cursor = conn.execute(
                """
                INSERT INTO guest_profiles
                    (device_id, username, permission_level, created_at)
                VALUES (?, ?, ?, 1)
                """,
                (f"device_{username.lower()}_123", username, permission_level),
            )
            return int(cursor.lastrowid)

    def request_with_auth_cookie(self, path: str, user_id: int, username: str) -> Request:
        token = player_data.create_token(user_id, username)
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": f"/{path}",
            "raw_path": f"/{path}".encode(),
            "query_string": b"",
            "headers": [(b"cookie", f"{pixelverse_app.AUTH_SESSION_COOKIE}={token}".encode())],
            "server": ("testserver", 80),
            "client": ("testclient", 1234),
        })

    def test_lists_registered_guest_and_sbox_profiles(self) -> None:
        user_id = self.create_user("alice")
        guest_id = self.create_guest("Bob")
        sbox_profile = player_data.get_or_create_sbox_profile("123456", "Pixel Player")
        with player_data.get_db() as conn:
            conn.execute("UPDATE users SET last_login_at = 110 WHERE id = ?", (user_id,))
            conn.execute("UPDATE guest_profiles SET last_login_at = 220 WHERE id = ?", (guest_id,))
            conn.execute("UPDATE sbox_profiles SET last_login_at = 330 WHERE id = ?", (sbox_profile["id"],))
            self.assertIsNone(
                conn.execute("SELECT id FROM guest_profiles WHERE username = 'Pixel Player'").fetchone()
            )

        actor = {"permission_level": "Owner", "profile_type": None, "profile_id": None}
        with patch.object(pixelverse_app, "get_editor_actor", return_value=actor):
            result = pixelverse_app.get_user_editor_profiles(self.request)

        by_name = {profile["username"]: profile for profile in result["profiles"]}
        self.assertEqual(by_name["alice"]["id"], user_id)
        self.assertEqual(by_name["alice"]["lastLoginAt"], 110)
        self.assertEqual(by_name["alice"]["accountType"], "registered")
        self.assertEqual(by_name["Bob"]["accountType"], "guest")
        self.assertEqual(by_name["Bob"]["lastLoginAt"], 220)
        self.assertEqual(by_name["Pixel Player"]["profileType"], "sbox")
        self.assertEqual(by_name["Pixel Player"]["accountType"], "s&box")
        self.assertEqual(by_name["Pixel Player"]["lastLoginAt"], 330)
        self.assertTrue(result["canEditRoles"])
        self.assertTrue(result["canEditProfileData"])

    def test_profile_world_lists_backfill_and_track_owner_and_admin_roles(self) -> None:
        owner_id = self.create_user("world_owner")
        admin_profile = player_data.get_or_create_sbox_profile("76561198000000020", "world_admin")
        lock = {
            "owner_key": f"user:{owner_id}",
            "admins": [{
                "profile_key": f"sbox:{admin_profile['id']}",
                "username": "Builder",
            }],
        }
        with player_data.get_db() as conn:
            conn.execute(
                """
                CREATE TABLE profile_world_access (
                    profile_type TEXT NOT NULL,
                    profile_id INTEGER NOT NULL,
                    world_name TEXT NOT NULL,
                    access_role TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO worlds (name, width, height, tiles_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("legacy_world", 1, 1, json.dumps({"world_lock": lock}), 1, 1),
            )

        player_data.initialize_db()
        with player_data.get_db() as conn:
            table = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                ("profile_world_access",),
            ).fetchone()
        self.assertIsNone(table)
        with player_data.get_db() as conn:
            owner_profile = conn.execute(
                "SELECT owned_worlds_json, accessible_worlds_json FROM users WHERE id = ?",
                (owner_id,),
            ).fetchone()
            admin_profile_row = conn.execute(
                "SELECT owned_worlds_json, accessible_worlds_json FROM sbox_profiles WHERE id = ?",
                (admin_profile["id"],),
            ).fetchone()
        self.assertEqual(json.loads(owner_profile["owned_worlds_json"]), ["legacy_world"])
        self.assertEqual(json.loads(owner_profile["accessible_worlds_json"]), [])
        self.assertEqual(json.loads(admin_profile_row["owned_worlds_json"]), [])
        self.assertEqual(json.loads(admin_profile_row["accessible_worlds_json"]), ["legacy_world"])

        player_data.sync_profile_world_lists(
            "legacy_world", None, previous_world_lock=lock
        )
        with player_data.get_db() as conn:
            owner_profile = conn.execute(
                "SELECT owned_worlds_json, accessible_worlds_json FROM users WHERE id = ?",
                (owner_id,),
            ).fetchone()
            admin_profile_row = conn.execute(
                "SELECT owned_worlds_json, accessible_worlds_json FROM sbox_profiles WHERE id = ?",
                (admin_profile["id"],),
            ).fetchone()
        self.assertEqual(json.loads(owner_profile["owned_worlds_json"]), [])
        self.assertEqual(json.loads(admin_profile_row["accessible_worlds_json"]), [])

    def test_registration_and_login_record_last_login(self) -> None:
        user_id = self.create_user("existing_user")
        with player_data.get_db() as conn:
            conn.execute("UPDATE users SET last_login_at = 1 WHERE id = ?", (user_id,))

        pixelverse_app.login(
            pixelverse_app.LoginBody(username="existing_user", password="pass1234"),
            self.request,
            Response(),
        )
        with player_data.get_db() as conn:
            row = conn.execute("SELECT last_login_at FROM users WHERE id = ?", (user_id,)).fetchone()
        self.assertGreater(int(row["last_login_at"]), 1)

        result = pixelverse_app.register(
            pixelverse_app.RegisterBody(username="new_user", password="pass1234"),
            self.request,
            Response(),
        )
        with player_data.get_db() as conn:
            row = conn.execute(
                "SELECT last_login_at FROM users WHERE id = ?",
                (result["user"]["id"],),
            ).fetchone()
        self.assertGreater(int(row["last_login_at"]), 0)

    def test_owner_can_edit_sbox_profile_data_in_sbox_table(self) -> None:
        profile = player_data.get_or_create_sbox_profile("76561198000000008", "Editable Sbox")
        payload = pixelverse_app.UserEditorSaveBody(
            permissionLevel="Admin",
            nameColor="#12AB34",
            gems=640,
            inventorySlots=32,
            inventory={"block:1": 4},
        )
        actor = {"permission_level": "Owner", "profile_type": None, "profile_id": None}
        with patch.object(pixelverse_app, "get_editor_actor", return_value=actor):
            result = asyncio.run(
                pixelverse_app.save_user_editor_profile(
                    "sbox",
                    profile["id"],
                    payload,
                    self.request,
                )
            )

        self.assertEqual(result["profile"]["accountType"], "s&box")
        with player_data.get_db() as conn:
            row = conn.execute(
                "SELECT gems, inventory_slots, inventory_json FROM sbox_profiles WHERE id = ?",
                (profile["id"],),
            ).fetchone()
            self.assertIsNone(
                conn.execute("SELECT id FROM guest_profiles WHERE username = 'Editable Sbox'").fetchone()
            )
        self.assertEqual((row["gems"], row["inventory_slots"]), (640, 32))
        self.assertEqual(row["inventory_json"], '{"block:1":4}')

    def test_admin_can_assign_owner_role_to_a_non_owner_profile(self) -> None:
        user_id = self.create_user("new_owner")
        payload = pixelverse_app.UserEditorSaveBody(permissionLevel="Owner")
        actor = {"permission_level": "Admin", "profile_type": "user", "profile_id": 999}

        with patch.object(pixelverse_app, "get_editor_actor", return_value=actor):
            result = asyncio.run(
                pixelverse_app.save_user_editor_profile(
                    "user",
                    user_id,
                    payload,
                    self.request,
                )
            )

        self.assertEqual(result["profile"]["permissionLevel"], "Owner")
        with player_data.get_db() as conn:
            row = conn.execute(
                "SELECT permission_level FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        self.assertEqual(row["permission_level"], "Owner")

    def test_moderator_can_assign_roles_to_player_profiles(self) -> None:
        user_id = self.create_user("promoted_player")
        payload = pixelverse_app.UserEditorSaveBody(permissionLevel="Owner")
        actor = {"permission_level": "Mod", "profile_type": "user", "profile_id": 88}

        with patch.object(pixelverse_app, "get_editor_actor", return_value=actor):
            result = asyncio.run(
                pixelverse_app.save_user_editor_profile(
                    "user",
                    user_id,
                    payload,
                    self.request,
                )
            )

        self.assertEqual(result["profile"]["permissionLevel"], "Owner")

    def test_owner_can_edit_profile_and_banned_users_cannot_log_in(self) -> None:
        user_id = self.create_user("alice")
        actor = {"permission_level": "Owner", "profile_type": None, "profile_id": None}
        payload = pixelverse_app.UserEditorSaveBody(
            permissionLevel="Mod",
            nameColor="#12ab34",
            gems=420,
            inventorySlots=40,
            inventory={"block:1": 3, "seed:12": 2},
            isBanned=True,
        )
        with patch.object(pixelverse_app, "get_editor_actor", return_value=actor):
            result = asyncio.run(
                pixelverse_app.save_user_editor_profile("user", user_id, payload, self.request)
            )

        self.assertTrue(result["profile"]["isBanned"])
        self.assertEqual(result["profile"]["nameColor"], "#12AB34")
        self.assertEqual(result["profile"]["inventory"], [
            {"itemType": "block", "itemId": 1, "count": 3},
            {"itemType": "seed", "itemId": 12, "count": 2},
        ])
        with player_data.get_db() as conn:
            row = conn.execute("SELECT gems, inventory_slots FROM users WHERE id = ?", (user_id,)).fetchone()
        self.assertEqual((row["gems"], row["inventory_slots"]), (420, 40))

        with self.assertRaises(HTTPException) as error:
            pixelverse_app.login(
                pixelverse_app.LoginBody(username="alice", password="pass1234"),
                self.request,
                Response(),
            )
        self.assertEqual(error.exception.status_code, 403)

    def test_owner_deletion_requires_pin_and_disconnects_registered_account(self) -> None:
        user_id = self.create_user("delete_me")
        actor = {"permission_level": "Owner", "profile_type": "user", "profile_id": 999}
        client = {
            "profile_type": "user",
            "profile_id": user_id,
            "world_name": "start",
            "ws": AsyncMock(),
        }
        with (
            patch.object(pixelverse_app, "get_editor_actor", return_value=actor),
            patch.object(pixelverse_app, "clients", {"client-1": client}),
            patch.object(pixelverse_app, "leave_world", new_callable=AsyncMock) as leave_world,
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(pixelverse_app.delete_user_editor_profile(
                    "user",
                    user_id,
                    self.request_with_editor_pin("wrong"),
                ))
            self.assertEqual(error.exception.status_code, 403)
            with player_data.get_db() as conn:
                self.assertIsNotNone(conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone())

            result = asyncio.run(pixelverse_app.delete_user_editor_profile(
                "user",
                user_id,
                self.request,
            ))

        self.assertTrue(result["deleted"])
        leave_world.assert_awaited_once_with(client, pixelverse_app.world_cache)
        client["ws"].close.assert_awaited_once_with(code=4004, reason="Account deleted")
        with player_data.get_db() as conn:
            self.assertIsNone(conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone())

    def test_owner_deletion_removes_guest_without_affecting_sbox_profile(self) -> None:
        guest_id = self.create_guest("delete_guest")
        sbox_profile = player_data.get_or_create_sbox_profile("987654", "Sbox Delete Test")
        actor = {"permission_level": "Owner", "profile_type": None, "profile_id": None}
        with patch.object(pixelverse_app, "get_editor_actor", return_value=actor):
            result = asyncio.run(pixelverse_app.delete_user_editor_profile(
                "guest",
                guest_id,
                self.request,
            ))

        self.assertTrue(result["deleted"])
        with player_data.get_db() as conn:
            self.assertIsNone(conn.execute("SELECT id FROM guest_profiles WHERE id = ?", (guest_id,)).fetchone())
            self.assertIsNotNone(conn.execute(
                "SELECT id FROM sbox_profiles WHERE id = ?",
                (sbox_profile["id"],),
            ).fetchone())

    def test_guest_purge_uses_server_connection_age_and_excludes_sbox_owner_and_online(self) -> None:
        now = int(time.time())
        with player_data.get_db() as conn:
            guest_columns = {row["name"] for row in conn.execute("PRAGMA table_info(guest_profiles)")}
            user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        self.assertIn("last_connected_at", guest_columns)
        self.assertNotIn("last_connected_at", user_columns)

        stale_id = self.create_guest("stale_guest")
        stale_login_id = self.create_guest("stale_login_guest")
        recent_id = self.create_guest("recent_guest")
        owner_id = self.create_guest("guest_owner", permission_level="Owner")
        online_id = self.create_guest("online_guest")
        sbox_profile = player_data.get_or_create_sbox_profile("123789", "Sbox Purge Test")
        with player_data.get_db() as conn:
            for profile_id in (stale_id, owner_id, online_id):
                conn.execute(
                    "UPDATE guest_profiles SET last_connected_at = ? WHERE id = ?",
                    (now - 40 * 24 * 60 * 60, profile_id),
                )
            conn.execute(
                """
                UPDATE guest_profiles
                SET last_connected_at = ?, last_login_at = 1
                WHERE id = ?
                """,
                (now, stale_login_id),
            )
        player_data.record_guest_login(recent_id, now - 10 * 24 * 60 * 60)
        actor = {"permission_level": "Owner", "profile_type": None, "profile_id": None}
        online_client = {"profile_type": "guest", "profile_id": online_id, "world_name": "start"}
        with (
            patch.object(pixelverse_app, "get_editor_actor", return_value=actor),
            patch.object(pixelverse_app, "clients", {"online": online_client}),
        ):
            preview = pixelverse_app.preview_inactive_guest_purge(self.request, inactiveDays=30)
            self.assertEqual(preview["eligibleCount"], 2)

            with self.assertRaises(HTTPException) as error:
                pixelverse_app.purge_inactive_guest_profiles(
                    pixelverse_app.PurgeGuestProfilesBody(inactiveDays=30, expectedCount=2),
                    self.request_with_editor_pin("incorrect"),
                )
            self.assertEqual(error.exception.status_code, 403)
            with self.assertRaises(HTTPException) as error:
                pixelverse_app.purge_inactive_guest_profiles(
                    pixelverse_app.PurgeGuestProfilesBody(inactiveDays=30, expectedCount=3),
                    self.request,
                )
            self.assertEqual(error.exception.status_code, 409)
            result = pixelverse_app.purge_inactive_guest_profiles(
                pixelverse_app.PurgeGuestProfilesBody(inactiveDays=30, expectedCount=2),
                self.request,
            )

        self.assertEqual(result["deletedCount"], 2)
        with player_data.get_db() as conn:
            rows = conn.execute(
                "SELECT id, last_connected_at FROM guest_profiles ORDER BY id"
            ).fetchall()
            remaining_ids = {int(row["id"]) for row in rows}
            recent_row = conn.execute(
                "SELECT last_connected_at FROM guest_profiles WHERE id = ?",
                (recent_id,),
            ).fetchone()
        self.assertNotIn(stale_id, remaining_ids)
        self.assertNotIn(stale_login_id, remaining_ids)
        self.assertTrue({recent_id, owner_id, online_id}.issubset(remaining_ids))
        with player_data.get_db() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT id FROM sbox_profiles WHERE id = ?", (sbox_profile["id"],)).fetchone()
            )
            self.assertIsNone(
                conn.execute("SELECT id FROM guest_profiles WHERE username = 'Sbox Purge Test'").fetchone()
            )
        self.assertEqual(int(recent_row["last_connected_at"]), now - 10 * 24 * 60 * 60)

    def test_guest_login_records_server_connection_without_joining_world(self) -> None:
        device_id = "guest_connect_device_1234"
        player_data.get_or_create_guest_profile(device_id)
        with player_data.get_db() as conn:
            conn.execute(
                """
                UPDATE guest_profiles
                SET last_connected_at = 1, last_login_at = 1
                WHERE device_id = ?
                """,
                (device_id,),
            )
        response = Response()
        result = pixelverse_app.guest_login(
            pixelverse_app.GuestLoginBody(deviceId=device_id),
            self.request,
            response,
        )
        self.assertTrue(result["token"])
        with player_data.get_db() as conn:
            row = conn.execute(
                "SELECT last_connected_at, last_login_at FROM guest_profiles WHERE device_id = ?",
                (device_id,),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertGreater(int(row["last_connected_at"]), 0)
        self.assertGreater(int(row["last_login_at"]), 1)

    def test_deletion_is_owner_only_and_owner_profiles_are_protected(self) -> None:
        player_id = self.create_user("keep_player")
        owner_id = self.create_user("keep_owner", permission_level="Owner")
        with patch.object(pixelverse_app, "get_editor_actor", return_value={
            "permission_level": "Admin",
            "profile_type": "user",
            "profile_id": 999,
        }):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(pixelverse_app.delete_user_editor_profile(
                    "user",
                    player_id,
                    self.request,
                ))
            self.assertEqual(error.exception.status_code, 403)
            with self.assertRaises(HTTPException) as error:
                pixelverse_app.preview_inactive_guest_purge(self.request, inactiveDays=30)
            self.assertEqual(error.exception.status_code, 403)
            with self.assertRaises(HTTPException) as error:
                pixelverse_app.purge_inactive_guest_profiles(
                    pixelverse_app.PurgeGuestProfilesBody(inactiveDays=30, expectedCount=0),
                    self.request,
                )
            self.assertEqual(error.exception.status_code, 403)

        with patch.object(pixelverse_app, "get_editor_actor", return_value={
            "permission_level": "Owner",
            "profile_type": "user",
            "profile_id": 999,
        }):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(pixelverse_app.delete_user_editor_profile(
                    "user",
                    owner_id,
                    self.request,
                ))
            self.assertEqual(error.exception.status_code, 403)
        with player_data.get_db() as conn:
            self.assertIsNotNone(conn.execute("SELECT id FROM users WHERE id = ?", (player_id,)).fetchone())
            self.assertIsNotNone(conn.execute("SELECT id FROM users WHERE id = ?", (owner_id,)).fetchone())

    def test_user_editor_pin_allows_guest_to_edit_owner_and_assign_roles(self) -> None:
        owner_id = self.create_user("Owner", permission_level="Owner")
        guest_actor = {"permission_level": "Player", "profile_type": "guest", "profile_id": 77}
        with patch.object(pixelverse_app, "get_editor_actor", return_value=guest_actor):
            with self.assertRaises(HTTPException) as error:
                pixelverse_app.get_user_editor_profiles(
                    self.request_with_editor_pin("wrong")
                )
            self.assertEqual(error.exception.status_code, 403)
            with patch.object(pixelverse_app, "USER_DELETE_PIN", ""):
                with self.assertRaises(HTTPException) as error:
                    pixelverse_app.get_user_editor_profiles(self.request)
                self.assertEqual(error.exception.status_code, 503)

            listing = pixelverse_app.get_user_editor_profiles(self.request)
            self.assertTrue(listing["canEditRoles"])
            self.assertTrue(listing["canEditProfileData"])
            with self.assertRaises(HTTPException) as error:
                asyncio.run(pixelverse_app.save_user_editor_profile(
                    "user",
                    owner_id,
                    pixelverse_app.UserEditorSaveBody(
                        permissionLevel="Admin",
                        gems=100,
                        inventory={"block:1": 4, "seed:12": 3},
                    ),
                    self.request_with_editor_pin("wrong"),
                ))
            self.assertEqual(error.exception.status_code, 403)

            result = asyncio.run(pixelverse_app.save_user_editor_profile(
                "user",
                owner_id,
                pixelverse_app.UserEditorSaveBody(
                    permissionLevel="Admin",
                    gems=100,
                    inventory={"block:1": 4, "seed:12": 3},
                ),
                self.request,
            ))
        self.assertEqual(result["profile"]["permissionLevel"], "Admin")
        self.assertEqual(result["profile"]["gems"], 100)
        self.assertEqual(result["profile"]["inventory"], [
            {"itemType": "block", "itemId": 1, "count": 4},
            {"itemType": "seed", "itemId": 12, "count": 3},
        ])

    def test_player_cannot_use_admin_commands(self) -> None:
        world = {
            "weather": 1,
            "width": 5,
            "height": 5,
            "players": {"player": {"permission_level": "Player"}},
        }
        denied = process_chat_command(
            raw_message="/weather 2",
            client_id="player",
            client_username="Player",
            world=world,
            permission_level="Player",
        )
        allowed = process_chat_command(
            raw_message="/weather 2",
            client_id="player",
            client_username="Player",
            world=world,
            permission_level="Admin",
        )
        self.assertIn("requires Admin", denied["sender_message"])
        self.assertEqual(allowed["weather_change"], 2)

    def test_user_editor_page_requires_login_but_not_a_role_level(self) -> None:
        player_id = self.create_user("player")
        mod_id = self.create_user("moderator", "Mod")
        admin_id = self.create_user("admin", "Admin")

        async def next_response(_request):
            return Response("ok")

        player_response = asyncio.run(pixelverse_app.protect_dev_tools(
            self.request_with_auth_cookie("api/tools/users", player_id, "player"),
            next_response,
        ))
        mod_user_editor = asyncio.run(pixelverse_app.protect_dev_tools(
            self.request_with_auth_cookie("api/tools/users", mod_id, "moderator"),
            next_response,
        ))
        mod_world_editor = asyncio.run(pixelverse_app.protect_dev_tools(
            self.request_with_auth_cookie("api/tools/worlds/editor-list", mod_id, "moderator"),
            next_response,
        ))
        admin_world_editor = asyncio.run(pixelverse_app.protect_dev_tools(
            self.request_with_auth_cookie("api/tools/worlds/editor-list", admin_id, "admin"),
            next_response,
        ))

        self.assertEqual(player_response.status_code, 200)
        self.assertEqual(mod_user_editor.status_code, 200)
        self.assertEqual(mod_world_editor.status_code, 403)
        self.assertEqual(admin_world_editor.status_code, 200)


if __name__ == "__main__":
    unittest.main()
