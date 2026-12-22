import tempfile
import unittest
from pathlib import Path

from scripts.sync_sbox_assets import (
    remove_synced_sound_assets,
    sync_sound_directory,
    sync_sound_library_config,
    validate_sound_removal_paths,
)


class SyncSboxSoundAssetsTests(unittest.TestCase):
    def test_syncs_supported_sound_assets_recursively_and_reports_unchanged_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source"
            destination = root / "destination"
            nested_source = source / "doors"
            nested_source.mkdir(parents=True)
            (nested_source / "portal.sound").write_bytes(b"sound event")
            (nested_source / "portal.wav").write_bytes(b"wave data")
            (nested_source / "notes.txt").write_text("not an asset", encoding="utf-8")

            copied = sync_sound_directory(source, destination, dry_run=False)
            unchanged = sync_sound_directory(source, destination, dry_run=False)

            self.assertEqual(copied, (2, 0))
            self.assertEqual(unchanged, (0, 2))
            self.assertEqual(
                (destination / "doors" / "portal.sound").read_bytes(),
                b"sound event",
            )
            self.assertEqual(
                (destination / "doors" / "portal.wav").read_bytes(),
                b"wave data",
            )
            self.assertFalse((destination / "doors" / "notes.txt").exists())

    def test_syncs_sound_library_assignments_with_the_sound_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "sound-library.json"
            destination = root / "sbox" / "sounds" / "pixelverse" / "sound-library.json"
            source.write_text(
                '{"version":1,"sounds":{"DoorPortal":"doors/portal.sound"}}',
                encoding="utf-8",
            )

            copied = sync_sound_library_config(source, destination, dry_run=False)
            unchanged = sync_sound_library_config(source, destination, dry_run=False)

            self.assertEqual(copied, (1, 0))
            self.assertEqual(unchanged, (0, 1))
            self.assertEqual(destination.read_text(encoding="utf-8"), source.read_text(encoding="utf-8"))

    def test_removes_only_named_sound_assets_and_compiled_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "Assets" / "sounds" / "pixelverse"
            destination.mkdir(parents=True)
            targets = (
                "doors/portal.sound",
                "doors/portal.sound_c",
                "doors/portal.sound.meta",
                "doors/portal.wav",
                "doors/portal.vsnd_c",
                "doors/portal.wav.meta",
            )
            for name in targets:
                path = destination / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"asset")

            paths = validate_sound_removal_paths(
                ["doors/portal.sound", "doors/portal.wav"]
            )
            removed = remove_synced_sound_assets(destination, paths, dry_run=False)

            self.assertEqual(removed, len(targets))
            self.assertTrue(all(not (destination / name).exists() for name in targets))

        with self.assertRaises(ValueError):
            validate_sound_removal_paths(["../outside.wav"])


if __name__ == "__main__":
    unittest.main()
