import json
import unittest
from pathlib import Path

from fastapi import HTTPException

from modules.editor_tools import compact_block_for_storage


class BlockHazardStatTests(unittest.TestCase):
    def test_keeps_hurt_damage_and_optional_bounce_stats(self) -> None:
        hurt = compact_block_for_storage({
            "ID": 3,
            "BLOCK_TYPE": "HURT",
            "DAMAGE": 40,
            "BOUNCE_STRENGTH": 1,
            "BURN_DAMAGE": 25,
        })
        bounce = compact_block_for_storage({
            "ID": 4,
            "BLOCK_TYPE": "BOUNCE_ROUND",
            "BOUNCE_STRENGTH": 18.5,
        })

        self.assertEqual(hurt["DAMAGE"], 40)
        self.assertEqual(hurt["BOUNCE_STRENGTH"], 1)
        self.assertNotIn("BURN_DAMAGE", hurt)
        self.assertEqual(bounce["BOUNCE_STRENGTH"], 18.5)

    def test_preserves_legacy_burn_damage_on_existing_blocks(self) -> None:
        legacy = compact_block_for_storage({
            "ID": 5,
            "BLOCK_TYPE": "BURN",
            "BURN_DAMAGE": 25,
        })

        self.assertEqual(legacy["BLOCK_TYPE"], "BURN")
        self.assertEqual(legacy["BURN_DAMAGE"], 25)

    def test_triggered_texture_is_kept_only_for_bounce_blocks(self) -> None:
        texture = {"x": "64", "y": 32, "w": 32, "h": 32}
        bounce = compact_block_for_storage({
            "ID": 73,
            "BLOCK_TYPE": "BOUNCE",
            "TRIGGERED_ATLAS_TEXTURE": texture,
        })
        solid = compact_block_for_storage({
            "ID": 3,
            "BLOCK_TYPE": "SOLID",
            "TRIGGERED_ATLAS_TEXTURE": texture,
        })
        invalid = compact_block_for_storage({
            "ID": 74,
            "BLOCK_TYPE": "BOUNCE_ROUND",
            "TRIGGERED_ATLAS_TEXTURE": {"x": -1, "y": 32, "w": 32, "h": 32},
        })

        self.assertEqual(
            bounce["TRIGGERED_ATLAS_TEXTURE"],
            {"x": 64, "y": 32, "w": 32, "h": 32},
        )
        self.assertNotIn("TRIGGERED_ATLAS_TEXTURE", solid)
        self.assertNotIn("TRIGGERED_ATLAS_TEXTURE", invalid)

    def test_rejects_out_of_range_hazard_stats(self) -> None:
        invalid_blocks = (
            {"ID": 3, "BLOCK_TYPE": "HURT", "DAMAGE": 0},
            {"ID": 3, "BLOCK_TYPE": "HURT", "DAMAGE": 1.5},
            {"ID": 4, "BLOCK_TYPE": "BOUNCE", "BOUNCE_STRENGTH": 101},
            {"ID": 3, "BLOCK_TYPE": "HURT", "DAMAGE": 10**400},
        )
        for block in invalid_blocks:
            with self.subTest(block=block), self.assertRaises(HTTPException) as error:
                compact_block_for_storage(block)
            self.assertEqual(error.exception.status_code, 400)

    def test_special_hazard_catalog_ids_have_the_requested_behavior(self) -> None:
        catalog_path = Path(__file__).resolve().parents[1] / "public" / "data" / "blocks.json"
        payload = json.loads(catalog_path.read_text(encoding="utf-8"))
        blocks = {block["ID"]: block for block in payload["blocks"]}

        self.assertEqual(blocks[71]["BLOCK_TYPE"], "HURT")
        self.assertEqual(blocks[71]["DAMAGE"], 40)
        self.assertEqual(blocks[71]["BOUNCE_STRENGTH"], 1)
        self.assertEqual(blocks[71]["HURT_SOUND_TYPE"], "burn")
        self.assertEqual(blocks[72]["BLOCK_TYPE"], "DEATH")
        self.assertEqual(blocks[72]["DEATH_SOUND_TYPE"], "sting")
        self.assertEqual(blocks[73]["BLOCK_TYPE"], "BOUNCE")
        self.assertEqual(blocks[73]["BOUNCE_STRENGTH"], 10)
        self.assertEqual(blocks[73]["BOUNCE_SOUND_TYPE"], "boing")
        self.assertEqual(blocks[73]["TRIGGERED_ATLAS_TEXTURE"]["y"], 32)
        self.assertEqual(blocks[74]["BLOCK_TYPE"], "BOUNCE_ROUND")
        self.assertEqual(blocks[74]["BOUNCE_STRENGTH"], 3)
        self.assertEqual(blocks[74]["BOUNCE_SOUND_TYPE"], "boing")
        self.assertEqual(blocks[74]["TRIGGERED_ATLAS_TEXTURE"]["y"], 32)


if __name__ == "__main__":
    unittest.main()
