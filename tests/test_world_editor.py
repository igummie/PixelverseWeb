import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from modules import player_data

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app


class WorldEditorSaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.world = {
            "name": "editor-test",
            "width": 2,
            "height": 2,
            "foreground": [1, 2, 3, 4],
            "background": [5, 6, 7, 8],
            "door": {"x": 1, "y": 1},
            "tile_damage": {"1,1": {"hits": 1}},
            "gem_drops": {"gem-a": {"id": "gem-a", "x": 0.5, "y": 0.5, "value": 5}},
            "seed_drops": {"item-a": {"id": "item-a", "x": 0.5, "y": 0.5, "item_id": 1, "item_type": "block"}},
            "planted_trees": {"1:1": {"id": "tree-a", "x": 1, "y": 1, "seed_id": 12, "planted_at_ms": 1}},
            "players": {},
        }
        self.cache_patch = patch.dict(pixelverse_app.world_cache, {"editor-test": self.world})
        self.cache_patch.start()
        self.saved_worlds = []
        self.save_patch = patch.object(
            pixelverse_app.world_utils,
            "save_world",
            side_effect=lambda world: self.saved_worlds.append(dict(world)),
        )
        self.save_patch.start()
        self.broadcast = AsyncMock()
        self.broadcast_patch = patch.object(pixelverse_app, "broadcast_to_world", self.broadcast)
        self.broadcast_patch.start()

    def tearDown(self) -> None:
        self.broadcast_patch.stop()
        self.save_patch.stop()
        self.cache_patch.stop()

    def test_saves_both_layers_and_resized_dimensions(self) -> None:
        payload = pixelverse_app.SaveWorldEditorBody(
            name="editor-test",
            width=3,
            height=2,
            foreground=[1, 2, 3, 4, 5, 6],
            background=[7, 8, 9, 10, 11, 12],
        )

        result = asyncio.run(pixelverse_app.save_world_editor_data(payload))

        self.assertEqual(
            (result["ok"], result["name"], result["width"], result["height"]),
            (True, "editor-test", 3, 2),
        )
        self.assertEqual(len(self.saved_worlds), 1)
        expected_foreground = list(payload.foreground)
        expected_foreground[4] = pixelverse_app.world_utils.RUNTIME_BLOCK_IDS["door"]
        self.assertEqual(self.saved_worlds[0]["foreground"], expected_foreground)
        self.assertEqual(self.saved_worlds[0]["background"], payload.background)
        self.assertEqual(self.saved_worlds[0]["gem_drops"], self.world["gem_drops"])
        self.assertEqual(self.saved_worlds[0]["tile_damage"], {})
        self.broadcast.assert_awaited_once()

    def test_rejects_layers_that_do_not_match_dimensions(self) -> None:
        payload = pixelverse_app.SaveWorldEditorBody(
            name="editor-test",
            width=3,
            height=2,
            foreground=[1, 2],
            background=[3, 4, 5, 6, 7, 8],
        )

        with self.assertRaises(HTTPException) as error:
            asyncio.run(pixelverse_app.save_world_editor_data(payload))

        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(self.saved_worlds, [])
        self.broadcast.assert_not_awaited()

    def test_editor_data_includes_world_entities_and_seed_atlases(self) -> None:
        with (
            patch.object(pixelverse_app, "load_blocks_payload", return_value={
                "atlases": [{"ATLAS_ID": "gems"}],
                "blocks": [],
            }),
            patch.object(pixelverse_app, "load_seeds_payload", return_value={
                "atlases": [{"ATLAS_ID": "trees"}, {"ATLAS_ID": "seed"}],
                "seeds": [{"ITEM_ID": 12}],
            }),
            patch.object(pixelverse_app, "serialize_gem_drops", return_value=[{"id": "gem"}]),
            patch.object(pixelverse_app, "serialize_seed_drops", return_value=[{"id": "item"}]),
            patch.object(pixelverse_app, "serialize_planted_trees", return_value=[{"id": "tree"}]),
        ):
            result = pixelverse_app.get_world_editor_data("editor-test")

        self.assertEqual([atlas["ATLAS_ID"] for atlas in result["atlases"]], ["gems", "trees", "seed"])
        self.assertEqual(result["gemDrops"], [{"id": "gem"}])
        self.assertEqual(result["itemDrops"], [{"id": "item"}])
        self.assertEqual(result["plantedTrees"], [{"id": "tree"}])
        self.assertEqual(result["seeds"], [{"ITEM_ID": 12}])
        self.assertEqual(result["world"]["door"], {"x": 1, "y": 1})

    def test_saves_staged_entity_changes_with_world(self) -> None:
        payload = pixelverse_app.SaveWorldEditorBody(
            name="editor-test",
            width=2,
            height=2,
            foreground=[1, 2, 3, 4],
            background=[5, 6, 7, 8],
            entityChanges=[
                {"action": "erase", "entityType": "tree", "id": "tree-a"},
                {"action": "erase", "entityType": "item", "id": "item-a"},
                {"action": "erase", "entityType": "gem", "id": "gem-a"},
                {"action": "add", "entityType": "tree", "x": 0.25, "y": 0.25, "itemId": 12},
                {"action": "add", "entityType": "item", "x": 0.25, "y": 0.25, "itemId": 1, "itemType": "block"},
                {"action": "add", "entityType": "gem", "x": 0.25, "y": 0.25, "value": 65},
            ],
        )

        result = asyncio.run(pixelverse_app.save_world_editor_data(payload))

        self.assertEqual(len(self.saved_worlds), 1)
        saved = self.saved_worlds[0]
        self.assertEqual(len(saved["planted_trees"]), 1)
        self.assertEqual(len(saved["seed_drops"]), 1)
        self.assertEqual(sum(drop["value"] for drop in saved["gem_drops"].values()), 65)
        self.assertEqual(len(result["plantedTrees"]), 1)
        self.assertEqual(len(result["itemDrops"]), 1)
        self.assertEqual(sum(drop["value"] for drop in result["gemDrops"]), 65)
        self.assertEqual(self.broadcast.await_count, 9)

    def test_move_door_save_keeps_exactly_one_door(self) -> None:
        self.world["door"] = {"x": 1, "y": 1}
        self.world["foreground"] = [17, 17, 2, 17]
        self.world["background"] = [17, 0, 0, 17]
        payload = pixelverse_app.SaveWorldEditorBody(
            name="editor-test",
            width=2,
            height=2,
            foreground=list(self.world["foreground"]),
            background=list(self.world["background"]),
            door={"x": 0, "y": 0},
        )

        with patch.dict(pixelverse_app.world_utils.RUNTIME_BLOCK_IDS, {"air": 0, "door": 17, "bedrock": 2}):
            result = asyncio.run(pixelverse_app.save_world_editor_data(payload))

        saved = self.saved_worlds[0]
        self.assertEqual(result["door"], {"x": 0, "y": 0})
        self.assertEqual(saved["door"], {"x": 0, "y": 0})
        self.assertEqual(saved["foreground"], [17, 0, 2, 0])
        self.assertEqual(saved["background"], [0, 0, 0, 0])
        self.assertEqual(
            sum(tile_id == 17 for tile_id in saved["foreground"] + saved["background"]),
            1,
        )

    def test_invalid_staged_entity_batch_does_not_save_partial_changes(self) -> None:
        original_trees = dict(self.world["planted_trees"])
        payload = pixelverse_app.SaveWorldEditorBody(
            name="editor-test",
            width=2,
            height=2,
            foreground=[1, 2, 3, 4],
            background=[5, 6, 7, 8],
            entityChanges=[
                {"action": "add", "entityType": "tree", "x": 0.25, "y": 0.25, "itemId": 12},
                {"action": "erase", "entityType": "tree", "id": "missing-tree"},
            ],
        )

        with self.assertRaises(HTTPException) as error:
            asyncio.run(pixelverse_app.save_world_editor_data(payload))

        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(self.saved_worlds, [])
        self.assertEqual(self.world["planted_trees"], original_trees)
        self.broadcast.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
