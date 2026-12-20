import json
import unittest
from unittest.mock import patch

from modules import player_data, world_utils

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app


class WorldLockPermissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.world = {
            "world_lock": {
                "x": 4,
                "y": 7,
                "owner_key": "user:10",
                "owner_name": "Owner",
                "admins": [{"profile_key": "guest:20", "username": "Builder"}],
                "public_access": False,
            },
            "players": {},
        }

    def test_locked_world_allows_only_owner_and_world_admin_to_build(self) -> None:
        owner = {"profile_key": "user:10", "permission_level": "Player"}
        world_admin = {"profile_key": "guest:20", "permission_level": "Player"}
        server_admin = {"profile_key": "sbox:30", "permission_level": "Admin"}
        visitor = {"profile_key": "user:40", "permission_level": "Player"}

        self.assertTrue(pixelverse_app.can_edit_world(self.world, owner))
        self.assertTrue(pixelverse_app.can_edit_world(self.world, world_admin))
        self.assertFalse(pixelverse_app.can_edit_world(self.world, server_admin))
        self.assertFalse(pixelverse_app.can_edit_world(self.world, visitor))


    def test_only_world_owner_can_manage_lock_settings(self) -> None:
        owner = {"profile_key": "user:10", "permission_level": "Player"}
        world_admin = {"profile_key": "guest:20", "permission_level": "Player"}
        server_admin = {"profile_key": "sbox:30", "permission_level": "Admin"}
        visitor = {"profile_key": "user:40", "permission_level": "Player"}

        self.assertTrue(pixelverse_app.can_manage_world_lock(self.world, owner))
        self.assertFalse(pixelverse_app.can_manage_world_lock(self.world, world_admin))
        self.assertFalse(pixelverse_app.can_manage_world_lock(self.world, server_admin))
        self.assertFalse(pixelverse_app.can_manage_world_lock(self.world, visitor))
        self.assertTrue(pixelverse_app.can_edit_world(self.world, world_admin))

    def test_serialized_lock_includes_admin_profile_keys_for_removal(self) -> None:
        serialized = pixelverse_app.serialize_world_lock(self.world)

        self.assertEqual(serialized["admins"], ["Builder"])
        self.assertEqual(
            serialized["adminProfiles"],
            [{"profileKey": "guest:20", "username": "Builder"}],
        )

    def test_public_access_allows_building_without_granting_admin_role(self) -> None:
        visitor = {
            "id": "visitor-session",
            "username": "Visitor",
            "profile_key": "user:40",
            "permission_level": "Player",
            "profile_name_color": "#ABCDEF",
        }
        self.world["players"][visitor["id"]] = visitor
        self.world["world_lock"]["public_access"] = True

        self.assertTrue(pixelverse_app.can_edit_world(self.world, visitor))
        self.assertFalse(pixelverse_app.can_manage_world_lock(self.world, visitor))
        updates = pixelverse_app.update_world_player_roles(self.world)
        self.assertEqual(visitor["world_role"], "public")
        self.assertEqual(visitor["name_color"], "#ABCDEF")
        self.assertEqual(updates[0]["worldRole"], "public")

    def test_placing_world_lock_claims_world_with_a_world_lock_block(self) -> None:
        block_id = pixelverse_app.get_world_lock_block_id()
        self.assertIsNotNone(block_id)
        world = {
            "width": 3,
            "height": 2,
            "foreground": [0] * 6,
            "world_lock": None,
        }
        owner = {
            "profile_key": "user:10",
            "username": "Owner",
        }

        self.assertTrue(pixelverse_app.claim_world_lock_block(world, 2, 1, owner))
        self.assertEqual(world["foreground"][5], block_id)
        self.assertEqual(world["world_lock"]["x"], 2)
        self.assertEqual(world["world_lock"]["y"], 1)
        self.assertEqual(world["world_lock"]["owner_key"], "user:10")

    def test_claim_rejects_mismatched_background_without_partial_changes(self) -> None:
        world = {
            "width": 3,
            "height": 2,
            "foreground": [0] * 6,
            "background": [0] * 5,
            "world_lock": None,
        }
        owner = {"profile_key": "user:10", "username": "Owner"}

        self.assertFalse(pixelverse_app.claim_world_lock_block(world, 2, 1, owner))
        self.assertIsNone(world["world_lock"])
        self.assertEqual(world["foreground"], [0] * 6)

    def test_any_world_lock_block_type_claims_world_and_prevents_another_lock(self) -> None:
        primary_block_id = pixelverse_app.get_world_lock_block_id()
        self.assertIsNotNone(primary_block_id)
        alternate_block_id = primary_block_id + 1000
        world = {
            "width": 3,
            "height": 2,
            "foreground": [0] * 6,
            "background": [0] * 6,
            "world_lock": None,
        }
        owner = {"profile_key": "user:10", "username": "Owner"}

        with (
            patch.object(pixelverse_app, "refresh_block_definitions_if_changed"),
            patch.dict(
                pixelverse_app.BLOCKS_BY_ID,
                {alternate_block_id: {"BLOCK_TYPE": "world_lock"}},
            ),
        ):
            self.assertTrue(pixelverse_app.is_world_lock_block(alternate_block_id))
            self.assertTrue(
                pixelverse_app.claim_world_lock_block(
                    world,
                    2,
                    1,
                    owner,
                    block_id=alternate_block_id,
                )
            )
            self.assertFalse(
                pixelverse_app.claim_world_lock_block(world, 0, 0, owner, block_id=primary_block_id)
            )

        self.assertEqual(world["foreground"][5], alternate_block_id)
        self.assertEqual(
            sum(tile_id in {primary_block_id, alternate_block_id} for tile_id in world["foreground"]),
            1,
        )

    def test_existing_world_lock_metadata_migrates_to_a_block_tile(self) -> None:
        block_id = pixelverse_app.get_world_lock_block_id()
        self.assertIsNotNone(block_id)
        world = {
            "width": 3,
            "height": 2,
            "foreground": [block_id, 0, 0, 0, 0, 0],
            "world_lock": {"x": 2, "y": 1},
        }

        self.assertTrue(pixelverse_app.synchronize_world_lock_block(world))
        self.assertEqual(world["foreground"], [0, 0, 0, 0, 0, block_id])

    def test_synchronization_keeps_one_of_any_world_lock_block_types(self) -> None:
        primary_block_id = pixelverse_app.get_world_lock_block_id()
        self.assertIsNotNone(primary_block_id)
        alternate_block_id = primary_block_id + 1000
        world = {
            "width": 3,
            "height": 2,
            "foreground": [alternate_block_id, 0, 0, 0, 0, primary_block_id],
            "background": [0, alternate_block_id, 0, 0, 0, alternate_block_id],
            "world_lock": {"x": 2, "y": 1},
        }

        with (
            patch.object(pixelverse_app, "refresh_block_definitions_if_changed"),
            patch.dict(
                pixelverse_app.BLOCKS_BY_ID,
                {alternate_block_id: {"BLOCK_TYPE": "WORLD_LOCK"}},
            ),
        ):
            self.assertTrue(pixelverse_app.synchronize_world_lock_block(world))
            lock_tiles = [
                tile_id
                for tile_id in world["foreground"] + world["background"]
                if tile_id in {primary_block_id, alternate_block_id}
            ]

        self.assertEqual(world["foreground"][5], primary_block_id)
        self.assertEqual(world["background"], [0] * 6)
        self.assertEqual(lock_tiles, [primary_block_id])

    def test_synchronization_adopts_a_world_lock_tile_without_metadata(self) -> None:
        primary_block_id = pixelverse_app.get_world_lock_block_id()
        self.assertIsNotNone(primary_block_id)
        alternate_block_id = primary_block_id + 1000
        world = {
            "width": 3,
            "height": 2,
            "foreground": [0, alternate_block_id, 0, 0, 0, primary_block_id],
            "background": [0] * 6,
            "world_lock": None,
        }

        with (
            patch.object(pixelverse_app, "refresh_block_definitions_if_changed"),
            patch.dict(
                pixelverse_app.BLOCKS_BY_ID,
                {alternate_block_id: {"BLOCK_TYPE": "WORLD_LOCK"}},
            ),
        ):
            self.assertTrue(pixelverse_app.synchronize_world_lock_block(world))

        self.assertEqual(world["world_lock"]["x"], 1)
        self.assertEqual(world["world_lock"]["y"], 0)
        self.assertEqual(world["foreground"], [0, alternate_block_id, 0, 0, 0, 0])

    def test_world_roles_color_owner_and_admin_names(self) -> None:
        owner = {
            "id": "owner-session",
            "username": "Owner",
            "profile_key": "user:10",
            "profile_name_color": "#FFFFFF",
        }
        admin = {
            "id": "admin-session",
            "username": "Builder",
            "profile_key": "guest:20",
            "profile_name_color": "#FFFFFF",
        }
        self.world["players"] = {owner["id"]: owner, admin["id"]: admin}

        pixelverse_app.update_world_player_roles(self.world)

        self.assertEqual(owner["name_color"], "#22c55e")
        self.assertEqual(admin["name_color"], "#86efac")

    def test_world_lock_settings_persist_with_world_tiles(self) -> None:
        class FakeResult:
            def __init__(self, value):
                self.value = value

            def fetchone(self):
                return self.value

            def fetchall(self):
                return self.value or []

        class FakeConnection:
            def __init__(self):
                self.row = None
                self.saved_tiles_json = None
                self.profiles = {
                    ("users", 10): {
                        "owned_worlds_json": "[]",
                        "accessible_worlds_json": "[]",
                    },
                    ("guest_profiles", 20): {
                        "owned_worlds_json": "[]",
                        "accessible_worlds_json": "[]",
                    },
                }

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def execute(self, query, params=()):
                if query.lstrip().startswith("SELECT * FROM worlds"):
                    return FakeResult(self.row)
                if query.lstrip().startswith("INSERT INTO worlds"):
                    self.saved_tiles_json = params[3]
                if query.lstrip().startswith("SELECT owned_worlds_json"):
                    table = query.split("FROM", 1)[1].split()[0]
                    return FakeResult(self.profiles.get((table, params[0])))
                if query.lstrip().startswith("UPDATE"):
                    table = query.split()[1]
                    self.profiles[(table, params[2])] = {
                        "owned_worlds_json": params[0],
                        "accessible_worlds_json": params[1],
                    }
                return FakeResult(None)

        connection = FakeConnection()
        world = {
            "name": "lock-persistence-test",
            "width": 2,
            "height": 2,
            "foreground": [0, 0, 0, 0],
            "background": [0, 0, 0, 0],
            "door": {"x": 0, "y": 0},
            "weather": 1,
            "bio": "",
            "created_at": 1,
            "gem_drops": {},
            "seed_drops": {},
            "planted_trees": {},
            "world_lock": {
                "x": 1,
                "y": 1,
                "owner_key": "user:10",
                "owner_name": "Owner",
                "admins": [{"profile_key": "guest:20", "username": "Builder"}],
                "public_access": True,
            },
        }
        with (
            patch.object(pixelverse_app.world_utils, "get_db", return_value=connection),
            patch.object(
                pixelverse_app.world_utils,
                "RUNTIME_BLOCK_IDS",
                {"air": 0, "door": 17, "bedrock": 2},
            ),
        ):
            pixelverse_app.world_utils.save_world(world)
            self.assertIsNotNone(connection.saved_tiles_json)
            self.assertEqual(
                json.loads(connection.profiles[("users", 10)]["owned_worlds_json"]),
                ["lock-persistence-test"],
            )
            self.assertEqual(
                json.loads(connection.profiles[("guest_profiles", 20)]["accessible_worlds_json"]),
                ["lock-persistence-test"],
            )
            connection.row = {
                "width": 2,
                "height": 2,
                "tiles_json": connection.saved_tiles_json,
                "door_x": 0,
                "door_y": 0,
                "weather": 1,
                "created_at": 1,
                "bio": "",
            }
            loaded_world = pixelverse_app.world_utils.load_world(world["name"])

        self.assertEqual(loaded_world["world_lock"]["owner_key"], "user:10")
        self.assertEqual(loaded_world["world_lock"]["admins"][0]["username"], "Builder")
        self.assertTrue(loaded_world["world_lock"]["public_access"])


class TreeFruitDropTests(unittest.TestCase):
    def test_seed_catalog_mislabels_for_block_fruit_are_corrected(self) -> None:
        seed = {
            "FRUIT_DROPS": [
                {"ITEM_ID": 1, "ITEM_TYPE": "seed", "MIN": 2, "MAX": 4},
                {"ITEM_ID": 12, "ITEM_TYPE": "seed", "MIN": 1, "MAX": 1},
            ]
        }

        drops = world_utils.get_tree_drop_definitions(seed)

        self.assertEqual([drop["ITEM_TYPE"] for drop in drops], ["block", "seed"])

    def test_cached_tree_harvest_corrects_legacy_block_fruit_type(self) -> None:
        tree = {
            "harvest_drops": [
                {"ITEM_ID": 1, "ITEM_TYPE": "seed", "COUNT": 3},
            ]
        }

        drops = world_utils.get_or_roll_tree_harvest_drops(tree)

        self.assertEqual(drops[0]["ITEM_TYPE"], "block")


if __name__ == "__main__":
    unittest.main()
