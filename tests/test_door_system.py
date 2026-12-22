import unittest
from unittest.mock import patch

from modules import player_data, world_utils
from modules.editor_tools import compact_block_for_storage

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app


class DoorSystemTests(unittest.TestCase):
    def test_only_world_access_profiles_can_edit_door_settings_unless_public(self) -> None:
        world = {
            "world_lock": {
                "owner_key": "owner",
                "admins": [{"profile_key": "admin"}],
                "public_access": False,
            },
        }

        self.assertTrue(pixelverse_app.can_edit_door_settings(world, {"profile_key": "owner"}))
        self.assertTrue(pixelverse_app.can_edit_door_settings(world, {"profile_key": "admin"}))
        self.assertFalse(pixelverse_app.can_edit_door_settings(world, {"profile_key": "guest"}))

        world["world_lock"]["public_access"] = True
        self.assertTrue(pixelverse_app.can_edit_door_settings(world, {"profile_key": "guest"}))

    def test_block_storage_omits_redundant_item_type(self) -> None:
        block = compact_block_for_storage({
            "ID": 68,
            "ITEM_TYPE": "seed",
            "BLOCK_TYPE": "SOLID",
        })

        self.assertNotIn("ITEM_TYPE", block)

    def test_occupied_texture_is_saved_only_for_walkable_doors(self) -> None:
        texture = {"x": "32", "y": 16, "w": 16, "h": 16}
        enterable = compact_block_for_storage({
            "ID": 68,
            "BLOCK_TYPE": "door_enterable",
            "OCCUPIED_ATLAS_TEXTURE": texture,
        })
        walkable = compact_block_for_storage({
            "ID": 69,
            "BLOCK_TYPE": "DOOR_WALKABLE",
            "OCCUPIED_ATLAS_TEXTURE": texture,
        })
        invalid_texture = compact_block_for_storage({
            "ID": 70,
            "BLOCK_TYPE": "DOOR_WALKABLE",
            "OCCUPIED_ATLAS_TEXTURE": {"x": -1, "y": 16, "w": 16, "h": 16},
        })

        self.assertNotIn("OCCUPIED_ATLAS_TEXTURE", enterable)
        self.assertEqual(
            walkable["OCCUPIED_ATLAS_TEXTURE"],
            {"x": 32, "y": 16, "w": 16, "h": 16},
        )
        self.assertNotIn("OCCUPIED_ATLAS_TEXTURE", invalid_texture)

    def test_catalog_defines_both_door_blocks_with_the_world_door_texture(self) -> None:
        world_door = pixelverse_app.BLOCKS_BY_ID[17]
        enterable = pixelverse_app.BLOCKS_BY_ID[68]
        walkable = pixelverse_app.BLOCKS_BY_ID[69]

        self.assertEqual(enterable["BLOCK_TYPE"], "DOOR_ENTERABLE")
        self.assertEqual(walkable["BLOCK_TYPE"], "DOOR_WALKABLE")
        self.assertEqual(enterable["ATLAS_TEXTURE"], world_door["ATLAS_TEXTURE"])
        self.assertEqual(walkable["ATLAS_TEXTURE"], world_door["ATLAS_TEXTURE"])
        self.assertNotIn("ITEM_TYPE", enterable)
        self.assertNotIn("ITEM_TYPE", walkable)
        self.assertNotIn("OCCUPIED_ATLAS_TEXTURE", enterable)
        self.assertIn("OCCUPIED_ATLAS_TEXTURE", walkable)

    def test_walkable_door_sound_event_only_triggers_when_entering_the_tile(self) -> None:
        world = {
            "width": 3,
            "height": 1,
            "foreground": [0, 69, 0],
        }

        self.assertEqual(
            pixelverse_app.get_entered_walkable_door_tile(world, 0.0, 0.0, 0.7, 0.0),
            (1, 0),
        )
        self.assertIsNone(
            pixelverse_app.get_entered_walkable_door_tile(world, 0.4, 0.0, 0.5, 0.0),
        )
        self.assertIsNone(
            pixelverse_app.get_entered_walkable_door_tile(world, 0.7, 0.0, 1.7, 0.0),
        )

    def test_sanitizes_door_configs_and_discards_invalid_tile_indexes(self) -> None:
        configs = world_utils.sanitize_door_configs(
            {
                "0": {
                    "door_id": " EXIT ",
                    "label": " Main Entrance ",
                    "target_world": "  NEXT  ",
                    "target_door_id": " ENTRY ",
                },
                "1": {"walkable": True},
                "2": {"doorLabel": "L" * 60},
                "bad": {"walkable": True},
                "3": {"walkable": True},
            },
            width=3,
            height=1,
        )

        self.assertEqual(
            configs,
            {
                0: {
                    "door_id": "EXIT",
                    "label": "Main Entrance",
                    "target_world": "NEXT",
                    "target_door_id": "ENTRY",
                    "walkable": False,
                },
                1: {
                    "door_id": "",
                    "label": "",
                    "target_world": "",
                    "target_door_id": "",
                    "walkable": True,
                },
                2: {
                    "door_id": "",
                    "label": "L" * 48,
                    "target_world": "",
                    "target_door_id": "",
                    "walkable": False,
                },
            },
        )

    def test_prunes_settings_for_non_door_tiles_and_keeps_type_specific_values(self) -> None:
        world = {
            "width": 3,
            "height": 1,
            "foreground": [68, 69, 1],
            "door_configs": {
                0: {"door_id": "EXIT", "label": "Lobby", "target_world": "NEXT", "target_door_id": "ENTRY", "walkable": True},
                1: {"door_id": "STALE", "label": "Walkway", "target_world": "OLD", "target_door_id": "OLD", "walkable": True},
                2: {"door_id": "NOT_A_DOOR", "walkable": True},
            },
        }
        with patch.dict(
            pixelverse_app.BLOCKS_BY_ID,
            {
                1: {"BLOCK_TYPE": "SOLID"},
                68: {"BLOCK_TYPE": "DOOR_ENTERABLE"},
                69: {"BLOCK_TYPE": "DOOR_WALKABLE"},
            },
            clear=True,
        ):
            configs = pixelverse_app.prune_world_door_configs(world)

        self.assertEqual(
            configs,
            {
                0: {"door_id": "EXIT", "label": "Lobby", "target_world": "NEXT", "target_door_id": "ENTRY", "walkable": False},
                1: {"door_id": "", "label": "", "target_world": "", "target_door_id": "", "walkable": True},
            },
        )

    def test_enterable_door_labels_survive_tile_updates_and_serialize(self) -> None:
        world = {
            "width": 1,
            "height": 1,
            "foreground": [68],
            "door_configs": {
                0: {
                    "door_id": "LOBBY",
                    "label": "Lobby",
                    "target_world": "NEXT",
                    "target_door_id": "ENTRY",
                    "walkable": False,
                },
            },
        }
        with patch.dict(
            pixelverse_app.BLOCKS_BY_ID,
            {
                68: {"BLOCK_TYPE": "DOOR_ENTERABLE"},
                69: {"BLOCK_TYPE": "DOOR_WALKABLE"},
            },
            clear=True,
        ):
            self.assertFalse(pixelverse_app.update_door_config_for_tile(world, 0, 0))
            self.assertEqual(
                pixelverse_app.serialize_door_config(world["door_configs"][0]),
                {
                    "doorId": "LOBBY",
                    "label": "Lobby",
                    "targetWorld": "NEXT",
                    "targetDoorId": "ENTRY",
                    "walkable": False,
                },
            )

            world["foreground"][0] = 69
            self.assertTrue(pixelverse_app.update_door_config_for_tile(world, 0, 0))
            self.assertEqual(world["door_configs"][0]["label"], "")

    def test_door_ids_resolve_case_insensitively_to_the_first_enterable_door(self) -> None:
        world = {
            "width": 3,
            "height": 1,
            "foreground": [68, 68, 69],
            "door_configs": {
                0: {"door_id": "ENTRY", "target_world": "", "target_door_id": "", "walkable": False},
                1: {"door_id": "entry", "target_world": "", "target_door_id": "", "walkable": False},
                2: {"door_id": "ENTRY", "target_world": "", "target_door_id": "", "walkable": True},
            },
        }
        with patch.dict(
            pixelverse_app.BLOCKS_BY_ID,
            {
                68: {"BLOCK_TYPE": "DOOR_ENTERABLE"},
                69: {"BLOCK_TYPE": "DOOR_WALKABLE"},
            },
            clear=True,
        ):
            match = pixelverse_app.find_world_door_by_id(world, "entry")

        self.assertEqual(match, (0, 0, 0))

    def test_door_arrival_position_targets_main_door_or_matching_id(self) -> None:
        world = {
            "name": "test",
            "width": 3,
            "height": 2,
            "door": {"x": 2, "y": 0},
            "foreground": [0, 68, 0, 0, 68, 0],
            "door_configs": {
                1: {"door_id": "MAIN", "target_world": "", "target_door_id": "", "walkable": False},
                4: {"door_id": "ENTRY", "target_world": "", "target_door_id": "", "walkable": False},
            },
        }
        with patch.dict(
            pixelverse_app.BLOCKS_BY_ID,
            {68: {"BLOCK_TYPE": "DOOR_ENTERABLE"}},
            clear=True,
        ):
            main_door_position = pixelverse_app.get_door_arrival_position(world, "")
            entry_door_position = pixelverse_app.get_door_arrival_position(world, "entry")
            self.assertAlmostEqual(main_door_position[0], 2.14)
            self.assertAlmostEqual(main_door_position[1], 0.08)
            self.assertAlmostEqual(entry_door_position[0], 1.14)
            self.assertAlmostEqual(entry_door_position[1], 1.08)
            self.assertIsNone(pixelverse_app.get_door_arrival_position(world, "missing"))

    def test_enterable_door_requires_player_to_be_standing_in_the_same_tile(self) -> None:
        self.assertTrue(
            pixelverse_app.is_player_on_door_tile(
                {"x": 1.14, "y": 1.08},
                door_x=1,
                door_y=1,
            )
        )
        self.assertFalse(
            pixelverse_app.is_player_on_door_tile(
                {"x": 2.14, "y": 1.08},
                door_x=1,
                door_y=1,
            )
        )
        self.assertFalse(
            pixelverse_app.is_player_on_door_tile(
                {"x": 1.14, "y": 1.5},
                door_x=1,
                door_y=1,
            )
        )

    def test_world_door_exits_only_when_used_from_its_tile(self) -> None:
        world = {
            "width": 3,
            "height": 3,
            "door": {"x": 1, "y": 1},
        }
        player = {"x": 1.14, "y": 1.08}

        self.assertTrue(pixelverse_app.is_player_using_world_door(world, player, 1, 1))
        self.assertFalse(pixelverse_app.is_player_using_world_door(world, player, 0, 1))
        self.assertFalse(
            pixelverse_app.is_player_using_world_door(
                world,
                {"x": 2.14, "y": 1.08},
                1,
                1,
            )
        )

    def test_door_edits_require_a_world_lock_owner_or_admin_unless_public(self) -> None:
        world = {
            "world_lock": {
                "owner_key": "user:1",
                "admins": [{"profile_key": "user:2"}],
                "public_access": False,
            }
        }
        self.assertFalse(pixelverse_app.can_edit_door_settings({}, {"profile_key": "user:1"}))
        self.assertTrue(pixelverse_app.can_edit_door_settings(world, {"profile_key": "user:1"}))
        self.assertTrue(pixelverse_app.can_edit_door_settings(world, {"profile_key": "user:2"}))
        self.assertFalse(pixelverse_app.can_edit_door_settings(world, {"profile_key": "user:3"}))

        world["world_lock"]["public_access"] = True
        self.assertTrue(pixelverse_app.can_edit_door_settings(world, {"profile_key": "user:3"}))


if __name__ == "__main__":
    unittest.main()
