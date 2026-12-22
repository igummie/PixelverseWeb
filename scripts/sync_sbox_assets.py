from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import sys
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit


WEB_ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ROOT = WEB_ROOT / "public"
DEFAULT_SBOX_PROJECT = Path(r"D:\SBox\pixelverse")
ATLAS_EXTENSIONS = {".png", ".svg"}
TEXTURE47_EXTENSIONS = {".png"}
UTILITY_ATLAS_FILENAME = "utility_atlas.png"
UTILITY_ATLAS_MIN_WIDTH = 160
UTILITY_ATLAS_MIN_HEIGHT = 32
PLAYER_SPRITE_FILENAME = "player_placeholder.png"


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return payload


def normalized_id(value: Any) -> str:
    return str(value if value is not None else "").strip().lower()


def collect_atlas_manifests(
    payload: dict[str, Any],
    label: str,
    atlas_source_dir: Path,
    atlas_ids: set[str],
    errors: list[str],
) -> None:
    entries = payload.get("atlases", [])
    if not isinstance(entries, list):
        errors.append(f"{label}: 'atlases' must be a JSON array.")
        return

    for entry in entries:
        if not isinstance(entry, dict):
            errors.append(f"{label}: each atlas entry must be a JSON object.")
            continue

        atlas_id = normalized_id(entry.get("ATLAS_ID"))
        source = str(entry.get("SRC", "")).strip()
        if not atlas_id:
            errors.append(f"{label}: atlas entry is missing ATLAS_ID.")
        else:
            atlas_ids.add(atlas_id)

        source_path = urlsplit(source).path
        prefix = "/assets/atlases/"
        if not source_path.lower().startswith(prefix):
            errors.append(
                f"{label}: atlas {atlas_id or '<unknown>'} SRC must start with {prefix}."
            )
            continue

        filename = PurePosixPath(source_path).name
        if Path(filename).suffix.lower() not in ATLAS_EXTENSIONS:
            errors.append(
                f"{label}: unsupported atlas image type for {filename!r}; use PNG or SVG."
            )
        elif not (atlas_source_dir / filename).is_file():
            errors.append(
                f"{label}: atlas image {filename!r} referenced by SRC does not exist."
            )


def collect_seed_atlas_references(payload: dict[str, Any]) -> set[str]:
    references: set[str] = set()
    seeds = payload.get("seeds", [])
    if not isinstance(seeds, list):
        return references

    for seed in seeds:
        if not isinstance(seed, dict):
            continue
        seed_atlas = normalized_id(seed.get("SEED_ATLAS_ID", seed.get("ATLAS_ID")))
        if seed_atlas:
            references.add(seed_atlas)

        layers = seed.get("SEED_LAYERS", [])
        if isinstance(layers, list):
            for layer in layers:
                if isinstance(layer, dict):
                    atlas_id = normalized_id(layer.get("ATLAS_ID", seed_atlas))
                    if atlas_id:
                        references.add(atlas_id)

        tree = seed.get("TREE", {})
        if isinstance(tree, dict):
            for part_name in ("STALK", "LEAVES"):
                part = tree.get(part_name, {})
                if isinstance(part, dict):
                    atlas_id = normalized_id(part.get("ATLAS_ID"))
                    if atlas_id:
                        references.add(atlas_id)

    return references


def collect_texture47_ids(blocks_payload: dict[str, Any], errors: list[str]) -> set[str]:
    blocks = blocks_payload.get("blocks", [])
    if not isinstance(blocks, list):
        errors.append("blocks.json: 'blocks' must be a JSON array.")
        return set()

    result: set[str] = set()
    for block in blocks:
        if not isinstance(block, dict):
            continue

        texture47_id = normalized_id(block.get("TEXTURE47_ID"))
        has_regular_texture = isinstance(block.get("ATLAS_TEXTURE"), dict)
        if not texture47_id and not has_regular_texture:
            texture47_id = normalized_id(block.get("ATLAS_ID"))
        if texture47_id:
            result.add(texture47_id)

    return result


def validate_catalog(public_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    atlas_source_dir = public_root / "assets" / "atlases"
    texture47_source_dir = public_root / "assets" / "texture47"
    blocks_path = public_root / "data" / "blocks.json"
    seeds_path = public_root / "data" / "seeds.json"

    utility_atlas_path = atlas_source_dir / UTILITY_ATLAS_FILENAME
    if not utility_atlas_path.is_file():
        errors.append(
            f"Required utility atlas image {UTILITY_ATLAS_FILENAME!r} does not exist."
        )
    else:
        with utility_atlas_path.open("rb") as atlas_file:
            header = atlas_file.read(24)
        if (
            len(header) < 24
            or header[:8] != b"\x89PNG\r\n\x1a\n"
            or header[12:16] != b"IHDR"
        ):
            errors.append(
                f"Utility atlas {UTILITY_ATLAS_FILENAME!r} must be a valid PNG."
            )
        else:
            width, height = struct.unpack(">II", header[16:24])
            if width < UTILITY_ATLAS_MIN_WIDTH or height < UTILITY_ATLAS_MIN_HEIGHT:
                errors.append(
                    f"Utility atlas {UTILITY_ATLAS_FILENAME!r} must be at least "
                    f"{UTILITY_ATLAS_MIN_WIDTH}x{UTILITY_ATLAS_MIN_HEIGHT} "
                    "to contain five 32x32 slots."
                )

    player_sprite_path = public_root / "assets" / "sprites" / PLAYER_SPRITE_FILENAME
    if not player_sprite_path.is_file():
        errors.append(f"Required player sprite image {PLAYER_SPRITE_FILENAME!r} does not exist.")
    else:
        with player_sprite_path.open("rb") as sprite_file:
            header = sprite_file.read(24)
        if (
            len(header) < 24
            or header[:8] != b"\x89PNG\r\n\x1a\n"
            or header[12:16] != b"IHDR"
        ):
            errors.append(f"Player sprite {PLAYER_SPRITE_FILENAME!r} must be a valid PNG.")
        else:
            width, height = struct.unpack(">II", header[16:24])
            if width <= 0 or height <= 0:
                errors.append(f"Player sprite {PLAYER_SPRITE_FILENAME!r} has invalid dimensions.")

    blocks_payload = read_json(blocks_path)
    seeds_payload = read_json(seeds_path)
    atlas_ids: set[str] = set()
    collect_atlas_manifests(
        blocks_payload, "blocks.json", atlas_source_dir, atlas_ids, errors
    )
    collect_atlas_manifests(
        seeds_payload, "seeds.json", atlas_source_dir, atlas_ids, errors
    )

    blocks = blocks_payload.get("blocks", [])
    if not isinstance(blocks, list):
        errors.append("blocks.json: 'blocks' must be a JSON array.")
        blocks = []
    for block in blocks:
        if not isinstance(block, dict) or not isinstance(block.get("ATLAS_TEXTURE"), dict):
            continue
        atlas_id = normalized_id(block.get("ATLAS_ID"))
        if atlas_id and atlas_id not in atlas_ids:
            errors.append(
                f"blocks.json: block atlas {atlas_id!r} has no atlas manifest."
            )

    for atlas_id in sorted(collect_seed_atlas_references(seeds_payload) - atlas_ids):
        errors.append(
            f"seeds.json: atlas {atlas_id!r} is referenced but has no atlas manifest."
        )

    for texture47_id in sorted(collect_texture47_ids(blocks_payload, errors)):
        if not re.fullmatch(r"[a-z0-9_-]+", texture47_id):
            errors.append(f"Invalid texture47 ID {texture47_id!r}.")
            continue
        if not (texture47_source_dir / f"{texture47_id}.png").is_file():
            errors.append(
                f"Texture47 atlas image {texture47_id}.png does not exist."
            )
        config_candidates = (
            texture47_source_dir / "configs" / f"{texture47_id}.json",
            texture47_source_dir / f"{texture47_id}.json",
        )
        if not any(path.is_file() for path in config_candidates):
            warnings.append(
                f"No texture47 config found for {texture47_id}; the client will use defaults."
            )

    return errors, warnings


def sync_image_directory(
    source_dir: Path,
    destination_dir: Path,
    extensions: set[str],
    dry_run: bool,
) -> tuple[int, int]:
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Asset source directory does not exist: {source_dir}")

    files = sorted(
        path
        for path in source_dir.iterdir()
        if path.is_file() and path.suffix.lower() in extensions
    )
    if not files:
        raise FileNotFoundError(f"No supported images found in {source_dir}")

    copied = 0
    unchanged = 0
    for source in files:
        destination = destination_dir / source.name
        if destination.is_file() and source.read_bytes() == destination.read_bytes():
            print(f"Unchanged: {destination}")
            unchanged += 1
            continue

        print(f"{'Would copy' if dry_run else 'Copying'}: {source} -> {destination}")
        if not dry_run:
            destination_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        copied += 1

    return copied, unchanged


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync Pixelverse art assets into the s&box project."
    )
    parser.add_argument(
        "--sbox-project",
        type=Path,
        default=DEFAULT_SBOX_PROJECT,
        help=f"s&box project directory (default: {DEFAULT_SBOX_PROJECT})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report required copies without changing the s&box project.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    sbox_project = args.sbox_project.resolve()
    if not (sbox_project / "Code" / "pixelverse.csproj").is_file():
        print(
            f"Not a Pixelverse s&box project: {sbox_project}",
            file=sys.stderr,
        )
        return 2

    try:
        errors, warnings = validate_catalog(PUBLIC_ROOT)
        if errors:
            for error in errors:
                print(f"ERROR: {error}", file=sys.stderr)
            return 1

        for warning in warnings:
            print(f"WARNING: {warning}")

        asset_root = sbox_project / "Assets" / "ui" / "pixelverse"
        atlas_copied, atlas_unchanged = sync_image_directory(
            PUBLIC_ROOT / "assets" / "atlases",
            asset_root / "atlases",
            ATLAS_EXTENSIONS,
            args.dry_run,
        )
        texture47_copied, texture47_unchanged = sync_image_directory(
            PUBLIC_ROOT / "assets" / "texture47",
            asset_root / "texture47",
            TEXTURE47_EXTENSIONS,
            args.dry_run,
        )
        sprite_copied, sprite_unchanged = sync_image_directory(
            PUBLIC_ROOT / "assets" / "sprites",
            asset_root / "sprites",
            TEXTURE47_EXTENSIONS,
            args.dry_run,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Sync failed: {error}", file=sys.stderr)
        return 1

    action = "Would copy" if args.dry_run else "Copied"
    print(
        f"{action} {atlas_copied + texture47_copied + sprite_copied} image(s); "
        f"{atlas_unchanged + texture47_unchanged + sprite_unchanged} already up to date."
    )
    print("Definitions remain in the backend and are loaded from /api/bootstrap.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
