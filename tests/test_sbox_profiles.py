import asyncio
import asyncio
from contextlib import contextmanager
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import player_data
from starlette.requests import Request
from starlette.responses import Response

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app


class SboxProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "game.db"
        self.database_patch = patch.object(player_data, "DB_PATH", self.database_path)
        self.database_patch.start()
        self.connection_patch = patch.object(player_data, "get_db", self.open_database)
        self.connection_patch.start()
        player_data.initialize_db()

    def tearDown(self) -> None:
        self.connection_patch.stop()
        self.database_patch.stop()
        self.temp_dir.cleanup()

    @contextmanager
    def open_database(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def test_sbox_profile_is_stable_and_keeps_inventory(self) -> None:
        first = player_data.get_or_create_sbox_profile("76561198000000001", "Pixel Player")
        player_data.set_sbox_profile_inventory(first["id"], {"block:1": 5})
        player_data.set_sbox_profile_gems(first["id"], 75)
        player_data.set_sbox_profile_inventory_slots(first["id"], 30)

        second = player_data.get_or_create_sbox_profile("76561198000000001", "Updated Name")

        self.assertEqual(second["id"], first["id"])
        self.assertEqual(second["username"], "Updated Name")
        self.assertEqual(
            player_data.get_sbox_profile_inventory(second["id"]),
            {"block:1": 5},
        )
        self.assertEqual(player_data.get_sbox_profile_gems(second["id"]), 75)
        self.assertEqual(player_data.get_sbox_profile_inventory_slots(second["id"]), 30)

    def test_sbox_profile_is_not_stored_in_guest_profiles(self) -> None:
        platform_profile = player_data.get_or_create_sbox_profile("76561198000000002", "Player")
        guest_profile = player_data.get_or_create_guest_profile("a" * 32)

        self.assertIsNotNone(guest_profile)
        with player_data.get_db() as conn:
            sbox_in_guest_table = conn.execute(
                "SELECT id FROM guest_profiles WHERE username = ?",
                (platform_profile["username"],),
            ).fetchone()
            sbox_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(sbox_profiles)")
            }
        self.assertIsNone(sbox_in_guest_table)
        self.assertNotIn("guest_profile_id", sbox_columns)

    def test_skin_color_is_validated_and_persisted_for_every_profile_type(self) -> None:
        with player_data.get_db() as conn:
            user_cursor = conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                ("SkinColorUser", "test-hash", 1),
            )
            user_id = int(user_cursor.lastrowid)
        guest_profile = player_data.get_or_create_guest_profile("b" * 32)
        sbox_profile = player_data.get_or_create_sbox_profile("76561198000000008", "SkinColorSbox")
        profiles = (
            ("user", user_id),
            ("guest", int(guest_profile["id"])),
            ("sbox", int(sbox_profile["id"])),
        )

        for profile_type, profile_id in profiles:
            self.assertEqual(
                player_data.get_profile_access(profile_type, profile_id)["skin_color"],
                player_data.DEFAULT_SKIN_COLOR,
            )
            self.assertEqual(
                player_data.set_profile_skin_color(profile_type, profile_id, "#ab12CD"),
                "#AB12CD",
            )
            self.assertEqual(
                player_data.get_profile_access(profile_type, profile_id)["skin_color"],
                "#AB12CD",
            )

        with self.assertRaises(ValueError):
            player_data.set_profile_skin_color("user", profiles[0][1], "red")

    def test_world_profile_updates_include_skin_color(self) -> None:
        world = {
            "players": {
                "player-1": {
                    "id": "player-1",
                    "username": "Pixel Player",
                    "permission_level": "Player",
                    "profile_skin_color": "#AB12CD",
                    "skin_color": "#AB12CD",
                },
            },
        }

        updates = pixelverse_app.update_world_player_roles(world)

        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0]["skinColor"], "#AB12CD")

    def test_legacy_sbox_profiles_move_data_out_of_guest_profiles(self) -> None:
        profile = player_data.get_or_create_guest_profile("legacy_sbox_device_1234")
        profile_id = int(profile["id"])
        with player_data.get_db() as conn:
            conn.execute(
                """
                UPDATE guest_profiles
                SET username = 'Legacy Sbox', gems = 420, inventory_json = '{"block:1":5}',
                    inventory_slots = 36, permission_level = 'Admin', name_color = '#123456',
                    skin_color = '#aabbcc', is_banned = 1, last_login_at = 12345
                WHERE id = ?
                """,
                (profile_id,),
            )
            conn.execute("DROP TABLE sbox_profiles")
            conn.execute(
                """
                CREATE TABLE sbox_profiles (
                    steam_id TEXT PRIMARY KEY,
                    guest_profile_id INTEGER NOT NULL UNIQUE,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT INTO sbox_profiles (steam_id, guest_profile_id, created_at) VALUES (?, ?, ?)",
                ("76561198000000007", profile_id, 1),
            )

        player_data.initialize_db()

        with player_data.get_db() as conn:
            migrated = conn.execute(
                """
                SELECT id, steam_id, username, gems, inventory_json, inventory_slots,
                       permission_level, name_color, skin_color, is_banned, last_login_at
                FROM sbox_profiles WHERE steam_id = ?
                """,
                ("76561198000000007",),
            ).fetchone()
            old_guest = conn.execute(
                "SELECT id FROM guest_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
            sbox_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(sbox_profiles)")
            }
        self.assertIsNotNone(migrated)
        self.assertEqual(int(migrated["id"]), profile_id)
        self.assertEqual(migrated["username"], "Legacy Sbox")
        self.assertEqual(int(migrated["gems"]), 420)
        self.assertEqual(migrated["inventory_json"], '{"block:1":5}')
        self.assertEqual(int(migrated["inventory_slots"]), 36)
        self.assertEqual(migrated["permission_level"], "Admin")
        self.assertEqual(migrated["name_color"], "#123456")
        self.assertEqual(migrated["skin_color"], "#aabbcc")
        self.assertEqual(int(migrated["is_banned"]), 1)
        self.assertEqual(int(migrated["last_login_at"]), 12345)
        self.assertIsNone(old_guest)
        self.assertNotIn("guest_profile_id", sbox_columns)
        self.assertEqual(
            pixelverse_app.get_token_profile({
                "sub": -(1_000_000 + profile_id),
                "guestProfileId": profile_id,
                "sboxSteamId": "76561198000000007",
            }),
            ("sbox", profile_id),
        )

    def test_sbox_login_records_time_on_sbox_profile(self) -> None:
        payload = pixelverse_app.SboxLoginBody(
            steamId="76561198000000006",
            token="valid-token",
            displayName="Pixel Player",
        )
        request = Request({
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/auth/sbox",
            "raw_path": b"/api/auth/sbox",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("testclient", 1234),
        })
        with patch.object(pixelverse_app, "validate_sbox_auth_token", return_value=True):
            result = asyncio.run(pixelverse_app.sbox_login(payload, request, Response()))

        with player_data.get_db() as conn:
            row = conn.execute(
                """
                SELECT id, last_login_at
                FROM sbox_profiles
                WHERE steam_id = ?
                """,
                ("76561198000000006",),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertGreater(int(row["last_login_at"]), 0)
        self.assertEqual(
            pixelverse_app.get_token_profile(pixelverse_app.parse_token(result["token"])),
            ("sbox", int(row["id"])),
        )


class SboxAuthenticationTests(unittest.TestCase):
    class Response:
        status = 200

        def __init__(self, steam_id: str) -> None:
            self.steam_id = steam_id

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"Status": "ok", "SteamId": int(self.steam_id)}).encode("utf-8")

    def test_auth_token_must_be_verified_for_the_claimed_steam_id(self) -> None:
        with patch.object(
            pixelverse_app.urllib.request,
            "urlopen",
            return_value=self.Response("76561198000000003"),
        ):
            self.assertTrue(
                pixelverse_app.validate_sbox_auth_token(
                    "76561198000000003",
                    "valid-token",
                )
            )
            self.assertFalse(
                pixelverse_app.validate_sbox_auth_token(
                    "76561198000000004",
                    "valid-token",
                )
            )

    def test_login_issues_separate_sbox_profile_claims(self) -> None:
        payload = pixelverse_app.SboxLoginBody(
            steamId="76561198000000005",
            token="valid-token",
            displayName="Pixel Player",
        )
        profile = {"id": 42, "username": "Pixel Player"}

        with (
            patch.object(pixelverse_app, "validate_sbox_auth_token", return_value=True),
            patch.object(pixelverse_app, "get_or_create_sbox_profile", return_value=profile),
            patch.object(pixelverse_app, "record_sbox_login") as record_sbox_login,
            patch.object(pixelverse_app, "get_profile_access", return_value={
                "permission_level": "Player",
                "name_color": "#FFFFFF",
                "is_banned": False,
            }) as get_profile_access,
        ):
            request = Request({
                "type": "http",
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": "/api/auth/sbox",
                "raw_path": b"/api/auth/sbox",
                "query_string": b"",
                "headers": [],
                "server": ("testserver", 80),
                "client": ("testclient", 1234),
            })
            result = asyncio.run(pixelverse_app.sbox_login(payload, request, Response()))

        claims = pixelverse_app.parse_token(result["token"])
        self.assertEqual(result["user"]["username"], "Pixel Player")
        self.assertEqual(claims["guestProfileId"], 42)
        self.assertEqual(claims["sboxProfileId"], 42)
        self.assertEqual(claims["sboxSteamId"], "76561198000000005")
        record_sbox_login.assert_called_once_with(42)
        get_profile_access.assert_called_once_with("sbox", 42)


if __name__ == "__main__":
    unittest.main()
