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

    def test_invalid_sound_type_is_rejected(self) -> None:
        with self.assertRaises(HTTPException) as error:
            compact_block_for_storage({
                "ID": 3,
                "BLOCK_TYPE": "SOLID",
                "BREAK_SOUND_TYPE": "glass",
            })

        self.assertEqual(error.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
