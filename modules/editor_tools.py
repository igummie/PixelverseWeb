from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any, Callable
from urllib.parse import quote

from modules.events import load_events_payload

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field


def _extract_number(value: Any, default: float = 0.0) -> float:
    """Coerce a possibly-structured value into a float.

    Accepts raw numbers, numeric strings, or objects like {'source': '1.0', 'parsedValue': 1}.
    Falls back to `default` on failure.
    """
    try:
        if isinstance(value, dict):
            if "parsedValue" in value:
                return float(value.get("parsedValue") or default)
            if "source" in value:
                return float(value.get("source") or default)
            # try common alias keys
            for k in ("value", "v"):
                if k in value:
                    return float(value.get(k) or default)
            return float(default)
        if value is None:
            return float(default)
        if isinstance(value, (int, float)):
            return float(value)
        # fallback try parsing string
        return float(str(value))
    except Exception:
        return float(default)


def _is_finite_numeric(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError):
        return False


ALLOWED_ITEM_TYPES = {"seed", "block", "furniture", "clothes"}
BLOCK_SOUND_TYPES = ("generic", "sandy", "hard", "super_hard", "metal")
WORLD_LOCK_SOUND_TYPES = ("generic", "heavy", "crystal")
DOOR_SOUND_TYPES = ("generic", "portal", "spring")
HURT_SOUND_TYPES = ("burn", "magic")
DEATH_SOUND_TYPES = ("sting", "explosion")
BOUNCE_SOUND_TYPES = ("boing", "spring")
SOUND_LIBRARY_SLOTS = (
    "JoinWorldSound",
    "LeaveWorldSound",
    "DeathSound",
    "BlockPunchGeneric",
    "BlockPunchSandy",
    "BlockPunchHard",
    "BlockPunchSuperHard",
    "BlockPunchMetal",
    "BlockPlaceGeneric",
    "BlockPlaceSandy",
    "BlockPlaceHard",
    "BlockPlaceSuperHard",
    "BlockPlaceMetal",
    "BlockBreakGeneric",
    "BlockBreakSandy",
    "BlockBreakHard",
    "BlockBreakSuperHard",
    "BlockBreakMetal",
    "WorldLockGeneric",
    "WorldLockHeavy",
    "WorldLockCrystal",
    "DoorGeneric",
    "DoorPortal",
    "DoorSpring",
    "HurtBurnSound",
    "HurtMagicSound",
    "DeathStingSound",
    "DeathExplosionSound",
    "BounceBoingSound",
    "BounceSpringSound",
    "TreePlantSound",
    "TreePunchSound",
    "TreeHarvestSound",
    "ItemPickupSound",
    "GemCollectSound",
)
DEFAULT_SOUND_FALLOFF = {
    "referenceDistanceTiles": 1.0,
    "rolloffFactor": 0.25,
    "maxDistanceTiles": 128.0,
}
SOUND_ASSET_EXTENSIONS = {
    ".sound",
    ".vsndevts",
    ".vsnd",
    ".wav",
    ".mp3",
    ".ogg",
    ".flac",
    ".opus",
}
SOUND_EVENT_EXTENSIONS = {".sound", ".vsndevts"}
SOUND_SOURCE_EXTENSIONS = SOUND_ASSET_EXTENSIONS - SOUND_EVENT_EXTENSIONS
SOUND_BROWSER_EXTENSIONS = {".wav", ".mp3", ".ogg", ".flac", ".opus"}
SOUND_TYPE_FIELDS = {
    "PLACE_SOUND_TYPE": BLOCK_SOUND_TYPES,
    "BREAK_SOUND_TYPE": BLOCK_SOUND_TYPES,
    "WORLD_LOCK_SOUND_TYPE": WORLD_LOCK_SOUND_TYPES,
    "DOOR_SOUND_TYPE": DOOR_SOUND_TYPES,
    "HURT_SOUND_TYPE": HURT_SOUND_TYPES,
    "DEATH_SOUND_TYPE": DEATH_SOUND_TYPES,
    "BOUNCE_SOUND_TYPE": BOUNCE_SOUND_TYPES,
}


def normalize_item_type(value: Any, default: str = "seed") -> str:
    normalized_default = str(default or "seed").strip().lower()
    if normalized_default not in ALLOWED_ITEM_TYPES:
        normalized_default = "seed"

    text = str(value or normalized_default).strip().lower()
    if text not in ALLOWED_ITEM_TYPES:
        return normalized_default
    return text


class SaveTexture47ConfigBody(BaseModel):
    atlasId: str = Field(min_length=1, max_length=64)
    columns: int = Field(ge=1, le=512)
    rows: int = Field(ge=1, le=512)
    maskOrder: list[Any] = Field(default_factory=list)
    maskVariants: dict[str, list[Any]] = Field(default_factory=dict)
    tint: str | None = None
    tintAlpha: float | None = None


class SaveRegularAtlasTextureEntry(BaseModel):
    blockId: int = Field(ge=0)
    atlasId: Any
    texture: dict[str, Any] = Field(default_factory=dict)


class SaveRegularAtlasTexturesBody(BaseModel):
    updates: list[SaveRegularAtlasTextureEntry] = Field(default_factory=list)


class SaveBlocksDataBody(BaseModel):
    blocks: list[dict[str, Any]] = Field(default_factory=list)


class SaveBlocksDocumentBody(BaseModel):
    VERSION: int = Field(default=1, ge=1)
    atlases: list[dict[str, Any]] = Field(default_factory=list)
    blocks: list[dict[str, Any]] = Field(default_factory=list)


class SaveSeedsDataBody(BaseModel):
    atlases: list[dict[str, Any]] | None = None
    seeds: list[dict[str, Any]] = Field(default_factory=list)


class SaveWeatherDataBody(BaseModel):
    # mirrors seeds body but for weather definitions
    atlases: list[dict[str, Any]] | None = None
    weather: list[dict[str, Any]] = Field(default_factory=list)


class SaveEventsDataBody(BaseModel):
    # editor will submit top-level `events` list; additional properties may be
    # included but are ignored by the server.
    events: list[dict[str, Any]] = Field(default_factory=list)


class SaveNewsDataBody(BaseModel):
    activeId: str = ""
    pages: list[dict[str, Any]] = Field(default_factory=list)


class SaveSoundLibraryBody(BaseModel):
    assignments: dict[str, Any] = Field(default_factory=dict)
    falloffs: dict[str, dict[str, Any]] | None = None


class RemoveSoundAssetBody(BaseModel):
    assetPath: str


class SyncSoundAssetsBody(BaseModel):
    removePaths: list[str] = Field(default_factory=list)


class SaveSpliceDataBody(BaseModel):
    version: int = Field(default=1, ge=1)
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)


def normalize_name(value: str | None, fallback: str = "") -> str:
    return (value or fallback).strip().lower()


def resolve_item_id(value: Any, *keys: str, default: int = -1) -> int:
    if isinstance(value, dict):
        for key in keys:
            if key not in value:
                continue
            try:
                return int(value.get(key))
            except Exception:
                continue
    try:
        return int(default)
    except Exception:
        return -1


def sanitize_asset_filename(filename: str) -> str:
    name = Path(filename or "").name
    if not name:
        return ""

    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(name).stem).strip("_")
    ext = Path(name).suffix.lower()
    if not stem or not ext:
        return ""

    return f"{stem}{ext}"


def normalize_sound_library_assignments(
    assignments: dict[str, Any],
    sound_dir: Path,
) -> dict[str, str]:
    unknown_slots = set(assignments) - set(SOUND_LIBRARY_SLOTS)
    if unknown_slots:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown sound slot(s): {', '.join(sorted(unknown_slots))}.",
        )

    sound_root = sound_dir.resolve()
    normalized: dict[str, str] = {}
    for slot in SOUND_LIBRARY_SLOTS:
        raw_path = assignments.get(slot, "")
        if not isinstance(raw_path, str):
            raise HTTPException(status_code=400, detail=f"{slot} must be a sound event path.")

        relative_path = raw_path.strip()
        if not relative_path:
            normalized[slot] = ""
            continue
        if "\\" in relative_path or ":" in relative_path:
            raise HTTPException(status_code=400, detail=f"Invalid sound event path for {slot}.")

        path_parts = relative_path.split("/")
        if any(
            not part
            or part in {".", ".."}
            or not re.fullmatch(r"[a-zA-Z0-9_.-]+", part)
            or part.startswith(".")
            for part in path_parts
        ):
            raise HTTPException(status_code=400, detail=f"Invalid sound event path for {slot}.")

        asset_path = PurePosixPath(relative_path)
        if asset_path.suffix.lower() not in SOUND_EVENT_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"{slot} must reference a .sound or .vsndevts asset.",
            )

        resolved_path = sound_dir.joinpath(*path_parts).resolve()
        try:
            resolved_path.relative_to(sound_root)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"Invalid sound event path for {slot}.") from error
        if not resolved_path.is_file():
            raise HTTPException(status_code=400, detail=f"Sound event asset not found for {slot}: {relative_path}")

        normalized[slot] = asset_path.as_posix()

    return normalized


def _read_sound_library_payload(path: Path) -> dict[str, Any] | None:
    try:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=500, detail=f"Invalid sound library configuration: {error}") from error

    if not isinstance(payload, dict) or not isinstance(payload.get("sounds"), dict):
        raise HTTPException(status_code=500, detail="Invalid sound library configuration structure.")
    return payload


def read_sound_library_assignments(path: Path) -> dict[str, str]:
    payload = _read_sound_library_payload(path)
    if payload is None:
        return {slot: "" for slot in SOUND_LIBRARY_SLOTS}

    assignments = payload["sounds"]
    result: dict[str, str] = {}
    for slot in SOUND_LIBRARY_SLOTS:
        value = assignments.get(slot, "")
        if not isinstance(value, str):
            raise HTTPException(status_code=500, detail=f"Invalid saved sound assignment for {slot}.")
        result[slot] = value
    return result


def normalize_sound_falloff_settings(
    settings: Any,
    error_status: int = 400,
) -> dict[str, float]:
    if not isinstance(settings, dict):
        raise HTTPException(status_code=error_status, detail="Sound falloff settings must be an object.")

    allowed_fields = set(DEFAULT_SOUND_FALLOFF)
    unknown_fields = set(settings) - allowed_fields
    if unknown_fields:
        raise HTTPException(
            status_code=error_status,
            detail=f"Unknown sound falloff setting(s): {', '.join(sorted(unknown_fields))}.",
        )

    limits = {
        "referenceDistanceTiles": (0.1, 128.0),
        "rolloffFactor": (0.0, 1.0),
        "maxDistanceTiles": (1.0, 512.0),
    }
    normalized: dict[str, float] = {}
    for name, default in DEFAULT_SOUND_FALLOFF.items():
        value = settings.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HTTPException(
                status_code=error_status,
                detail=f"{name} must be a finite number.",
            )
        numeric_value = float(value)
        minimum, maximum = limits[name]
        if not math.isfinite(numeric_value) or not minimum <= numeric_value <= maximum:
            raise HTTPException(
                status_code=error_status,
                detail=f"{name} must be between {minimum:g} and {maximum:g}.",
            )
        normalized[name] = numeric_value

    if normalized["referenceDistanceTiles"] > normalized["maxDistanceTiles"]:
        raise HTTPException(
            status_code=error_status,
            detail="Reference distance cannot exceed maximum distance.",
        )
    return normalized


def read_sound_library_falloffs(path: Path) -> dict[str, dict[str, float]]:
    payload = _read_sound_library_payload(path)
    if payload is None:
        return {}

    falloffs = payload.get("falloffs", {})
    if not isinstance(falloffs, dict):
        raise HTTPException(status_code=500, detail="Invalid saved sound falloff configuration.")

    result: dict[str, dict[str, float]] = {}
    for asset_path, settings in falloffs.items():
        if not isinstance(asset_path, str) or "\\" in asset_path or ":" in asset_path:
            raise HTTPException(status_code=500, detail="Invalid sound falloff asset path.")
        parts = asset_path.split("/")
        if any(
            not part
            or part in {".", ".."}
            or part.startswith(".") and part != "__generated__"
            or not re.fullmatch(r"[a-zA-Z0-9_.-]+", part)
            for part in parts
        ) or PurePosixPath(asset_path).suffix.lower() not in SOUND_EVENT_EXTENSIONS:
            raise HTTPException(status_code=500, detail="Invalid sound falloff asset path.")
        result[PurePosixPath(asset_path).as_posix()] = normalize_sound_falloff_settings(
            settings,
            error_status=500,
        )
    return result


def write_sound_library_assignments(
    path: Path,
    assignments: dict[str, str],
    falloffs: dict[str, dict[str, float]] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(
            {"version": 2, "sounds": assignments, "falloffs": falloffs or {}},
            handle,
            indent=2,
        )
        handle.write("\n")


def _safe_sound_file_path(sound_dir: Path, relative_path: str) -> Path | None:
    if "\\" in relative_path or ":" in relative_path:
        return None
    pure_path = PurePosixPath(relative_path)
    if pure_path.is_absolute() or any(
        not part or part in {".", ".."} or part.startswith(".")
        for part in pure_path.parts
    ):
        return None

    sound_root = sound_dir.resolve()
    candidate = sound_dir.joinpath(*pure_path.parts).resolve()
    try:
        candidate.relative_to(sound_root)
    except ValueError:
        return None
    return candidate


def resolve_browser_sound_source_path(
    sound_dir: Path,
    sound_event_path: str,
    generated_sources: dict[str, str] | None = None,
) -> str | None:
    source_path = (generated_sources or {}).get(sound_event_path)
    if source_path:
        if PurePosixPath(source_path).suffix.lower() in SOUND_BROWSER_EXTENSIONS:
            return source_path
        return None

    event_path = _safe_sound_file_path(sound_dir, sound_event_path)
    if event_path is None or event_path.suffix.lower() != ".sound":
        return None
    try:
        with event_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=500,
            detail=f"Invalid SoundEvent asset {sound_event_path}: {error}",
        ) from error
    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read SoundEvent asset {sound_event_path}: {error}",
        ) from error

    references = payload.get("Sounds", []) if isinstance(payload, dict) else []
    if not isinstance(references, list):
        return None

    for reference in references:
        if not isinstance(reference, str):
            continue
        resource_path = PurePosixPath(reference)
        if (
            len(resource_path.parts) < 3
            or resource_path.parts[:2] != ("sounds", "pixelverse")
        ):
            continue
        source_base = PurePosixPath(*resource_path.parts[2:]).with_suffix("")
        if any(part in {"", ".", ".."} or part.startswith(".") for part in source_base.parts):
            continue
        for extension in (".wav", ".mp3", ".ogg", ".flac", ".opus"):
            candidate_relative = source_base.with_suffix(extension).as_posix()
            candidate = _safe_sound_file_path(sound_dir, candidate_relative)
            if candidate is not None and candidate.is_file():
                return candidate_relative
    return None


def normalize_sound_asset_path(sound_dir: Path, relative_path: str) -> str:
    if "\\" in relative_path or ":" in relative_path:
        raise HTTPException(status_code=400, detail="Invalid sound asset path.")
    parts = relative_path.split("/")
    if any(
        not part
        or part in {".", ".."}
        or part.startswith(".") and part != "__generated__"
        or not re.fullmatch(r"[a-zA-Z0-9_.-]+", part)
        for part in parts
    ):
        raise HTTPException(status_code=400, detail="Invalid sound asset path.")

    pure_path = PurePosixPath(relative_path)
    if pure_path.suffix.lower() not in SOUND_ASSET_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported sound asset type.")
    asset_path = _safe_sound_file_path(sound_dir, relative_path)
    if asset_path is None:
        raise HTTPException(status_code=400, detail="Invalid sound asset path.")
    if not asset_path.is_file():
        raise HTTPException(status_code=404, detail="Sound asset not found.")
    return pure_path.as_posix()


def normalize_sound_library_falloffs(
    falloffs: dict[str, dict[str, Any]],
    sound_dir: Path,
) -> dict[str, dict[str, float]]:
    if not isinstance(falloffs, dict):
        raise HTTPException(status_code=400, detail="Sound falloffs must be an object.")

    normalized: dict[str, dict[str, float]] = {}
    seen_paths: set[str] = set()
    for raw_path, settings in falloffs.items():
        if not isinstance(raw_path, str):
            raise HTTPException(status_code=400, detail="Sound falloff asset paths must be strings.")
        asset_path = normalize_sound_asset_path(sound_dir, raw_path.strip())
        if PurePosixPath(asset_path).suffix.lower() not in SOUND_EVENT_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Falloff settings require a SoundEvent asset.")
        folded_path = asset_path.casefold()
        if folded_path in seen_paths:
            raise HTTPException(status_code=400, detail=f"Duplicate sound falloff asset: {asset_path}")
        seen_paths.add(folded_path)
        normalized[asset_path] = normalize_sound_falloff_settings(settings)
    return normalized


def ensure_sound_event_wrappers(sound_dir: Path) -> dict[str, str]:
    if not sound_dir.is_dir():
        return {}

    generated_sources: dict[str, str] = {}
    for source_path in sorted(sound_dir.rglob("*")):
        if not source_path.is_file() or source_path.suffix.lower() not in SOUND_SOURCE_EXTENSIONS:
            continue

        source_relative = PurePosixPath(source_path.relative_to(sound_dir).as_posix())
        if "__generated__" in source_relative.parts:
            continue

        wrapper_name = f"{source_path.stem}_{source_path.suffix[1:]}.sound"
        wrapper_relative = PurePosixPath("__generated__") / source_relative.parent / wrapper_name
        wrapper_path = sound_dir.joinpath(*wrapper_relative.parts)
        sound_reference = (
            PurePosixPath("sounds/pixelverse")
            / source_relative.with_suffix(".vsnd")
        ).as_posix()
        wrapper_payload = {
            "UI": False,
            "Volume": "1",
            "Pitch": "1",
            "Decibels": 70,
            "SelectionMode": "Random",
            "Sounds": [sound_reference],
            "Occlusion": True,
            "AirAbsorption": True,
            "Transmission": True,
            "OcclusionRadius": 64,
            "DistanceAttenuation": True,
            "Distance": 1500,
            "Falloff": [
                {"x": 0, "y": 1, "in": 0, "out": -1.8, "mode": "Mirrored"},
                {"x": 0.05, "y": 0.22, "in": 3.5, "out": -3.5, "mode": "Mirrored"},
                {"x": 0.2, "y": 0.04, "in": 0.16, "out": -0.16, "mode": "Mirrored"},
                {"x": 1, "y": 0, "in": 0, "out": 0, "mode": "Mirrored"},
            ],
            "__references": [],
            "__version": 1,
        }
        wrapper_text = json.dumps(wrapper_payload, indent=2) + "\n"
        wrapper_path.parent.mkdir(parents=True, exist_ok=True)
        if not wrapper_path.is_file() or wrapper_path.read_text(encoding="utf-8") != wrapper_text:
            wrapper_path.write_text(wrapper_text, encoding="utf-8")
        generated_sources[wrapper_relative.as_posix()] = source_relative.as_posix()

    return generated_sources


def sanitize_news_page(raw: Any, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None

    page_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(raw.get("id", "")).strip()).strip("-").lower()
    if not page_id:
        page_id = f"news-{index + 1}"

    image = str(raw.get("image", "")).strip()
    if image and not re.fullmatch(r"/(?:assets/news|assets/atlases)/[a-zA-Z0-9._/-]+", image):
        image = ""

    def normalize_color(value: Any, fallback: str) -> str:
        color = str(value or "").strip()
        return color.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color) else fallback

    button_action = str(raw.get("buttonAction", "close")).strip().lower()
    if button_action not in {"close", "link"}:
        button_action = "close"
    button_url = str(raw.get("buttonUrl", "")).strip()[:500]
    if button_url and not re.fullmatch(r"(?:https?://|/)[^\s<>\"]+", button_url, re.IGNORECASE):
        button_url = ""

    try:
        revision = max(1, int(raw.get("revision", 1) or 1))
    except Exception:
        revision = 1

    return {
        "id": page_id[:80],
        "title": str(raw.get("title", "Untitled news")).strip()[:120] or "Untitled news",
        "image": image,
        "markdown": str(raw.get("markdown", "")).strip()[:20000],
        "background": normalize_color(raw.get("background"), "#f4eee2"),
        "border": normalize_color(raw.get("border"), "#e6b35a"),
        "textColor": normalize_color(raw.get("textColor"), "#26353b"),
        "buttonLabel": str(raw.get("buttonLabel", "Continue")).strip()[:80] or "Continue",
        "buttonAction": button_action,
        "buttonUrl": button_url,
        "revision": revision,
        "updatedAt": int(raw.get("updatedAt", 0) or 0),
    }


def normalize_atlas_id_value(value: Any) -> int | str | None:
    if isinstance(value, bool):
        return None

    if isinstance(value, int):
        return value

    if isinstance(value, float) and value.is_integer():
        return int(value)

    text = str(value or "").strip()
    if not text:
        return None

    if re.fullmatch(r"-?[0-9]+", text):
        try:
            return int(text)
        except Exception:
            return None

    lowered = text.lower()
    if re.fullmatch(r"[a-z0-9_-]+", lowered):
        return lowered

    return None


def normalize_texture47_id(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None

    if re.fullmatch(r"[a-z0-9_-]+", text):
        return text

    return None


def normalize_atlas_texture_rect(value: Any) -> dict[str, int] | None:
    if not isinstance(value, dict):
        return None

    try:
        x = int(value.get("x", 0))
        y = int(value.get("y", 0))
        w = int(value.get("w", 0))
        h = int(value.get("h", 0))
    except Exception:
        return None

    if x < 0 or y < 0 or w <= 0 or h <= 0:
        return None

    return {
        "x": x,
        "y": y,
        "w": w,
        "h": h,
    }

def normalize_atlas_texture_variants(value: Any) -> list[dict[str, int]] | None:
    """Return a list of normalized texture rects or ``None`` if invalid.

    Used by the atlas/block editors when users specify multiple alternate
    textures for a single block. Each entry must be an object compatible with
    :func:`normalize_atlas_texture_rect`.  Empty or malformed lists are treated
    as ``None`` so that they are omitted from the final payload.
    """

    if not isinstance(value, list):
        return None

    variants: list[dict[str, int]] = []
    for entry in value:
        rect = normalize_atlas_texture_rect(entry)
        if rect:
            variants.append(rect)

    return variants if variants else None


def compact_block_for_storage(block: dict[str, Any]) -> dict[str, Any]:
    compacted: dict[str, Any] = {}
    block_item_id = resolve_item_id(block, "ITEM_ID", "ID", default=-1)
    if block_item_id < 0:
        block_item_id = 0

    key_order = [
        "ITEM_ID",
        "ID",
        "NAME",
        "BLOCK_TYPE",
        "ATLAS_ID",
        "TEXTURE47_ID",
        "ATLAS_TEXTURE",
        "ATLAS_TEXTURE_VARIANTS",
        "OCCUPIED_ATLAS_TEXTURE",
        "TRIGGERED_ATLAS_TEXTURE",
        "ANIM_FRAMES",
        "ANIM_FIRST_SECONDS",
        "TOUGHNESS",
        "DAMAGE",
        "BURN_DAMAGE",
        "BOUNCE_STRENGTH",
        "PLACE_SOUND_TYPE",
        "BREAK_SOUND_TYPE",
        "WORLD_LOCK_SOUND_TYPE",
        "DOOR_SOUND_TYPE",
        "HURT_SOUND_TYPE",
        "DEATH_SOUND_TYPE",
        "BOUNCE_SOUND_TYPE",
        "GEM_CHANCE",
        "GEM_AMOUNT",
        "GEM_AMOUNT_VAR",
        "SEED_IDS",
        "SEED_DROP_ID",
        "SEED_DROP_CHANCE",
        "SEED_DROPS",
        "PLACEABLE",
        "BREAKABLE",
    ]

    atlas_id_value = block.get("ATLAS_ID")
    normalized_atlas_id = normalize_atlas_id_value(atlas_id_value)
    if normalized_atlas_id is not None:
        atlas_id_value = normalized_atlas_id

    texture47_id = normalize_texture47_id(block.get("TEXTURE47_ID"))
    block_type = str(block.get("BLOCK_TYPE", "")).strip().upper()

    has_atlas_texture_rect = normalize_atlas_texture_rect(block.get("ATLAS_TEXTURE")) is not None

    # A string ATLAS_ID alone doesn't mean texture47 -- regular atlases (like a
    # user-uploaded PNG atlas) can also have string IDs. Only treat the block
    # as texture47 when it has no explicit atlas texture rect to fall back on.
    uses_texture47 = bool(texture47_id) or (
        isinstance(atlas_id_value, str) and bool(str(atlas_id_value).strip()) and not has_atlas_texture_rect
    )

    normalized_values: dict[str, Any] = {}
    for key, value in block.items():
        next_value = value
        if key == "ITEM_TYPE":
            continue
        if key == "DAMAGE":
            if block_type != "HURT":
                continue
            if (
                not _is_finite_numeric(value)
                or int(value) != value
                or not 1 <= value <= 100
            ):
                raise HTTPException(
                    status_code=400,
                    detail="DAMAGE must be a whole number from 1 to 100.",
                )
            next_value = int(value)
        if key == "BURN_DAMAGE":
            if block_type != "BURN":
                continue
            if (
                not _is_finite_numeric(value)
                or int(value) != value
                or not 1 <= value <= 100
            ):
                raise HTTPException(
                    status_code=400,
                    detail="BURN_DAMAGE must be a whole number from 1 to 100.",
                )
            next_value = int(value)
        if key == "BOUNCE_STRENGTH":
            if block_type not in {"BOUNCE", "BOUNCE_ROUND", "HURT", "BURN"}:
                continue
            if (
                not _is_finite_numeric(value)
                or not 0 <= value <= 200
            ):
                raise HTTPException(
                    status_code=400,
                    detail="BOUNCE_STRENGTH must be a number from 0 to 200.",
                )
            next_value = float(value)
        if key in SOUND_TYPE_FIELDS:
            if key == "WORLD_LOCK_SOUND_TYPE" and block_type != "WORLD_LOCK":
                continue
            if key == "DOOR_SOUND_TYPE" and block_type not in {"DOOR_ENTERABLE", "DOOR_WALKABLE"}:
                continue
            if key == "HURT_SOUND_TYPE" and block_type not in {"HURT", "BURN"}:
                continue
            if key == "DEATH_SOUND_TYPE" and block_type != "DEATH":
                continue
            if key == "BOUNCE_SOUND_TYPE" and block_type not in {"BOUNCE", "BOUNCE_ROUND"}:
                continue
            if not isinstance(value, str):
                raise HTTPException(
                    status_code=400,
                    detail=f"{key} must be one of: {', '.join(SOUND_TYPE_FIELDS[key])}.",
                )
            normalized_sound_type = value.strip().lower().replace("-", "_").replace(" ", "_")
            if normalized_sound_type not in SOUND_TYPE_FIELDS[key]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid {key}: {value!r}. Allowed values: {', '.join(SOUND_TYPE_FIELDS[key])}.",
                )
            next_value = normalized_sound_type
        if key in {"ITEM_ID", "ID"}:
            next_value = int(block_item_id)

        if key == "ATLAS_ID":
            next_value = atlas_id_value

        if key == "TEXTURE47_ID":
            next_value = texture47_id

        if key == "ATLAS_TEXTURE_VARIANTS":
            # coerce each entry to a normalized rect list; drop if invalid/empty
            variants = normalize_atlas_texture_variants(value)
            if variants is None:
                # treat as absent
                continue
            next_value = variants

        if key == "OCCUPIED_ATLAS_TEXTURE":
            occupied_texture = normalize_atlas_texture_rect(value)
            if block_type != "DOOR_WALKABLE" or occupied_texture is None:
                continue
            next_value = occupied_texture

        if key == "TRIGGERED_ATLAS_TEXTURE":
            triggered_texture = normalize_atlas_texture_rect(value)
            if block_type not in {"BOUNCE", "BOUNCE_ROUND"} or triggered_texture is None:
                continue
            next_value = triggered_texture

        # Texture47 blocks derive tile data from mask config, so explicit atlas
        # rect (or any regular atlas variants) is redundant and therefore
        # stripped out.
        if key == "ATLAS_TEXTURE" and uses_texture47:
            continue
        if key == "ATLAS_TEXTURE_VARIANTS" and uses_texture47:
            continue

        # Keep payload compact by omitting false boolean flags. BREAKABLE is intentionally
        # excluded here because runtime currently defaults missing BREAKABLE to true.
        if isinstance(next_value, bool) and next_value is False and key != "BREAKABLE":
            continue

        normalized_values[key] = next_value

    normalized_values["ITEM_ID"] = int(block_item_id)
    normalized_values["ID"] = int(block_item_id)

    if texture47_id is not None:
        normalized_values["TEXTURE47_ID"] = texture47_id

    for key in key_order:
        if key in normalized_values:
            compacted[key] = normalized_values.pop(key)

    for key in sorted(normalized_values.keys()):
        compacted[key] = normalized_values[key]

    return compacted


def compact_blocks_payload_for_storage(payload: dict[str, Any]) -> None:
    blocks = payload.get("blocks")
    if not isinstance(blocks, list):
        return

    compacted_blocks: list[Any] = []
    for block in blocks:
        if isinstance(block, dict):
            compacted_blocks.append(compact_block_for_storage(block))
            continue
        compacted_blocks.append(block)

    payload["blocks"] = compacted_blocks


def sanitize_tree_part_entry(value: Any) -> dict[str, Any] | None:
    """Sanitize a single tree visual part (LEAVES or STALK): ATLAS_ID + ATLAS_TEXTURE + optional own TINT."""
    if not isinstance(value, dict):
        return None

    atlas_id = normalize_atlas_id_value(value.get("ATLAS_ID"))
    texture = normalize_atlas_texture_rect(value.get("ATLAS_TEXTURE"))
    tint = normalize_tint_color(value.get("TINT"))
    if atlas_id is None and texture is None and not tint:
        return None

    output: dict[str, Any] = {}
    if atlas_id is not None:
        output["ATLAS_ID"] = atlas_id
    if texture is not None:
        output["ATLAS_TEXTURE"] = texture
    if tint:
        output["TINT"] = tint

    return output


def sanitize_seed_drop_entry(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        try:
            seed_id = int(value)
        except Exception:
            return None
        if seed_id < 0:
            return None
        return {"ITEM_ID": seed_id, "SEED_ID": seed_id, "CHANCE": 1.0, "COUNT": 1}

    seed_id = resolve_item_id(value, "ITEM_ID", "SEED_ID", "ID", "id", default=-1)
    if seed_id < 0:
        return None

    try:
        chance = float(value.get("CHANCE", value.get("chance", 1.0)))
    except Exception:
        chance = 1.0
    chance = max(0.0, min(1.0, chance))

    try:
        count = int(value.get("COUNT", value.get("count", 1)))
    except Exception:
        count = 1

    try:
        min_count = int(value.get("MIN", value.get("min", count)))
    except Exception:
        min_count = count

    try:
        max_count = int(value.get("MAX", value.get("max", count)))
    except Exception:
        max_count = count

    min_count = max(0, min_count)
    max_count = max(min_count, max_count)

    output: dict[str, Any] = {
        "ITEM_ID": seed_id,
        "SEED_ID": seed_id,
        "CHANCE": round(chance, 4),
    }

    if min_count == max_count:
        output["COUNT"] = min_count
    else:
        output["MIN"] = min_count
        output["MAX"] = max_count

    return output


def sanitize_fruit_drop_entry(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        try:
            item_id = int(value)
        except Exception:
            return None
        if item_id < 0:
            return None
        return {
            "ITEM_TYPE": "seed",
            "ITEM_ID": item_id,
            "CHANCE": 1.0,
            "MIN": 1,
            "MAX": 1,
        }

    item_id = -1
    for key in ("ITEM_ID", "item_id", "ID", "SEED_ID", "id"):
        if key not in value:
            continue
        try:
            item_id = int(value.get(key))
            break
        except Exception:
            continue
    if item_id < 0:
        return None

    item_type_value = value.get("ITEM_TYPE", value.get("item_type", value.get("TYPE", value.get("type"))))

    try:
        chance = float(value.get("CHANCE", value.get("chance", 1.0)))
    except Exception:
        chance = 1.0
    chance = max(0.0, min(1.0, chance))

    try:
        count = int(value.get("COUNT", value.get("count", 1)))
    except Exception:
        count = 1

    try:
        min_count = int(value.get("MIN", value.get("min", count)))
    except Exception:
        min_count = count

    try:
        max_count = int(value.get("MAX", value.get("max", count)))
    except Exception:
        max_count = count

    min_count = max(0, min_count)
    max_count = max(min_count, max_count)

    output = {
        "ITEM_ID": int(item_id),
        "CHANCE": round(chance, 4),
        "MIN": int(min_count),
        "MAX": int(max_count),
    }
    if item_type_value is not None:
        output["ITEM_TYPE"] = normalize_item_type(item_type_value, default="seed")
    return output


def normalize_tint_color(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""

    if re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        return text.lower()

    if re.fullmatch(r"#[0-9a-fA-F]{8}", text):
        return text.lower()

    return ""


def sanitize_seed_layer_entry(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None

    atlas_id = normalize_atlas_id_value(value.get("ATLAS_ID"))
    texture = normalize_atlas_texture_rect(value.get("ATLAS_TEXTURE"))
    if atlas_id is None or texture is None:
        return None

    output: dict[str, Any] = {
        "ATLAS_ID": atlas_id,
        "ATLAS_TEXTURE": texture,
    }
    tint = normalize_tint_color(value.get("TINT"))
    if tint:
        output["TINT"] = tint
    try:
        tint_alpha = max(0.0, min(1.0, float(value.get("TINT_ALPHA", 0.35))))
    except Exception:
        tint_alpha = 0.35
    if tint_alpha != 0.35:
        output["TINT_ALPHA"] = tint_alpha
    try:
        opacity = max(0.0, min(1.0, float(value.get("OPACITY", 1.0))))
    except Exception:
        opacity = 1.0
    if opacity != 1.0:
        output["OPACITY"] = opacity
    return output


def sanitize_seed_entry(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None

    seed_id = resolve_item_id(value, "ITEM_ID", "SEED_ID", "ID", default=-1)
    if seed_id < 0:
        return None

    name = str(value.get("NAME", "")).strip()
    if not name:
        name = f"SEED_{seed_id}"

    try:
        growtime = max(0, int(value.get("GROWTIME", 0)))
    except Exception:
        growtime = 0

    seed_atlas_id = normalize_atlas_id_value(value.get("SEED_ATLAS_ID"))
    seed_atlas_texture = normalize_atlas_texture_rect(value.get("SEED_ATLAS_TEXTURE"))
    seed_tint = normalize_tint_color(value.get("SEED_TINT"))
    seed_layers: list[dict[str, Any]] = []
    raw_seed_layers = value.get("SEED_LAYERS", [])
    if isinstance(raw_seed_layers, list):
        for raw_layer in raw_seed_layers[:8]:
            layer = sanitize_seed_layer_entry(raw_layer)
            if layer is not None:
                seed_layers.append(layer)

    # tree-related fields
    tree_leaves: dict[str, Any] | None = None
    tree_stalk: dict[str, Any] | None = None
    tree_drops: list[dict[str, Any]] = []
    fruit_drops: list[dict[str, Any]] = []
    tree_tint = ""
    # gem settings default to 0
    tree_gem_chance = 0.0
    tree_gem_amount_min = 0
    tree_gem_amount_max = 0
    # hits required to break a tree while it is still growing
    tree_toughness = 5
    # chance a destroyed immature tree drops its own seed for replanting
    tree_seed_drop_chance = 0.4

    raw_tree = value.get("TREE")
    raw_tree_drops: Any = value.get("TREE_DROPS", [])
    raw_fruit_drops: Any = value.get("FRUIT_DROPS", [])

    if isinstance(raw_tree, dict):
        tree_tint = normalize_tint_color(raw_tree.get("TINT"))
        tree_leaves = sanitize_tree_part_entry(raw_tree.get("LEAVES"))
        tree_stalk = sanitize_tree_part_entry(raw_tree.get("STALK"))
        if isinstance(raw_tree.get("DROPS"), list):
            raw_tree_drops = raw_tree.get("DROPS", [])
        if isinstance(raw_tree.get("FRUIT_DROPS"), list):
            raw_fruit_drops = raw_tree.get("FRUIT_DROPS", [])

        # gem drop settings inside TREE
        try:
            tree_gem_chance = float(raw_tree.get("GEM_CHANCE", raw_tree.get("TREE_GEM_CHANCE", 0.0)))
        except Exception:
            tree_gem_chance = 0.0
        try:
            tree_gem_amount_min = int(raw_tree.get("GEM_AMOUNT_MIN", raw_tree.get("GEM_AMOUNT", 0)))
        except Exception:
            tree_gem_amount_min = 0
        try:
            tree_gem_amount_max = int(raw_tree.get("GEM_AMOUNT_MAX", raw_tree.get("GEM_AMOUNT", 0)))
        except Exception:
            tree_gem_amount_max = 0
        try:
            tree_toughness = max(1, int(raw_tree.get("TOUGHNESS", 5)))
        except Exception:
            tree_toughness = 5
        try:
            tree_seed_drop_chance = max(0.0, min(1.0, float(raw_tree.get("SEED_DROP_CHANCE", 0.4))))
        except Exception:
            tree_seed_drop_chance = 0.4

    if isinstance(raw_tree_drops, list):
        for raw_drop in raw_tree_drops:
            drop = sanitize_seed_drop_entry(raw_drop)
            if drop is not None:
                tree_drops.append(drop)

    if isinstance(raw_fruit_drops, list):
        for raw_fruit_drop in raw_fruit_drops:
            fruit_drop = sanitize_fruit_drop_entry(raw_fruit_drop)
            if fruit_drop is not None:
                fruit_drops.append(fruit_drop)

    output: dict[str, Any] = {
        "ITEM_ID": seed_id,
        "ITEM_TYPE": "seed",
        "SEED_ID": seed_id,
        "NAME": name,
        "GROWTIME": growtime,
    }

    if fruit_drops:
        output["FRUIT_DROPS"] = fruit_drops

    if seed_atlas_id is not None:
        output["SEED_ATLAS_ID"] = seed_atlas_id
    if seed_atlas_texture is not None:
        output["SEED_ATLAS_TEXTURE"] = seed_atlas_texture
    if seed_tint:
        output["SEED_TINT"] = seed_tint
    if seed_layers:
        output["SEED_LAYERS"] = seed_layers
    # only create TREE object if there are any settings to persist
    if (
        tree_tint
        or tree_leaves
        or tree_stalk
        or tree_drops
        or tree_gem_chance
        or tree_gem_amount_min
        or tree_gem_amount_max
        or tree_toughness != 5
        or tree_seed_drop_chance != 0.4
    ):
        output["TREE"] = {}
        if tree_tint:
            output["TREE"]["TINT"] = tree_tint
        if tree_leaves:
            output["TREE"]["LEAVES"] = tree_leaves
        if tree_stalk:
            output["TREE"]["STALK"] = tree_stalk
        if tree_drops:
            output["TREE"]["DROPS"] = tree_drops
        # include gem settings even if zero so they are explicit when edited
        output["TREE"]["GEM_CHANCE"] = float(tree_gem_chance)
        output["TREE"]["TOUGHNESS"] = int(tree_toughness)
        output["TREE"]["SEED_DROP_CHANCE"] = float(tree_seed_drop_chance)
        output["TREE"]["GEM_AMOUNT_MIN"] = int(tree_gem_amount_min)
        output["TREE"]["GEM_AMOUNT_MAX"] = int(max(tree_gem_amount_min, tree_gem_amount_max))

    return output


def sanitize_weather_entry(value: Any) -> dict[str, Any] | None:
    """Ensure a single background spec conforms to expected structure.

    Backdrops are now independent resources with their own BACKGROUND_ID
    and optional BACKGROUND_COLOR.  Layers can be of type "atlas", "color",
    or "shape".  Parallax/scroll/loop effects apply to all layer types except
    simple full-color fills.
    """
    if not isinstance(value, dict):
        return None

    # prefer explicit WEATHER_ID, fall back to legacy ITEM_ID
    try:
        weather_id = int(value.get("WEATHER_ID", value.get("ITEM_ID", -1)))
    except Exception:
        weather_id = -1
    if weather_id < 0:
        return None

    name = str(value.get("NAME", "")).strip()
    if not name:
        name = f"WEATHER_{weather_id}"

    weather_color = normalize_tint_color(value.get("WEATHER_COLOR"))

    raw_layers = value.get("LAYERS", [])
    layers: list[dict[str, Any]] = []
    if isinstance(raw_layers, list):
        for raw in raw_layers:
            if not isinstance(raw, dict):
                continue
            typ = str(raw.get("TYPE", "atlas")).lower()
            common: dict[str, Any] = {}
            common["VISIBLE"] = bool(raw.get("VISIBLE", True))
            # parse universal effects (robustly accept numbers, strings, or structured objects)
            common["PARALLAX_X"] = round(_extract_number(raw.get("PARALLAX_X", 1), 1), 4)
            common["PARALLAX_Y"] = round(_extract_number(raw.get("PARALLAX_Y", 1), 1), 4)
            common["SCROLL_X"] = round(_extract_number(raw.get("SCROLL_X", 0), 0) or 0, 4)
            common["SCROLL_Y"] = round(_extract_number(raw.get("SCROLL_Y", 0), 0) or 0, 4)
            common["LOOP_X"] = bool(raw.get("LOOP_X", False))
            common["LOOP_Y"] = bool(raw.get("LOOP_Y", False))
            # existing behaviour: LOOP flags enabled
            # new option: TILE controls whether layer is tiled repeatedly
            common["TILE"] = bool(raw.get("TILE", False))
            common["WRAP_BUFFER"] = round(_extract_number(raw.get("WRAP_BUFFER", 0), 0) or 0, 4)

            if typ == "atlas":
                atlas_id = normalize_atlas_id_value(raw.get("ATLAS_ID"))
                texture = normalize_atlas_texture_rect(raw.get("ATLAS_TEXTURE"))
                if atlas_id is None or texture is None:
                    continue
                layer = {"TYPE": "atlas", "ATLAS_ID": atlas_id, "ATLAS_TEXTURE": texture}
                layer.update(common)
                # keep option to render in front of everything
                layer["IN_FRONT"] = bool(raw.get("IN_FRONT", False))
                # Always persist atlas transform/meta fields (coerce structured values)
                layer["OPACITY"] = round(_extract_number(raw.get("OPACITY", raw.get("opacity", 1)), 1) or 1, 4)
                layer["SCALE"] = round(_extract_number(raw.get("SCALE", raw.get("scale", 1)), 1) or 1, 4)
                rot = _extract_number(raw.get("ROTATION", raw.get("rotation", 0)), 0) % 360
                layer["ROTATION"] = round(rot, 2)
                # flips
                layer["FLIP_X"] = bool(raw.get("FLIP_X", raw.get("flip_x", False)))
                layer["FLIP_Y"] = bool(raw.get("FLIP_Y", raw.get("flip_y", False)))
                # offsets (allow several naming variants)
                layer["offsetX"] = round(_extract_number(raw.get("offsetX", raw.get("offset_x", raw.get("OFFSET_X", 0))), 0), 4)
                layer["offsetY"] = round(_extract_number(raw.get("offsetY", raw.get("offset_y", raw.get("OFFSET_Y", 0))), 0), 4)

                layers.append(layer)
            elif typ == "color":
                color = normalize_tint_color(raw.get("COLOR"))
                if not color:
                    continue
                layer = {"TYPE": "color", "COLOR": color}
                layer.update(common)
                layer["IN_FRONT"] = bool(raw.get("IN_FRONT", False))
                layers.append(layer)
            elif typ == "shape":
                shape = str(raw.get("SHAPE", "rect")).lower()
                if shape not in {"rect", "circle"}:
                    shape = "rect"
                color = normalize_tint_color(raw.get("COLOR"))
                if not color:
                    continue
                rect = normalize_atlas_texture_rect(raw.get("RECT") or raw.get("ATLAS_TEXTURE") or {}) or {"x": 0, "y": 0, "w": 0, "h": 0}
                # rotation in degrees
                rot = _extract_number(raw.get("ROTATION", raw.get("rotation", 0)), 0) % 360
                layer = {"TYPE": "shape", "SHAPE": shape, "COLOR": color, "RECT": rect}
                if rot != 0:
                    layer["ROTATION"] = round(rot, 2)
                layer.update(common)
                layer["IN_FRONT"] = bool(raw.get("IN_FRONT", False))
                layers.append(layer)
            else:
                # unknown type
                continue

    output: dict[str, Any] = {"WEATHER_ID": weather_id, "NAME": name, "LAYERS": layers}
    if weather_color:
        output["WEATHER_COLOR"] = weather_color
    return output




def sanitize_event_entry(value: Any) -> dict[str, Any] | None:
    """Basic validation for events (id/name/type) but otherwise passthrough."""
    if not isinstance(value, dict):
        return None
    try:
        eid = int(value.get("EVENT_ID", value.get("ID", -1)))
    except Exception:
        eid = -1
    if eid < 0:
        return None
    name = str(value.get("NAME", "")).strip() or f"EVENT_{eid}"
    etype = str(value.get("TYPE", "GEM")).strip().upper()
    if etype not in {"GEM", "PINATA"}:
        etype = "GEM"
    output: dict[str, Any] = {"EVENT_ID": eid, "NAME": name, "TYPE": etype}
    for key, val in value.items():
        if key in output:
            continue
        output[key] = val
    return output


def load_texture47_configs(public_dir: Path, atlas_ids: set[str]) -> dict[str, dict[str, Any]]:
    configs: dict[str, dict[str, Any]] = {}
    config_dir = public_dir / "assets" / "texture47" / "configs"
    fallback_dir = public_dir / "assets" / "texture47"

    for atlas_id in atlas_ids:
        if not re.fullmatch(r"[a-z0-9_-]+", atlas_id):
            continue

        candidates = [
            config_dir / f"{atlas_id}.json",
            fallback_dir / f"{atlas_id}.json",
        ]

        loaded: dict[str, Any] | None = None
        for path in candidates:
            if not path.exists() or not path.is_file():
                continue

            try:
                with path.open("r", encoding="utf-8") as handle:
                    parsed = json.load(handle)
                if isinstance(parsed, dict):
                    loaded = parsed
                    break
            except Exception:
                continue

        if loaded is not None:
            configs[atlas_id] = loaded

    return configs


def _trigger_refresh(refresh_callback: Callable[..., None]) -> None:
    try:
        refresh_callback(force=True)
    except TypeError:
        refresh_callback(True)


def register_editor_routes(
    app: FastAPI,
    *,
    public_dir: Path,
    blocks_path: Path,
    seeds_path: Path,
    weather_path: Path,
    events_path: Path,
    news_path: Path,
    splices_path: Path,
    load_blocks_payload: Callable[[], dict[str, Any]],
    load_seeds_payload: Callable[[], dict[str, Any]],
    load_weather_payload: Callable[[], dict[str, Any]],
    refresh_block_definitions_if_changed: Callable[..., None],
) -> None:
    @app.get("/api/tools/splices/editor-data")
    def get_splices_editor_data() -> dict[str, Any]:
        try:
            with splices_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError):
            payload = {"version": 1, "nodes": [], "edges": []}

        if not isinstance(payload, dict):
            payload = {"version": 1, "nodes": [], "edges": []}

        return {
            "version": max(1, int(payload.get("version", 1) or 1)),
            "nodes": payload.get("nodes", []) if isinstance(payload.get("nodes"), list) else [],
            "edges": payload.get("edges", []) if isinstance(payload.get("edges"), list) else [],
        }

    @app.post("/api/tools/splices/save-data")
    def save_splices_data(payload: SaveSpliceDataBody) -> dict[str, Any]:
        nodes: list[dict[str, Any]] = []
        node_ids: set[str] = set()
        for raw_node in payload.nodes:
            if not isinstance(raw_node, dict):
                raise HTTPException(status_code=400, detail="Each splice node must be an object")
            node_id = str(raw_node.get("id", "")).strip()
            node_type = str(raw_node.get("type", "")).strip().lower()
            if not node_id or len(node_id) > 80 or node_id in node_ids:
                raise HTTPException(status_code=400, detail="Splice nodes need unique ids")
            if node_type not in {"seed", "basic", "advance"}:
                raise HTTPException(status_code=400, detail=f"Unsupported splice node type: {node_type}")
            node_ids.add(node_id)
            nodes.append({
                "id": node_id,
                "type": "seed",
                "x": max(-10000, min(10000, float(raw_node.get("x", 0) or 0))),
                "y": max(-10000, min(10000, float(raw_node.get("y", 0) or 0))),
                "data": raw_node.get("data") if isinstance(raw_node.get("data"), dict) else {},
            })

        edges: list[dict[str, str]] = []
        seen_edges: set[tuple[str, int]] = set()
        for raw_edge in payload.edges:
            if not isinstance(raw_edge, dict):
                continue
            source = str(raw_edge.get("source", "")).strip()
            target = str(raw_edge.get("target", "")).strip()
            try:
                target_port = int(raw_edge.get("targetPort", raw_edge.get("target_port", 0)))
            except (TypeError, ValueError):
                target_port = 0
            if target_port not in {0, 1}:
                continue
            edge_key = (source, target_port)
            if source not in node_ids or target not in node_ids or source == target or edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)
            edges.append({"source": source, "target": target, "targetPort": target_port})

        with splices_path.open("w", encoding="utf-8") as handle:
            json.dump({"version": payload.version, "nodes": nodes, "edges": edges}, handle, indent=2)
            handle.write("\n")

        return {"ok": True, "path": "data/splices.json", "nodeCount": len(nodes), "edgeCount": len(edges)}

    @app.get("/api/tools/news")
    def get_news_editor_data() -> dict[str, Any]:
        try:
            with news_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError):
            payload = {"activeId": "", "pages": []}

        pages = []
        for index, raw in enumerate(payload.get("pages", [])):
            page = sanitize_news_page(raw, index)
            if page:
                pages.append(page)
        return {"activeId": str(payload.get("activeId", "")), "pages": pages}

    @app.post("/api/tools/news/save")
    def save_news_data(payload: SaveNewsDataBody) -> dict[str, Any]:
        try:
            with news_path.open("r", encoding="utf-8") as handle:
                previous_document = json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError):
            previous_document = {"pages": []}
        previous_pages = {
            page["id"]: page
            for index, raw in enumerate(previous_document.get("pages", []))
            if (page := sanitize_news_page(raw, index))
        }
        pages: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        now = int(time.time())
        for index, raw in enumerate(payload.pages):
            page = sanitize_news_page(raw, index)
            if page is None or page["id"] in seen_ids:
                raise HTTPException(status_code=400, detail="News pages need unique valid ids")
            seen_ids.add(page["id"])
            previous = previous_pages.get(page["id"])
            content_changed = not previous or any(page[key] != previous.get(key) for key in ("title", "image", "markdown", "background", "border", "textColor", "buttonLabel", "buttonAction", "buttonUrl"))
            page["revision"] = max(1, int(previous.get("revision", 0) if previous and not content_changed else page["revision"] + 1))
            page["updatedAt"] = now
            pages.append(page)

        active_id = str(payload.activeId or "").strip().lower()
        if active_id and active_id not in seen_ids:
            raise HTTPException(status_code=400, detail="Active news page does not exist")

        previous_active_id = str(previous_document.get("activeId", "")).strip().lower()
        try:
            previous_active_revision = max(1, int(previous_document.get("activeRevision", 1) or 1))
        except Exception:
            previous_active_revision = 1
        active_revision = previous_active_revision + 1 if active_id != previous_active_id else previous_active_revision

        with news_path.open("w", encoding="utf-8") as handle:
            json.dump({"activeId": active_id, "activeRevision": active_revision, "pages": pages}, handle, indent=2)
            handle.write("\n")
        return {"ok": True, "activeId": active_id, "activeRevision": active_revision, "pageCount": len(pages)}

    @app.post("/api/tools/news/upload")
    async def upload_news_image(file: UploadFile = File(...)) -> dict[str, Any]:
        allowed_extensions = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
        safe_name = sanitize_asset_filename(file.filename or "")
        if not safe_name or Path(safe_name).suffix.lower() not in allowed_extensions:
            raise HTTPException(status_code=400, detail="Unsupported news image type")

        news_dir = public_dir / "assets" / "news"
        news_dir.mkdir(parents=True, exist_ok=True)
        data = await file.read()
        if not data or len(data) > 8 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="News image must be under 8MB")
        (news_dir / safe_name).write_bytes(data)
        return {"ok": True, "src": f"/assets/news/{safe_name}"}

    @app.get("/api/tools/sounds")
    def get_sound_editor_data() -> dict[str, Any]:
        sound_dir = public_dir / "assets" / "sounds"
        config_path = public_dir / "data" / "sound-library.json"
        sound_dir.mkdir(parents=True, exist_ok=True)
        generated_sources = ensure_sound_event_wrappers(sound_dir)
        assets = []
        for asset in sorted(sound_dir.rglob("*")):
            if not asset.is_file() or asset.suffix.lower() not in SOUND_ASSET_EXTENSIONS:
                continue
            relative_path = asset.relative_to(sound_dir).as_posix()
            asset_data = {
                "path": relative_path,
                "extension": asset.suffix.lower(),
                "assignable": asset.suffix.lower() in SOUND_EVENT_EXTENSIONS,
            }
            if relative_path in generated_sources:
                asset_data["sourcePath"] = generated_sources[relative_path]
            preview_source = resolve_browser_sound_source_path(
                sound_dir,
                relative_path,
                generated_sources,
            )
            if preview_source is None and asset.suffix.lower() in SOUND_BROWSER_EXTENSIONS:
                preview_source = relative_path
            if preview_source:
                asset_data["previewPath"] = (
                    f"/assets/sounds/{quote(preview_source, safe='/')}"
                )
            assets.append(asset_data)
        return {
            "assets": assets,
            "assignments": read_sound_library_assignments(config_path),
            "falloffs": read_sound_library_falloffs(config_path),
        }

    @app.get("/api/sounds/library")
    def get_public_sound_library() -> dict[str, Any]:
        sound_dir = public_dir / "assets" / "sounds"
        config_path = public_dir / "data" / "sound-library.json"
        sound_dir.mkdir(parents=True, exist_ok=True)
        generated_sources = ensure_sound_event_wrappers(sound_dir)
        assignments = normalize_sound_library_assignments(
            read_sound_library_assignments(config_path),
            sound_dir,
        )
        asset_falloffs = read_sound_library_falloffs(config_path)
        sounds = {}
        falloffs = {}
        for slot, event_path in assignments.items():
            source_path = (
                resolve_browser_sound_source_path(sound_dir, event_path, generated_sources)
                if event_path
                else None
            )
            sounds[slot] = (
                f"/assets/sounds/{quote(source_path, safe='/')}"
                if source_path
                else ""
            )
            falloffs[slot] = dict(asset_falloffs.get(event_path, DEFAULT_SOUND_FALLOFF))
        return {"sounds": sounds, "falloffs": falloffs}

    @app.post("/api/tools/sounds/upload")
    async def upload_sound_asset(file: UploadFile = File(...)) -> dict[str, Any]:
        safe_name = sanitize_asset_filename(file.filename or "")
        extension = Path(safe_name).suffix.lower()
        if not safe_name or extension not in SOUND_ASSET_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Unsupported sound asset type.")

        data = await file.read(64 * 1024 * 1024 + 1)
        if not data:
            raise HTTPException(status_code=400, detail="Uploaded sound asset is empty.")
        if len(data) > 64 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Sound assets must be under 64 MB.")

        sound_dir = public_dir / "assets" / "sounds"
        sound_dir.mkdir(parents=True, exist_ok=True)
        sound_root = sound_dir.resolve()
        output_path = (sound_dir / safe_name).resolve()
        try:
            output_path.relative_to(sound_root)
        except ValueError as error:
            raise HTTPException(status_code=400, detail="Invalid sound asset path.") from error
        output_path.write_bytes(data)
        generated_sources = ensure_sound_event_wrappers(sound_dir)
        sound_event_path = next(
            (path for path, source in generated_sources.items() if source == safe_name),
            None,
        )
        return {
            "ok": True,
            "path": output_path.relative_to(sound_root).as_posix(),
            "assignable": extension in SOUND_EVENT_EXTENSIONS or sound_event_path is not None,
            "soundEventPath": sound_event_path,
        }

    @app.post("/api/tools/sounds/remove")
    def remove_sound_asset(payload: RemoveSoundAssetBody) -> dict[str, Any]:
        sound_dir = public_dir / "assets" / "sounds"
        sound_dir.mkdir(parents=True, exist_ok=True)
        relative_path = normalize_sound_asset_path(sound_dir, payload.assetPath.strip())
        generated_sources = ensure_sound_event_wrappers(sound_dir)
        deleted_paths = {relative_path}
        if relative_path in generated_sources:
            deleted_paths.add(generated_sources[relative_path])
        deleted_paths.update(
            wrapper_path
            for wrapper_path, source_path in generated_sources.items()
            if source_path.casefold() == relative_path.casefold()
        )

        config_path = public_dir / "data" / "sound-library.json"
        assignments = read_sound_library_assignments(config_path)
        falloffs = read_sound_library_falloffs(config_path)
        for deleted_path in deleted_paths:
            target = _safe_sound_file_path(sound_dir, deleted_path)
            if target is not None and target.is_file():
                target.unlink()

        deleted_lookup = {path.casefold() for path in deleted_paths}
        removed_slots = [
            slot
            for slot, event_path in assignments.items()
            if event_path.casefold() in deleted_lookup
        ]
        for slot in removed_slots:
            assignments[slot] = ""
        falloffs = {
            asset_path: settings
            for asset_path, settings in falloffs.items()
            if asset_path.casefold() not in deleted_lookup
        }
        write_sound_library_assignments(config_path, assignments, falloffs)
        return {
            "ok": True,
            "deletedPaths": sorted(deleted_paths),
            "removedSlots": removed_slots,
            "assignments": assignments,
            "falloffs": falloffs,
        }

    @app.post("/api/tools/sounds/save")
    def save_sound_assignments(payload: SaveSoundLibraryBody) -> dict[str, Any]:
        sound_dir = public_dir / "assets" / "sounds"
        assignments = normalize_sound_library_assignments(payload.assignments, sound_dir)
        config_path = public_dir / "data" / "sound-library.json"
        current_falloffs = (
            payload.falloffs
            if payload.falloffs is not None
            else read_sound_library_falloffs(config_path)
        )
        falloffs = normalize_sound_library_falloffs(current_falloffs, sound_dir)
        write_sound_library_assignments(
            config_path,
            assignments,
            falloffs,
        )
        return {"ok": True, "assignments": assignments, "falloffs": falloffs}

    @app.post("/api/tools/sounds/sync")
    def sync_sound_assets_to_sbox(
        payload: SyncSoundAssetsBody | None = None,
    ) -> dict[str, Any]:
        script_path = public_dir.parent / "scripts" / "sync_sbox_assets.py"
        if not script_path.is_file():
            raise HTTPException(status_code=500, detail="The s&box asset sync script is missing.")

        command = [sys.executable, str(script_path)]
        for remove_path in payload.removePaths if payload else []:
            command.extend(("--remove-sound-path", remove_path))
        try:
            result = subprocess.run(
                command,
                cwd=public_dir.parent,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise HTTPException(status_code=504, detail="s&box asset sync timed out.") from error
        except OSError as error:
            raise HTTPException(status_code=500, detail=f"Could not run s&box asset sync: {error}") from error

        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "s&box asset sync failed."
            raise HTTPException(status_code=500, detail=detail)
        return {"ok": True, "output": result.stdout.strip()}

    @app.post("/api/tools/atlases/upload")
    async def upload_regular_atlas(file: UploadFile = File(...)) -> dict[str, Any]:
        allowed_extensions = {".png", ".svg", ".jpg", ".jpeg", ".webp"}
        safe_name = sanitize_asset_filename(file.filename or "")
        if not safe_name:
            raise HTTPException(status_code=400, detail="Invalid upload filename")

        ext = Path(safe_name).suffix.lower()
        if ext not in allowed_extensions:
            raise HTTPException(status_code=400, detail="Unsupported atlas file type")

        atlas_dir = public_dir / "assets" / "atlases"
        atlas_dir.mkdir(parents=True, exist_ok=True)

        output_path = (atlas_dir / safe_name).resolve()
        if not str(output_path).startswith(str(atlas_dir.resolve())):
            raise HTTPException(status_code=400, detail="Invalid upload path")

        data = await file.read()
        if not data:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")

        if len(data) > 8 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large (max 8MB)")

        with output_path.open("wb") as handle:
            handle.write(data)

        suggested_atlas_id = normalize_atlas_id_value(Path(safe_name).stem)
        return {
            "ok": True,
            "src": f"/assets/atlases/{safe_name}",
            "filename": safe_name,
            "suggestedAtlasId": suggested_atlas_id,
        }

    @app.post("/api/tools/texture47/save")
    def save_texture47_config(payload: SaveTexture47ConfigBody) -> dict[str, Any]:
        atlas_id = normalize_name(payload.atlasId)
        if not re.fullmatch(r"[a-z0-9_-]+", atlas_id):
            raise HTTPException(status_code=400, detail="Invalid atlas id")

        sanitized_mask_order: list[int | None] = []
        for value in payload.maskOrder:
            try:
                mask = int(value)
            except Exception:
                sanitized_mask_order.append(None)
                continue

            if 0 <= mask <= 255:
                sanitized_mask_order.append(mask)
            else:
                sanitized_mask_order.append(None)

        sanitized_mask_variants: dict[str, list[int]] = {}
        if isinstance(payload.maskVariants, dict):
            for key, values in payload.maskVariants.items():
                try:
                    mask = int(key)
                except Exception:
                    continue

                if mask < 0 or mask > 255:
                    continue

                if not isinstance(values, list):
                    continue

                variants: list[int] = []
                for raw in values:
                    try:
                        tile_index = int(raw)
                    except Exception:
                        continue

                    if tile_index >= 0 and tile_index not in variants:
                        variants.append(tile_index)

                if variants:
                    sanitized_mask_variants[str(mask)] = variants

        output = {
            "columns": int(payload.columns),
            "rows": int(payload.rows),
            "maskOrder": sanitized_mask_order,
            "maskVariants": sanitized_mask_variants,
        }

        tint = normalize_tint_color(payload.tint)
        if tint:
            output["tint"] = tint

        if payload.tintAlpha is not None:
            try:
                tint_alpha = float(payload.tintAlpha)
            except Exception:
                tint_alpha = 0.0
            tint_alpha = max(0.0, min(1.0, tint_alpha))
            if tint_alpha > 0:
                output["tintAlpha"] = round(tint_alpha, 4)

        texture47_dir = public_dir / "assets" / "texture47" / "configs"
        texture47_dir.mkdir(parents=True, exist_ok=True)
        output_path = (texture47_dir / f"{atlas_id}.json").resolve()

        if not str(output_path).startswith(str(texture47_dir.resolve())):
            raise HTTPException(status_code=400, detail="Invalid atlas id")

        with output_path.open("w", encoding="utf-8") as handle:
            json.dump(output, handle, indent=2)
            handle.write("\n")

        return {
            "ok": True,
            "path": f"assets/texture47/configs/{atlas_id}.json",
            "saved": output,
        }

    @app.get("/api/tools/texture47/atlases")
    def list_texture47_atlases() -> dict[str, Any]:
        texture47_dir = public_dir / "assets" / "texture47"
        atlases: list[str] = []

        if texture47_dir.exists() and texture47_dir.is_dir():
            for file_path in sorted(texture47_dir.glob("*.png")):
                name = file_path.stem.strip().lower()
                if name and re.fullmatch(r"[a-z0-9_-]+", name):
                    atlases.append(name)

        return {
            "atlases": atlases,
        }

    @app.get("/api/tools/blocks/editor-data")
    def get_blocks_editor_data() -> dict[str, Any]:
        payload = load_blocks_payload()
        atlases = payload.get("atlases", [])
        blocks = payload.get("blocks", [])
        seeds_payload = load_seeds_payload()
        seeds = seeds_payload.get("seeds", []) if isinstance(seeds_payload, dict) else []

        return {
            "atlases": atlases if isinstance(atlases, list) else [],
            "blocks": blocks if isinstance(blocks, list) else [],
            "seeds": seeds if isinstance(seeds, list) else [],
        }

    @app.post("/api/tools/blocks/save-textures")
    def save_regular_atlas_textures(payload: SaveRegularAtlasTexturesBody) -> dict[str, Any]:
        try:
            with blocks_path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except Exception as error:
            raise HTTPException(status_code=500, detail=f"Failed to read blocks.json: {error}")

        if not isinstance(raw, dict):
            raise HTTPException(status_code=500, detail="Invalid blocks.json payload")

        atlases = raw.get("atlases", [])
        blocks = raw.get("blocks", [])
        if not isinstance(atlases, list) or not isinstance(blocks, list):
            raise HTTPException(status_code=500, detail="Invalid blocks.json structure")

        allowed_atlas_ids = {
            normalized
            for atlas in atlases
            for normalized in [normalize_atlas_id_value(atlas.get("ATLAS_ID") if isinstance(atlas, dict) else None)]
            if normalized is not None
        }

        block_index_by_id: dict[int, int] = {}
        for index, block in enumerate(blocks):
            if not isinstance(block, dict):
                continue
            block_id = resolve_item_id(block, "ITEM_ID", "ID", default=-1)
            if block_id < 0:
                continue
            block_index_by_id[block_id] = index

        updated_block_ids: list[int] = []
        for update in payload.updates:
            block_id = int(update.blockId)
            atlas_id = normalize_atlas_id_value(update.atlasId)
            texture_rect = normalize_atlas_texture_rect(update.texture)

            if block_id not in block_index_by_id:
                raise HTTPException(status_code=400, detail=f"Unknown block id: {block_id}")

            if atlas_id is None:
                raise HTTPException(status_code=400, detail=f"Invalid atlas id for block {block_id}")

            if allowed_atlas_ids and atlas_id not in allowed_atlas_ids:
                raise HTTPException(status_code=400, detail=f"Atlas id {atlas_id!r} is not defined in blocks.json atlases")

            if texture_rect is None:
                raise HTTPException(status_code=400, detail=f"Invalid texture rect for block {block_id}")

            block = blocks[block_index_by_id[block_id]]
            if not isinstance(block, dict):
                raise HTTPException(status_code=500, detail=f"Invalid block payload for id {block_id}")

            block["ATLAS_ID"] = atlas_id
            block["ATLAS_TEXTURE"] = texture_rect
            updated_block_ids.append(block_id)

        compact_blocks_payload_for_storage(raw)

        with blocks_path.open("w", encoding="utf-8") as handle:
            json.dump(raw, handle, indent=2)
            handle.write("\n")

        _trigger_refresh(refresh_block_definitions_if_changed)

        return {
            "ok": True,
            "path": "data/blocks.json",
            "updatedBlockIds": updated_block_ids,
            "updatedCount": len(updated_block_ids),
        }

    @app.post("/api/tools/blocks/save-data")
    def save_blocks_data(payload: SaveBlocksDataBody) -> dict[str, Any]:
        try:
            with blocks_path.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except Exception as error:
            raise HTTPException(status_code=500, detail=f"Failed to read blocks.json: {error}")

        if not isinstance(raw, dict):
            raise HTTPException(status_code=500, detail="Invalid blocks.json payload")

        blocks = raw.get("blocks", [])
        if not isinstance(blocks, list):
            raise HTTPException(status_code=500, detail="Invalid blocks.json structure")

        block_index_by_id: dict[int, int] = {}
        for index, block in enumerate(blocks):
            if not isinstance(block, dict):
                continue
            block_id = resolve_item_id(block, "ITEM_ID", "ID", default=-1)
            if block_id < 0:
                continue
            block_index_by_id[block_id] = index

        updated_block_ids: list[int] = []
        for edited_block in payload.blocks:
            if not isinstance(edited_block, dict):
                raise HTTPException(status_code=400, detail="Each block must be an object")

            try:
                block_id = int(edited_block.get("ITEM_ID", edited_block.get("ID")))
            except Exception:
                raise HTTPException(status_code=400, detail="Edited block is missing a valid ID")

            edited_block["ITEM_ID"] = block_id
            edited_block["ID"] = block_id

            compacted = compact_block_for_storage(edited_block)
            if block_id not in block_index_by_id:
                block_index_by_id[block_id] = len(blocks)
                blocks.append(compacted)
            else:
                blocks[block_index_by_id[block_id]] = compacted

            updated_block_ids.append(block_id)

        compact_blocks_payload_for_storage(raw)

        with blocks_path.open("w", encoding="utf-8") as handle:
            json.dump(raw, handle, indent=2)
            handle.write("\n")

        _trigger_refresh(refresh_block_definitions_if_changed)

        return {
            "ok": True,
            "path": "data/blocks.json",
            "updatedBlockIds": updated_block_ids,
            "updatedCount": len(updated_block_ids),
        }

    @app.post("/api/tools/blocks/save-document")
    def save_blocks_document(payload: SaveBlocksDocumentBody) -> dict[str, Any]:
        atlases: list[dict[str, Any]] = []
        seen_atlas_keys: set[str] = set()
        for atlas in payload.atlases:
            if not isinstance(atlas, dict):
                raise HTTPException(status_code=400, detail="Each atlas must be an object")

            normalized_id = normalize_atlas_id_value(atlas.get("ATLAS_ID"))
            if normalized_id is None:
                raise HTTPException(status_code=400, detail="Atlas is missing a valid ATLAS_ID")

            key = f"n:{normalized_id}" if isinstance(normalized_id, int) else f"s:{normalized_id}"
            if key in seen_atlas_keys:
                raise HTTPException(status_code=400, detail=f"Duplicate atlas id: {normalized_id!r}")
            seen_atlas_keys.add(key)

            next_atlas = dict(atlas)
            next_atlas["ATLAS_ID"] = normalized_id
            atlases.append(next_atlas)

        blocks: list[dict[str, Any]] = []
        seen_block_ids: set[int] = set()
        for block in payload.blocks:
            if not isinstance(block, dict):
                raise HTTPException(status_code=400, detail="Each block must be an object")

            try:
                block_id = int(block.get("ITEM_ID", block.get("ID")))
            except Exception:
                raise HTTPException(status_code=400, detail="Each block must contain a valid integer ID")

            if block_id < 0:
                raise HTTPException(status_code=400, detail=f"Invalid block id: {block_id}")

            if block_id in seen_block_ids:
                raise HTTPException(status_code=400, detail=f"Duplicate block id: {block_id}")
            seen_block_ids.add(block_id)

            next_block = dict(block)
            next_block["ITEM_ID"] = block_id
            next_block["ID"] = block_id
            blocks.append(compact_block_for_storage(next_block))

        output = {
            "VERSION": int(payload.VERSION),
            "atlases": atlases,
            "blocks": blocks,
        }
        compact_blocks_payload_for_storage(output)

        with blocks_path.open("w", encoding="utf-8") as handle:
            json.dump(output, handle, indent=2)
            handle.write("\n")

        _trigger_refresh(refresh_block_definitions_if_changed)

        return {
            "ok": True,
            "path": "data/blocks.json",
            "atlasCount": len(atlases),
            "blockCount": len(blocks),
        }

    @app.get("/api/tools/seeds/editor-data")
    def get_seeds_editor_data() -> dict[str, Any]:
        blocks_payload = load_blocks_payload()
        seeds_payload = load_seeds_payload()

        block_atlases = blocks_payload.get("atlases", []) if isinstance(blocks_payload, dict) else []
        seed_atlases = seeds_payload.get("atlases", []) if isinstance(seeds_payload, dict) else []
        blocks = blocks_payload.get("blocks", []) if isinstance(blocks_payload, dict) else []
        seeds = seeds_payload.get("seeds", []) if isinstance(seeds_payload, dict) else []

        merged_atlases: list[dict[str, Any]] = []
        seen_atlas_ids: set[str] = set()
        for source in (block_atlases, seed_atlases):
            if not isinstance(source, list):
                continue
            for atlas in source:
                if not isinstance(atlas, dict):
                    continue
                atlas_id = normalize_atlas_id_value(atlas.get("ATLAS_ID"))
                if atlas_id is None:
                    continue
                key = f"{type(atlas_id).__name__}:{atlas_id}"
                if key in seen_atlas_ids:
                    continue
                seen_atlas_ids.add(key)
                merged_atlases.append(dict(atlas))

        return {
            "atlases": merged_atlases,
            "seedAtlases": seed_atlases if isinstance(seed_atlases, list) else [],
            "blocks": blocks if isinstance(blocks, list) else [],
            "seeds": seeds if isinstance(seeds, list) else [],
        }

    @app.post("/api/tools/seeds/save-data")
    def save_seeds_data(payload: SaveSeedsDataBody) -> dict[str, Any]:
        existing = load_seeds_payload()
        output: dict[str, Any] = {}

        # ITEM_ID is a single shared namespace across all item types, so a
        # seed must not reuse an ID already claimed by a block.
        blocks_payload = load_blocks_payload()
        blocks = blocks_payload.get("blocks", []) if isinstance(blocks_payload, dict) else []
        used_block_ids: set[int] = set()
        for block in blocks if isinstance(blocks, list) else []:
            if not isinstance(block, dict):
                continue
            try:
                used_block_ids.add(int(block.get("ITEM_ID", block.get("ID", -1))))
            except Exception:
                continue

        sanitized_seeds: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        for raw_seed in payload.seeds:
            seed = sanitize_seed_entry(raw_seed)
            if seed is None:
                raise HTTPException(
                    status_code=400,
                    detail="Each seed must include a valid non-negative ITEM_ID (legacy SEED_ID also accepted)",
                )

            seed_id = int(seed.get("ITEM_ID", seed.get("SEED_ID", -1)))
            if seed_id in seen_ids:
                raise HTTPException(status_code=400, detail=f"Duplicate seed id: {seed_id}")
            if seed_id in used_block_ids:
                raise HTTPException(status_code=400, detail=f"ITEM_ID {seed_id} is already used by a block")
            seen_ids.add(seed_id)
            sanitized_seeds.append(seed)

        sanitized_seeds.sort(key=lambda entry: int(entry.get("ITEM_ID", entry.get("SEED_ID", 0))))
        output["seeds"] = sanitized_seeds

        if isinstance(payload.atlases, list):
            output["atlases"] = [dict(entry) for entry in payload.atlases if isinstance(entry, dict)]

        # Preserve any future top-level metadata except legacy VERSION key.
        if isinstance(existing, dict):
            for key, value in existing.items():
                if key in {"seeds", "atlases", "VERSION"}:
                    continue
                output[key] = value

            if "atlases" not in output and isinstance(existing.get("atlases"), list):
                output["atlases"] = [dict(entry) for entry in existing.get("atlases", []) if isinstance(entry, dict)]

        with seeds_path.open("w", encoding="utf-8") as handle:
            json.dump(output, handle, indent=2)
            handle.write("\n")

        result = {
            "ok": True,
            "path": "data/seeds.json",
            "atlasCount": len(output.get("atlases", [])) if isinstance(output.get("atlases", []), list) else 0,
            "seedCount": len(sanitized_seeds),
        }
        return result

    @app.get("/api/tools/weather/editor-data")
    def get_weather_editor_data() -> dict[str, Any]:
        # make atlas list available for texture pickers
        blocks_payload = load_blocks_payload()
        backgrounds_payload = load_weather_payload()

        atlases = blocks_payload.get("atlases", []) if isinstance(blocks_payload, dict) else []
        backgrounds = backgrounds_payload.get("weather", []) if isinstance(backgrounds_payload, dict) else []

        return {
            "atlases": atlases,
            "weather": backgrounds,
        }

    @app.post("/api/tools/weather/save-data")
    def save_weather_data(payload: SaveWeatherDataBody) -> dict[str, Any]:
        # compute incoming counts (no debug logging)
        try:
            incoming_weather_count = len(payload.weather) if isinstance(payload.weather, list) else 0
        except Exception:
            incoming_weather_count = 0

        existing = load_weather_payload()
        output: dict[str, Any] = {}

        sanitized_list: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        for raw_entry in payload.weather:
            entry = sanitize_weather_entry(raw_entry)
            if entry is None:
                raise HTTPException(status_code=400, detail="Each weather entry must include a valid non-negative WEATHER_ID")

            weather_id = int(entry.get("ITEM_ID", entry.get("WEATHER_ID", -1)))
            if weather_id in seen_ids:
                raise HTTPException(status_code=400, detail=f"Duplicate weather id: {weather_id}")
            seen_ids.add(weather_id)
            sanitized_list.append(entry)

        sanitized_list.sort(key=lambda entry: int(entry.get("ITEM_ID", entry.get("WEATHER_ID", 0))))
        output["weather"] = sanitized_list

        if isinstance(payload.atlases, list):
            output["atlases"] = [dict(entry) for entry in payload.atlases if isinstance(entry, dict)]

        # preserve any future metadata except VERSION
        if isinstance(existing, dict):
            for key, value in existing.items():
                if key in {"weather", "atlases", "VERSION"}:
                    continue
                output[key] = value

            if "atlases" not in output and isinstance(existing.get("atlases"), list):
                output["atlases"] = [dict(entry) for entry in existing.get("atlases", []) if isinstance(entry, dict)]

        # finished sanitizing output

        with weather_path.open("w", encoding="utf-8") as handle:
            json.dump(output, handle, indent=2)
            handle.write("\n")

        result = {
            "ok": True,
            "path": "data/weather.json",
            "atlasCount": len(output.get("atlases", [])) if isinstance(output.get("atlases", []), list) else 0,
            "weatherCount": len(sanitized_list),
        }
        return result

    @app.get("/api/tools/events/editor-data")
    def get_events_editor_data() -> dict[str, Any]:
        blocks_payload = load_blocks_payload()
        seeds_payload = load_seeds_payload()
        events_payload = load_events_payload()

        atlases = blocks_payload.get("atlases", []) if isinstance(blocks_payload, dict) else []
        events = events_payload.get("events", []) if isinstance(events_payload, dict) else []

        return {"atlases": atlases, "events": events}

    @app.post("/api/tools/events/save-data")
    def save_events_data(payload: SaveEventsDataBody) -> dict[str, Any]:
        try:
            incoming_count = len(payload.events) if isinstance(payload.events, list) else 0
        except Exception:
            incoming_count = 0

        existing = load_events_payload()
        output: dict[str, Any] = {}

        sanitized_list: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        for raw_entry in payload.events:
            entry = sanitize_event_entry(raw_entry)
            if entry is None:
                raise HTTPException(status_code=400, detail="Each event must include a valid non-negative EVENT_ID")
            eid = int(entry.get("EVENT_ID", entry.get("ID", -1)))
            if eid in seen_ids:
                raise HTTPException(status_code=400, detail=f"Duplicate event id: {eid}")
            seen_ids.add(eid)
            sanitized_list.append(entry)

        sanitized_list.sort(key=lambda e: int(e.get("EVENT_ID", 0)))
        output["events"] = sanitized_list

        # preserve metadata
        if isinstance(existing, dict):
            for key, value in existing.items():
                if key in {"events", "VERSION"}:
                    continue
                output[key] = value

        with events_path.open("w", encoding="utf-8") as handle:
            json.dump(output, handle, indent=2)
            handle.write("\n")

        return {"ok": True, "path": "data/events.json", "eventCount": len(sanitized_list)}
