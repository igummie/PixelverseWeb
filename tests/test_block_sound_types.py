import unittest

from fastapi import HTTPException

from modules.editor_tools import compact_block_for_storage


class BlockSoundTypeTests(unittest.TestCase):
    def test_block_sound_types_are_independent_and_normalized(self) -> None:
        block = compact_block_for_storage({
            "ID": 3,
            "BLOCK_TYPE": "SOLID",
            "PLACE_SOUND_TYPE": "Super Hard",
            "BREAK_SOUND_TYPE": "METAL",
            "DOOR_SOUND_TYPE": "portal",
        })

        self.assertEqual(block["PLACE_SOUND_TYPE"], "super_hard")
        self.assertEqual(block["BREAK_SOUND_TYPE"], "metal")
        self.assertNotIn("DOOR_SOUND_TYPE", block)

    def test_specialized_sound_types_are_kept_only_for_matching_block_types(self) -> None:
        lock = compact_block_for_storage({
            "ID": 67,
            "BLOCK_TYPE": "WORLD_LOCK",
            "WORLD_LOCK_SOUND_TYPE": "Heavy",
        })
        door = compact_block_for_storage({
            "ID": 68,
            "BLOCK_TYPE": "DOOR_ENTERABLE",
            "DOOR_SOUND_TYPE": "Spring",
        })

        self.assertEqual(lock["WORLD_LOCK_SOUND_TYPE"], "heavy")
        self.assertEqual(door["DOOR_SOUND_TYPE"], "spring")

    def test_hazard_trigger_sound_types_are_normalized_and_type_specific(self) -> None:
        hurt = compact_block_for_storage({
            "ID": 71,
            "BLOCK_TYPE": "HURT",
            "HURT_SOUND_TYPE": "Magic",
        })
        death = compact_block_for_storage({
            "ID": 72,
            "BLOCK_TYPE": "DEATH",
            "DEATH_SOUND_TYPE": "Explosion",
        })
        bounce = compact_block_for_storage({
            "ID": 73,
            "BLOCK_TYPE": "BOUNCE_ROUND",
            "BOUNCE_SOUND_TYPE": "Spring",
        })
        solid = compact_block_for_storage({
            "ID": 3,
            "BLOCK_TYPE": "SOLID",
            "HURT_SOUND_TYPE": "magic",
            "DEATH_SOUND_TYPE": "sting",
            "BOUNCE_SOUND_TYPE": "boing",
        })

        self.assertEqual(hurt["HURT_SOUND_TYPE"], "magic")
        self.assertEqual(death["DEATH_SOUND_TYPE"], "explosion")
        self.assertEqual(bounce["BOUNCE_SOUND_TYPE"], "spring")
        self.assertNotIn("HURT_SOUND_TYPE", solid)
        self.assertNotIn("DEATH_SOUND_TYPE", solid)
        self.assertNotIn("BOUNCE_SOUND_TYPE", solid)

    def test_invalid_sound_type_is_rejected(self) -> None:
        with self.assertRaises(HTTPException) as error:
            compact_block_for_storage({
                "ID": 3,
                "BLOCK_TYPE": "SOLID",
                "BREAK_SOUND_TYPE": "glass",
            })

        self.assertEqual(error.exception.status_code, 400)

    def test_invalid_hazard_trigger_sound_type_is_rejected(self) -> None:
        with self.assertRaises(HTTPException) as error:
            compact_block_for_storage({
                "ID": 71,
                "BLOCK_TYPE": "HURT",
                "HURT_SOUND_TYPE": "steam",
            })

        self.assertEqual(error.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
