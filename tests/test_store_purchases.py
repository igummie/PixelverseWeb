import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import app
from modules import player_data


class StorePurchaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "game.db"
        self.database_patch = patch.object(player_data, "DB_PATH", self.database_path)
        self.database_patch.start()
        self.connection_patch = patch.object(player_data, "get_db", self.open_database)
        self.connection_patch.start()
        player_data.initialize_db()

        with player_data.get_db() as conn:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, gems, created_at) VALUES (?, ?, ?, ?)",
                ("StoreBuyer", "test-hash", 100, 1),
            )
            assert cursor.lastrowid is not None
            self.user_id = int(cursor.lastrowid)
        guest_profile = player_data.get_or_create_guest_profile("a" * 32)
        sbox_profile = player_data.get_or_create_sbox_profile("76561198000000001", "SboxBuyer")
        assert guest_profile is not None
        assert sbox_profile is not None
        self.guest_id = guest_profile["id"]
        self.sbox_id = sbox_profile["id"]
        player_data.set_guest_profile_gems(self.guest_id, 100)
        player_data.set_sbox_profile_gems(self.sbox_id, 100)

    def tearDown(self) -> None:
        self.connection_patch.stop()
        self.database_patch.stop()
        self.temp_dir.cleanup()

    @contextmanager
    def open_database(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def test_purchase_persists_gems_and_inventory_for_each_profile_type(self) -> None:
        profiles = (
            ("user", self.user_id),
            ("guest", self.guest_id),
            ("sbox", self.sbox_id),
        )

        for profile_type, profile_id in profiles:
            with self.subTest(profile_type=profile_type):
                gems, inventory = player_data.purchase_profile_store_item(
                    profile_type, profile_id, "block", 71, 25
                )
                self.assertEqual(gems, 75)
                self.assertEqual(inventory, {"block:71": 1})

    def test_purchase_rejects_insufficient_gems_and_full_inventory_without_charging(self) -> None:
        player_data.set_user_gems(self.user_id, 10)
        with self.assertRaisesRegex(ValueError, "enough gems"):
            player_data.purchase_profile_store_item("user", self.user_id, "seed", 12, 25)
        self.assertEqual(player_data.get_user_gems(self.user_id), 10)

        player_data.set_user_gems(self.user_id, 100)
        player_data.set_user_inventory(self.user_id, {"seed:12": 1})
        player_data.set_user_inventory_slots(self.user_id, 1)
        with self.assertRaisesRegex(
            ValueError,
            "Not enough inventory space\\. Please free up some inventory slots and try again\\.",
        ):
            player_data.purchase_profile_store_item("user", self.user_id, "block", 71, 25)
        self.assertEqual(player_data.get_user_gems(self.user_id), 100)
        self.assertEqual(player_data.get_user_inventory(self.user_id), {"seed:12": 1})

    def test_bundle_purchase_grants_all_contents_in_one_transaction(self) -> None:
        gems, inventory = player_data.purchase_profile_store_items(
            "user",
            self.user_id,
            [("block", 71, 2), ("seed", 12, 3)],
            40,
        )

        self.assertEqual(gems, 60)
        self.assertEqual(inventory, {"block:71": 2, "seed:12": 3})

    def test_bundle_purchase_rejects_insufficient_gems_without_granting_contents(self) -> None:
        player_data.set_user_gems(self.user_id, 20)

        with self.assertRaisesRegex(ValueError, "enough gems"):
            player_data.purchase_profile_store_items(
                "user",
                self.user_id,
                [("block", 71, 2), ("seed", 12, 3)],
                40,
            )

        self.assertEqual(player_data.get_user_gems(self.user_id), 20)
        self.assertEqual(player_data.get_user_inventory(self.user_id), {})

    def test_bundle_rejects_when_all_new_items_do_not_fit(self) -> None:
        player_data.set_user_inventory_slots(self.user_id, 1)

        with self.assertRaisesRegex(ValueError, "Not enough inventory space"):
            player_data.purchase_profile_store_items(
                "user",
                self.user_id,
                [("block", 71, 1), ("seed", 12, 1)],
                25,
            )

        self.assertEqual(player_data.get_user_gems(self.user_id), 100)
        self.assertEqual(player_data.get_user_inventory(self.user_id), {})

    def test_loot_bundle_inventory_uses_only_the_selected_item_types(self) -> None:
        entry = {
            "selectionCount": 2,
            "items": [
                {"itemType": "seed", "itemId": item_id, "count": 5, "chanceWeight": 1}
                for item_id in range(43, 54)
            ],
        }
        with patch.object(app.secrets, "randbelow", side_effect=[0, 0]):
            selected = app.select_store_bundle_contents(entry)
        purchase_contents = [
            (item["itemType"], item["itemId"], item["count"])
            for item in selected
        ]

        player_data.set_user_inventory_slots(self.user_id, 1)
        with self.assertRaisesRegex(ValueError, "Not enough inventory space"):
            player_data.purchase_profile_store_items("user", self.user_id, purchase_contents, 25)
        self.assertEqual(player_data.get_user_gems(self.user_id), 100)

        player_data.set_user_inventory_slots(self.user_id, 2)
        gems, inventory = player_data.purchase_profile_store_items(
            "user", self.user_id, purchase_contents, 25
        )
        self.assertEqual(gems, 75)
        self.assertEqual(inventory, {"seed:43": 5, "seed:44": 5})

