import asyncio
from contextlib import contextmanager
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from modules import player_data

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
        player_data.set_guest_profile_inventory(first["id"], {"block:1": 5})

        second = player_data.get_or_create_sbox_profile("76561198000000001", "Updated Name")

        self.assertEqual(second["id"], first["id"])
        self.assertEqual(second["username"], "Updated Name")
        self.assertEqual(
            player_data.get_guest_profile_inventory(second["id"]),
            {"block:1": 5},
        )

    def test_guest_device_profile_is_not_a_platform_profile(self) -> None:
        platform_profile = player_data.get_or_create_sbox_profile("76561198000000002", "Player")
        guest_profile = player_data.get_or_create_guest_profile("a" * 32)

        self.assertIsNotNone(guest_profile)
        self.assertNotEqual(platform_profile["id"], guest_profile["id"])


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

    def test_login_issues_existing_guest_compatible_profile_claims(self) -> None:
        payload = pixelverse_app.SboxLoginBody(
            steamId="76561198000000005",
            token="valid-token",
            displayName="Pixel Player",
        )
        profile = {"id": 42, "username": "Pixel Player"}

        with (
            patch.object(pixelverse_app, "validate_sbox_auth_token", return_value=True),
            patch.object(pixelverse_app, "get_or_create_sbox_profile", return_value=profile),
        ):
            result = asyncio.run(pixelverse_app.sbox_login(payload))

        claims = pixelverse_app.parse_token(result["token"])
        self.assertEqual(result["user"]["username"], "Pixel Player")
        self.assertEqual(claims["guestProfileId"], 42)
        self.assertEqual(claims["sboxSteamId"], "76561198000000005")


if __name__ == "__main__":
    unittest.main()
