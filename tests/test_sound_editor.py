import asyncio
from io import BytesIO
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from starlette.datastructures import UploadFile

from modules.editor_tools import (
    RemoveSoundAssetBody,
    SaveSoundLibraryBody,
    SOUND_LIBRARY_SLOTS,
    SyncSoundAssetsBody,
    normalize_sound_library_assignments,
    read_sound_library_assignments,
    read_sound_library_falloffs,
    register_editor_routes,
)


class SoundEditorAssignmentTests(unittest.TestCase):
    def create_app(self, public_dir: Path) -> FastAPI:
        app = FastAPI()
        data_dir = public_dir / "data"
        register_editor_routes(
            app,
            public_dir=public_dir,
            blocks_path=data_dir / "blocks.json",
            seeds_path=data_dir / "seeds.json",
            weather_path=data_dir / "weather.json",
            events_path=data_dir / "events.json",
            news_path=data_dir / "news.json",
            splices_path=data_dir / "splices.json",
            load_blocks_payload=lambda: {},
            load_seeds_payload=lambda: {},
            load_weather_payload=lambda: {},
            refresh_block_definitions_if_changed=lambda **_: None,
        )
        return app

    def get_endpoint(self, app: FastAPI, path: str) -> Callable[..., Any]:
        return next(route.endpoint for route in app.routes if getattr(route, "path", "") == path)

    def test_reads_empty_assignments_when_configuration_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            assignments = read_sound_library_assignments(
                Path(temporary_directory) / "missing-sound-library.json"
            )

        self.assertEqual(set(assignments), set(SOUND_LIBRARY_SLOTS))
        self.assertTrue(all(value == "" for value in assignments.values()))

    def test_configuration_covers_every_sound_slot(self) -> None:
        config_path = Path(__file__).resolve().parents[1] / "public" / "data" / "sound-library.json"
        payload = json.loads(config_path.read_text(encoding="utf-8"))

        self.assertEqual(set(payload["sounds"]), set(SOUND_LIBRARY_SLOTS))
        self.assertTrue(all(isinstance(value, str) for value in payload["sounds"].values()))
        self.assertTrue(
            {
                "TreePlantSound",
                "TreePunchSound",
                "TreeHarvestSound",
                "ItemPickupSound",
                "GemCollectSound",
                "DeathSound",
                "HurtBurnSound",
                "HurtMagicSound",
                "DeathStingSound",
                "DeathExplosionSound",
                "BounceBoingSound",
                "BounceSpringSound",
            }.issubset(payload["sounds"])
        )

    def test_gameplay_sound_slots_are_available_in_the_editor(self) -> None:
        editor_path = Path(__file__).resolve().parents[1] / "public" / "sound-editor.html"
        editor_markup = editor_path.read_text(encoding="utf-8")
        for slot in (
            "TreePlantSound",
            "TreePunchSound",
            "TreeHarvestSound",
            "ItemPickupSound",
            "GemCollectSound",
            "DeathSound",
            "HurtBurnSound",
            "HurtMagicSound",
            "DeathStingSound",
            "DeathExplosionSound",
            "BounceBoingSound",
            "BounceSpringSound",
        ):
            with self.subTest(slot=slot):
                self.assertIn(f'key: "{slot}"', editor_markup)

    def test_validates_sound_event_paths_and_allows_unassigned_slots(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            sound_dir = Path(temporary_directory) / "sounds"
            sound_dir.mkdir()
            (sound_dir / "portal.sound").write_text("{}", encoding="utf-8")
            (sound_dir / "raw.wav").write_bytes(b"audio")

            assignments = normalize_sound_library_assignments(
                {
                    "DoorPortal": "portal.sound",
                    "HurtBurnSound": "portal.sound",
                    "JoinWorldSound": "",
                },
                sound_dir,
            )

        self.assertEqual(assignments["DoorPortal"], "portal.sound")
        self.assertEqual(assignments["HurtBurnSound"], "portal.sound")
        self.assertEqual(assignments["JoinWorldSound"], "")
        self.assertEqual(len(assignments), len(SOUND_LIBRARY_SLOTS))

    def test_rejects_audio_files_missing_assets_and_unknown_slots(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            sound_dir = Path(temporary_directory) / "sounds"
            sound_dir.mkdir()
            (sound_dir / "raw.wav").write_bytes(b"audio")

            invalid_assignments = (
                {"DoorPortal": "raw.wav"},
                {"DoorPortal": "../outside.sound"},
                {"DoorPortal": "missing.sound"},
                {"UnknownSlot": "raw.wav"},
            )
            for assignments in invalid_assignments:
                with self.subTest(assignments=assignments):
                    with self.assertRaises(HTTPException) as error:
                        normalize_sound_library_assignments(assignments, sound_dir)
                    self.assertEqual(error.exception.status_code, 400)

    def test_reads_saved_sound_assignments(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = Path(temporary_directory) / "sound-library.json"
            config.write_text(
                json.dumps({"version": 1, "sounds": {"DoorPortal": "doors/portal.sound"}}),
                encoding="utf-8",
            )

            assignments = read_sound_library_assignments(config)

        self.assertEqual(assignments["DoorPortal"], "doors/portal.sound")
        self.assertEqual(assignments["DoorGeneric"], "")

    def test_sound_editor_upload_and_save_routes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            public_dir = Path(temporary_directory) / "public"
            app = self.create_app(public_dir)

            upload_response = asyncio.run(
                self.get_endpoint(app, "/api/tools/sounds/upload")(
                    UploadFile(filename="WAAAAAAAAAAAAH.wav", file=BytesIO(b"RIFF"))
                )
            )
            self.assertEqual(upload_response["path"], "WAAAAAAAAAAAAH.wav")
            self.assertTrue(upload_response["assignable"])
            sound_event_path = upload_response["soundEventPath"]
            self.assertEqual(
                sound_event_path,
                "__generated__/WAAAAAAAAAAAAH_wav.sound",
            )

            save_response = self.get_endpoint(app, "/api/tools/sounds/save")(
                SaveSoundLibraryBody(
                    assignments={"DoorPortal": sound_event_path},
                    falloffs={
                        sound_event_path: {
                            "referenceDistanceTiles": 2,
                            "rolloffFactor": 0.5,
                            "maxDistanceTiles": 96,
                        }
                    },
                )
            )
            self.assertEqual(save_response["assignments"]["DoorPortal"], sound_event_path)
            self.assertEqual(
                save_response["falloffs"][sound_event_path],
                {
                    "referenceDistanceTiles": 2.0,
                    "rolloffFactor": 0.5,
                    "maxDistanceTiles": 96.0,
                },
            )

            editor_data = self.get_endpoint(app, "/api/tools/sounds")()
            self.assertEqual(editor_data["assignments"]["DoorPortal"], sound_event_path)
            self.assertEqual(
                editor_data["falloffs"][sound_event_path]["maxDistanceTiles"],
                96.0,
            )
            self.assertCountEqual(
                [asset["path"] for asset in editor_data["assets"]],
                ["WAAAAAAAAAAAAH.wav", sound_event_path],
            )
            generated_asset = next(
                asset for asset in editor_data["assets"] if asset["path"] == sound_event_path
            )
            self.assertTrue(generated_asset["assignable"])
            self.assertEqual(generated_asset["sourcePath"], "WAAAAAAAAAAAAH.wav")
            self.assertEqual(
                generated_asset["previewPath"],
                "/assets/sounds/WAAAAAAAAAAAAH.wav",
            )
            generated_event = json.loads(
                (public_dir / "assets" / "sounds" / sound_event_path).read_text(encoding="utf-8")
            )
            self.assertEqual(
                generated_event["Sounds"],
                [f"sounds/pixelverse/{Path('WAAAAAAAAAAAAH.wav').stem}.vsnd"],
            )
            web_library = self.get_endpoint(app, "/api/sounds/library")()
            self.assertEqual(
                web_library["sounds"]["DoorPortal"],
                "/assets/sounds/WAAAAAAAAAAAAH.wav",
            )
            self.assertEqual(
                web_library["falloffs"]["DoorPortal"]["referenceDistanceTiles"],
                2.0,
            )

            remove_response = self.get_endpoint(app, "/api/tools/sounds/remove")(
                RemoveSoundAssetBody(assetPath=sound_event_path)
            )
            self.assertEqual(
                set(remove_response["deletedPaths"]),
                {sound_event_path, "WAAAAAAAAAAAAH.wav"},
            )
            self.assertEqual(remove_response["removedSlots"], ["DoorPortal"])
            self.assertFalse((public_dir / "assets" / "sounds" / sound_event_path).exists())
            self.assertFalse((public_dir / "assets" / "sounds" / "WAAAAAAAAAAAAH.wav").exists())
            self.assertEqual(
                self.get_endpoint(app, "/api/sounds/library")()["sounds"]["DoorPortal"],
                "",
            )
            self.assertNotIn(
                sound_event_path,
                read_sound_library_falloffs(
                    public_dir / "data" / "sound-library.json",
                ),
            )

            with self.assertRaises(HTTPException) as error:
                self.get_endpoint(app, "/api/tools/sounds/save")(
                    SaveSoundLibraryBody(assignments={"DoorPortal": "not-uploaded.sound"})
                )
            self.assertEqual(error.exception.status_code, 400)

    def test_rejects_invalid_sound_falloff_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            public_dir = Path(temporary_directory) / "public"
            sound_dir = public_dir / "assets" / "sounds"
            sound_dir.mkdir(parents=True)
            (sound_dir / "portal.sound").write_text("{}", encoding="utf-8")
            save_endpoint = self.get_endpoint(self.create_app(public_dir), "/api/tools/sounds/save")

            invalid_profiles = (
                {"referenceDistanceTiles": 0, "rolloffFactor": 0.25, "maxDistanceTiles": 40},
                {"referenceDistanceTiles": 2, "rolloffFactor": 0.25, "maxDistanceTiles": 1},
                {"referenceDistanceTiles": 1, "rolloffFactor": 1.1, "maxDistanceTiles": 40},
                {"referenceDistanceTiles": 1, "rolloffFactor": 0.25, "maxDistanceTiles": 0},
            )
            for profile in invalid_profiles:
                with self.subTest(profile=profile):
                    with self.assertRaises(HTTPException) as error:
                        save_endpoint(
                            SaveSoundLibraryBody(
                                assignments={"DoorPortal": "portal.sound"},
                                falloffs={"portal.sound": profile},
                            )
                        )
                    self.assertEqual(error.exception.status_code, 400)

    def test_sound_sync_passes_removed_paths_to_the_sync_script(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            public_dir = root / "public"
            script_path = root / "scripts" / "sync_sbox_assets.py"
            script_path.parent.mkdir(parents=True)
            script_path.write_text("", encoding="utf-8")
            app = self.create_app(public_dir)

            with patch(
                "modules.editor_tools.subprocess.run",
                return_value=SimpleNamespace(returncode=0, stdout="synced", stderr=""),
            ) as run:
                response = self.get_endpoint(app, "/api/tools/sounds/sync")(
                    SyncSoundAssetsBody(removePaths=["tone.wav", "__generated__/tone_wav.sound"])
                )

        self.assertTrue(response["ok"])
        self.assertEqual(response["output"], "synced")
        command = run.call_args.args[0]
        self.assertEqual(
            command[-4:],
            [
                "--remove-sound-path",
                "tone.wav",
                "--remove-sound-path",
                "__generated__/tone_wav.sound",
            ],
        )


if __name__ == "__main__":
    unittest.main()
