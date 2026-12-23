from __future__ import annotations

import asyncio
import copy
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from modules.block_registry import (
    BlockCatalog,
    DEFAULT_RUNTIME_BLOCK_ROLES,
)
from modules.chat_commands import process_chat_command
from modules.command_runtime import apply_command_result, _choose_event_location
from modules.editor_tools import load_texture47_configs, register_editor_routes, resolve_item_id as _resolve_item_id
from modules.player_data import (
    DEFAULT_SKIN_COLOR,
    backup_database,
    create_token,
    get_db,
    get_guest_profile_gems,
    get_guest_profile_inventory,
    get_sbox_profile_gems,
    get_sbox_profile_inventory,
    get_sbox_profile_inventory_slots,
    get_profile_access,
    set_sbox_profile_inventory_slots,
    set_sbox_profile_gems,
    set_sbox_profile_inventory,
    set_guest_profile_inventory_slots,
    get_guest_profile_inventory_slots,
    get_or_create_guest_profile,
    get_user_gems,
    get_user_inventory,
    get_user_inventory_slots,
    purchase_profile_store_items,
    get_news_seen_revision,
    get_or_create_sbox_profile,
    record_guest_login,
    record_sbox_login,
    record_user_login,
    set_user_inventory_slots,
    hash_password,
    initialize_db,
    inventory_to_client_payload,
    make_inventory_key,
    normalize_inventory,
    normalize_item_type,
    normalize_name,
    parse_inventory_key,
    parse_inventory_json,
    PERMISSION_LEVELS,
    parse_token,
    serialize_inventory_json,
    set_guest_profile_gems,
    set_guest_profile_inventory,
    set_user_gems,
    set_user_inventory,
    set_news_seen_revision,
    set_profile_skin_color,
    verify_password,
)
from modules.ws_runtime import broadcast_to_world, leave_world, ws_send
from modules.ws_player_actions import respawn_player_to_door
from modules.player_hazards import (
    PLAYER_MAX_HEALTH,
    apply_player_hazard_damage,
    find_player_hazard_contact,
    initialize_player_health,
    regenerate_player_health,
    should_trigger_player_bounce,
)
from modules.worldgen import generate_world_layers
from modules import world_utils
from modules import events
from modules.world_utils import (
    world_cache,
    save_tasks,
    schedule_world_save,
    get_world,
    get_item_definition,
    is_breakable,
    get_block_toughness,
    get_block_gem_drop_total,
    get_tree_gem_drop_total,
    get_block_seed_drop_ids,
    get_block_self_drop_seed_ids,
    get_tree_item_drops,
    is_tree_fully_grown,
    spawn_gem_drops,
    spawn_item_drop,
    spawn_item_drop_center,
    collect_gems_for_player,
    collect_item_drops_for_player,
    serialize_gem_drops,
    serialize_seed_drops,
    serialize_planted_trees,
    serialize_pinatas,
    sanitize_door,
    get_spawn_from_door,
    enforce_bedrock_under_door,
    default_door,
    parse_world_gem_drops,
    parse_world_seed_drops,
    parse_world_planted_trees,
    place_planted_tree,
    remove_planted_tree_at,
    get_tile_damage_key,
    serialize_tile_damage,
    clear_tile_damage,
    apply_tile_hit,
    collect_expired_tile_damage,
)
from pydantic import BaseModel, Field, StrictBool, StrictInt

WORLD_WIDTH = 120
WORLD_HEIGHT = 70
DAMAGE_REGEN_MIN_SECONDS = 5.0
DAMAGE_REGEN_MAX_SECONDS = 7.0
PLAYER_PICKUP_RADIUS = 0.72
PLAYER_COLLIDER_WIDTH = 0.72
PLAYER_COLLIDER_HEIGHT = 0.92
DOOR_INTERACTION_COOLDOWN_SECONDS = 0.35
GEM_DENOMINATIONS = (100, 50, 10, 5, 1)
GEM_DROP_SPAWN_RADIUS = 0.23
GEM_DROP_MIN_IN_TILE = 0.08
GEM_DROP_MAX_IN_TILE = 0.92

BASE_DIR = Path(__file__).resolve().parent


def load_local_env() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.is_file():
        return

    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return

    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#") or "=" not in entry:
            continue
        key, value = entry.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


load_local_env()
PORT = int(os.getenv("PORT", "8080"))
PUBLIC_DIR = BASE_DIR / "public"
BLOCKS_PATH = PUBLIC_DIR / "data" / "blocks.json"
SEEDS_PATH = PUBLIC_DIR / "data" / "seeds.json"
STORE_PATH = PUBLIC_DIR / "data" / "store.json"
WEATHER_PATH = PUBLIC_DIR / "data" / "weather.json"
EVENTS_PATH = PUBLIC_DIR / "data" / "events.json"
NEWS_PATH = PUBLIC_DIR / "data" / "news.json"
SPLICES_PATH = PUBLIC_DIR / "data" / "splices.json"
DEV_TOOLS_PIN = os.getenv("PIXELVERSE_DEV_PIN", "2468").strip()
USER_DELETE_PIN = os.getenv("PIXELVERSE_USER_DELETE_PIN", "").strip()
DEV_TOOLS_SESSION_SECRET = os.getenv("PIXELVERSE_DEV_SESSION_SECRET", secrets.token_hex(32)).encode("utf-8")
DEV_TOOLS_SESSION_COOKIE = "pixelverse_dev_tools"
DEV_TOOLS_SESSION_SECONDS = 60 * 60
AUTH_SESSION_COOKIE = "pixelverse_auth"
EDITOR_PAGE_NAMES = {
    "atlas-editor.html",
    "event-editor.html",
    "item-manager.html",
    "news-editor.html",
    "seed-editor.html",
    "sound-editor.html",
    "splice-editor.html",
    "store-editor.html",
    "texture47-editor.html",
    "weather-editor.html",
    "user-editor.html",
    "world-editor.html",
}

# configure world_utils shared constants and paths
world_utils.PUBLIC_DIR = PUBLIC_DIR
world_utils.BLOCKS_PATH = BLOCKS_PATH
world_utils.SEEDS_PATH = SEEDS_PATH
world_utils.WEATHER_PATH = WEATHER_PATH
events.EVENTS_PATH = EVENTS_PATH

world_utils.WORLD_WIDTH = WORLD_WIDTH
world_utils.WORLD_HEIGHT = WORLD_HEIGHT
world_utils.DAMAGE_REGEN_MIN_SECONDS = DAMAGE_REGEN_MIN_SECONDS
world_utils.DAMAGE_REGEN_MAX_SECONDS = DAMAGE_REGEN_MAX_SECONDS
world_utils.PLAYER_PICKUP_RADIUS = PLAYER_PICKUP_RADIUS
world_utils.GEM_DENOMINATIONS = GEM_DENOMINATIONS
world_utils.GEM_DROP_SPAWN_RADIUS = GEM_DROP_SPAWN_RADIUS
world_utils.GEM_DROP_MIN_IN_TILE = GEM_DROP_MIN_IN_TILE
world_utils.GEM_DROP_MAX_IN_TILE = GEM_DROP_MAX_IN_TILE

BLOCK_CATALOG = BlockCatalog(BLOCKS_PATH, required_roles=DEFAULT_RUNTIME_BLOCK_ROLES)
BACKGROUND_BLOCK_IDS: set[int] = set()
BLOCKS_BY_ID: dict[int, dict[str, Any]] = {}
RUNTIME_BLOCK_IDS: dict[str, int] = {}


def _sync_block_catalog_cache() -> None:
    global BACKGROUND_BLOCK_IDS, BLOCKS_BY_ID, RUNTIME_BLOCK_IDS
    BACKGROUND_BLOCK_IDS = set(BLOCK_CATALOG.background_ids)
    BLOCKS_BY_ID = dict(BLOCK_CATALOG.blocks_by_id)
    RUNTIME_BLOCK_IDS = dict(BLOCK_CATALOG.runtime_ids)
    # mirror changes into world_utils so helpers there stay up to date
    world_utils.BACKGROUND_BLOCK_IDS = BACKGROUND_BLOCK_IDS
    world_utils.BLOCKS_BY_ID = BLOCKS_BY_ID
    world_utils.RUNTIME_BLOCK_IDS = RUNTIME_BLOCK_IDS


def refresh_block_definitions_if_changed(force: bool = False) -> None:
    if BLOCK_CATALOG.refresh_if_changed(force=force):
        _sync_block_catalog_cache()


def load_blocks_payload() -> dict[str, Any]:
    return BLOCK_CATALOG.load_payload()


def load_seeds_payload() -> dict[str, Any]:
    return world_utils.load_seeds_payload()


def load_store_catalog() -> list[dict[str, Any]]:
    if not STORE_PATH.exists():
        return []
    try:
        payload = json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=500, detail=f"Could not load the store catalog: {error}") from error

    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise HTTPException(status_code=500, detail="The store catalog has an invalid format.")
    return items


def load_splices_payload() -> dict[str, Any]:
    try:
        with SPLICES_PATH.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"version": 1, "nodes": [], "edges": []}
    return payload if isinstance(payload, dict) else {"version": 1, "nodes": [], "edges": []}


def find_splice_result_seed_id(first_seed_id: int, second_seed_id: int) -> int | None:
    payload = load_splices_payload()
    nodes = {
        str(node.get("id")): node
        for node in payload.get("nodes", [])
        if isinstance(node, dict) and str(node.get("id", "")).strip()
    }
    incoming: dict[str, dict[int, str]] = {}
    for edge in payload.get("edges", []):
        if not isinstance(edge, dict):
            continue
        source = str(edge.get("source", "")).strip()
        target = str(edge.get("target", "")).strip()
        try:
            target_port = int(edge.get("targetPort", edge.get("target_port", 0)))
        except (TypeError, ValueError):
            continue
        if source in nodes and target in nodes and target_port in {0, 1}:
            incoming.setdefault(target, {})[target_port] = source

    for target_id, ports in incoming.items():
        if set(ports) != {0, 1}:
            continue
        source_ids = [ports[0], ports[1]]
        source_seed_ids: list[int] = []
        valid = True
        for source_id in source_ids:
            data = nodes[source_id].get("data", {})
            try:
                source_seed_ids.append(int(data.get("seedId")))
            except (TypeError, ValueError):
                valid = False
                break
        if valid and sorted(source_seed_ids) == sorted([int(first_seed_id), int(second_seed_id)]):
            try:
                result_id = int(nodes[target_id].get("data", {}).get("seedId"))
            except (TypeError, ValueError):
                return None
            return result_id if result_id >= 0 else None
    return None


def load_weather_payload() -> dict[str, Any]:
    return world_utils.load_weather_payload()


def get_item_definition(item_id: int, item_type: str = "seed") -> dict[str, Any] | None:
    return world_utils.get_item_definition(item_id, item_type)


def is_breakable(tile_id: int) -> bool:
    return world_utils.is_breakable(tile_id)


def get_block_toughness(tile_id: int) -> int:
    return world_utils.get_block_toughness(tile_id)


def get_block_gem_drop_total(tile_id: int) -> int:
    return world_utils.get_block_gem_drop_total(tile_id)


def get_tree_gem_drop_total(tree: dict[str, Any]) -> int:
    return world_utils.get_tree_gem_drop_total(tree)


def get_tree_toughness(seed: dict[str, Any] | None) -> int:
    return world_utils.get_tree_toughness(seed)


def get_tree_seed_drop_chance(seed: dict[str, Any] | None) -> float:
    return world_utils.get_tree_seed_drop_chance(seed)


def get_block_seed_drop_ids(tile_id: int) -> list[int]:
    return world_utils.get_block_seed_drop_ids(tile_id)


def _clamp_chance(raw_value: Any, default: float = 0.0) -> float:
    return world_utils._clamp_chance(raw_value, default)


def _resolve_drop_entry_seed_id(raw_entry: Any) -> int:
    return world_utils._resolve_drop_entry_seed_id(raw_entry)


def _resolve_drop_entry_item_type(raw_entry: Any, default: str = "seed") -> str:
    return world_utils._resolve_drop_entry_item_type(raw_entry, default)


def _resolve_drop_entry_item_id(raw_entry: Any, default_item_id: int = -1) -> int:
    return world_utils._resolve_drop_entry_item_id(raw_entry, default_item_id)


def _resolve_drop_entry_count(raw_entry: Any, *, default_count: int = 1) -> int:
    return world_utils._resolve_drop_entry_count(raw_entry, default_count=default_count)


def get_block_self_drop_seed_ids(tile_id: int) -> list[int]:
    return world_utils.get_block_self_drop_seed_ids(tile_id)


def get_tree_item_drops(tree: dict[str, Any], now_ms: int) -> list[dict[str, Any]]:
    return world_utils.get_tree_item_drops(tree, now_ms)


def get_or_roll_tree_harvest_drops(tree: dict[str, Any], seed: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return world_utils.get_or_roll_tree_harvest_drops(tree, seed)


def split_gem_amount(total: int) -> list[int]:
    return world_utils.split_gem_amount(total)


def ensure_world_gem_state(world: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return world_utils.ensure_world_gem_state(world)


def ensure_world_seed_state(world: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return world_utils.ensure_world_seed_state(world)


def ensure_world_tree_state(world: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return world_utils.ensure_world_tree_state(world)


def get_tree_key(x: int, y: int) -> str:
    return world_utils.get_tree_key(x, y)


def get_planted_tree_at(world: dict[str, Any], x: int, y: int) -> dict[str, Any] | None:
    return world_utils.get_planted_tree_at(world, x, y)


def place_planted_tree(world: dict[str, Any], x: int, y: int, seed_id: int, planted_at_ms: int) -> dict[str, Any] | None:
    return world_utils.place_planted_tree(world, x, y, seed_id, planted_at_ms)


def remove_planted_tree_at(world: dict[str, Any], x: int, y: int) -> dict[str, Any] | None:
    return world_utils.remove_planted_tree_at(world, x, y)


def serialize_gem_drops(world: dict[str, Any]) -> list[dict[str, Any]]:
    return world_utils.serialize_gem_drops(world)


def serialize_seed_drops(world: dict[str, Any]) -> list[dict[str, Any]]:
    return world_utils.serialize_seed_drops(world)


def serialize_planted_trees(world: dict[str, Any]) -> list[dict[str, Any]]:
    return world_utils.serialize_planted_trees(world)


def parse_world_gem_drops(raw: Any, width: int, height: int) -> dict[str, dict[str, Any]]:
    return world_utils.parse_world_gem_drops(raw, width, height)


def parse_world_seed_drops(raw: Any, width: int, height: int) -> dict[str, dict[str, Any]]:
    return world_utils.parse_world_seed_drops(raw, width, height)


def parse_world_planted_trees(raw: Any, width: int, height: int) -> dict[str, dict[str, Any]]:
    return world_utils.parse_world_planted_trees(raw, width, height)


def spawn_gem_drops(world: dict[str, Any], tile_x: int, tile_y: int, total_amount: int) -> list[dict[str, Any]]:
    return world_utils.spawn_gem_drops(world, tile_x, tile_y, total_amount)


def spawn_item_drop(
    world: dict[str, Any],
    tile_x: int,
    tile_y: int,
    item_id: int,
    *,
    item_type: str = "seed",
    allow_tile_stack: bool = False,
) -> dict[str, Any] | None:
    return world_utils.spawn_item_drop(
        world,
        tile_x,
        tile_y,
        item_id,
        item_type=item_type,
        allow_tile_stack=allow_tile_stack,
    )


def spawn_item_drop_center(
    world: dict[str, Any],
    tile_x: int,
    tile_y: int,
    item_id: int,
    *,
    item_type: str = "seed",
    allow_tile_stack: bool = False,
) -> dict[str, Any] | None:
    return world_utils.spawn_item_drop_center(
        world,
        tile_x,
        tile_y,
        item_id,
        item_type=item_type,
        allow_tile_stack=allow_tile_stack,
    )


def collect_gems_for_player(world: dict[str, Any], player: dict[str, Any]) -> tuple[list[str], int]:
    return world_utils.collect_gems_for_player(world, player)


def collect_item_drops_for_player(
    world: dict[str, Any],
    player: dict[str, Any],
    inventory_slots: int | None = None,
    inventory: dict[str, int] | None = None,
) -> tuple[list[str], list[dict[str, Any]], bool]:
    return world_utils.collect_item_drops_for_player(world, player, inventory_slots, inventory)


def get_tile_damage_key(x: int, y: int, layer: str) -> str:
    return world_utils.get_tile_damage_key(x, y, layer)


def serialize_tile_damage(world: dict[str, Any]) -> list[dict[str, Any]]:
    return world_utils.serialize_tile_damage(world)


def clear_tile_damage(world: dict[str, Any], x: int, y: int, layer: str | None = None) -> list[dict[str, Any]]:
    return world_utils.clear_tile_damage(world, x, y, layer)


def apply_tile_hit(world: dict[str, Any], x: int, y: int, layer: str, tile_id: int) -> dict[str, Any]:
    return world_utils.apply_tile_hit(world, x, y, layer, tile_id)


def collect_expired_tile_damage(world: dict[str, Any], now_monotonic: float) -> list[dict[str, Any]]:
    return world_utils.collect_expired_tile_damage(world, now_monotonic)


def default_door(width: int, height: int) -> dict[str, int]:
    return world_utils.default_door(width, height)


def sanitize_door(door: Any, width: int, height: int) -> dict[str, int]:
    return world_utils.sanitize_door(door, width, height)


def get_spawn_from_door(world: dict[str, Any]) -> tuple[float, float]:
    return world_utils.get_spawn_from_door(world)


def enforce_bedrock_under_door(world: dict[str, Any], previous_door: dict[str, int] | None = None) -> bool:
    return world_utils.enforce_bedrock_under_door(world, previous_door)


def create_world(name: str) -> dict[str, Any]:
    return world_utils.create_world(name)


def save_world(world: dict[str, Any]) -> None:
    return world_utils.save_world(world)


def load_world(name: str) -> dict[str, Any]:
    return world_utils.load_world(name)


class RegisterBody(BaseModel):
    username: str = Field(min_length=3, max_length=16)
    password: str = Field(min_length=6, max_length=72)


class LoginBody(BaseModel):
    username: str
    password: str


class GuestLoginBody(BaseModel):
    deviceId: str = Field(min_length=12, max_length=128)


class SboxLoginBody(BaseModel):
    steamId: str = Field(min_length=1, max_length=20)
    token: str = Field(min_length=1, max_length=4096)
    displayName: str = Field(default="", max_length=64)


class DevToolsPinBody(BaseModel):
    pin: str = Field(min_length=1, max_length=32)


class WorldEditorEntityChangeBody(BaseModel):
    action: str
    entityType: str
    id: str | None = None
    x: float | None = None
    y: float | None = None
    itemId: int | None = Field(default=None, ge=0, le=1_000_000)
    itemType: str = Field(default="seed", max_length=16)
    value: int | None = Field(default=None, ge=1, le=10_000)


class WorldEditorDoorBody(BaseModel):
    x: int = Field(ge=0, le=511)
    y: int = Field(ge=0, le=511)


class SaveWorldEditorBody(BaseModel):
    name: str = Field(min_length=1, max_length=24)
    width: int = Field(ge=1, le=512)
    height: int = Field(ge=1, le=512)
    foreground: list[int]
    background: list[int]
    door: WorldEditorDoorBody | None = None
    entityChanges: list[WorldEditorEntityChangeBody] = Field(default_factory=list, max_length=10_000)


class UserEditorSaveBody(BaseModel):
    permissionLevel: str | None = None
    nameColor: str | None = None
    gems: StrictInt | None = Field(default=None, ge=0, le=999_999_999)
    inventorySlots: StrictInt | None = Field(default=None, ge=1, le=1000)
    inventory: dict[str, StrictInt] | None = None
    isBanned: StrictBool | None = None


class StoreItemBody(BaseModel):
    kind: Literal["item"] = "item"
    itemType: str = Field(min_length=1, max_length=16)
    itemId: StrictInt = Field(ge=0, le=1_000_000)
    name: str = Field(default="", max_length=64)
    description: str = Field(default="", max_length=500)
    price: StrictInt = Field(ge=0, le=999_999_999)
    thumbnailUrl: str | None = Field(default=None, max_length=128)


class StoreBundleContentBody(BaseModel):
    itemType: str = Field(min_length=1, max_length=16)
    itemId: StrictInt = Field(ge=0, le=1_000_000)
    count: StrictInt = Field(ge=1, le=999)
    chanceWeight: StrictInt = Field(default=1, ge=0, le=1_000_000)


class StoreBundleBody(BaseModel):
    kind: Literal["bundle"]
    bundleId: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)
    price: StrictInt = Field(ge=0, le=999_999_999)
    items: list[StoreBundleContentBody] = Field(min_length=1, max_length=100)
    selectionCount: StrictInt | None = Field(default=None, ge=1, le=100)
    thumbnailUrl: str | None = Field(default=None, max_length=128)


class SaveStoreBody(BaseModel):
    items: list[StoreItemBody | StoreBundleBody] = Field(max_length=500)


def store_entry_id(entry: dict[str, Any]) -> str | None:
    if entry.get("kind") == "bundle":
        bundle_id = entry.get("bundleId")
        if isinstance(bundle_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", bundle_id):
            return f"bundle:{bundle_id}"
        return None

    item_type = str(entry.get("itemType") or "").strip().lower()
    item_id = entry.get("itemId")
    if item_type in {"block", "seed"} and isinstance(item_id, int) and not isinstance(item_id, bool) and item_id >= 0:
        return f"{item_type}:{item_id}"
    return None


def select_store_bundle_contents(entry: dict[str, Any]) -> list[dict[str, Any]]:
    contents = entry.get("items")
    if not isinstance(contents, list) or not contents:
        raise ValueError("This bundle has no valid contents.")
    if "selectionCount" not in entry:
        if any(not isinstance(content, dict) for content in contents):
            raise ValueError("This bundle has invalid contents.")
        return contents

    selection_count = entry.get("selectionCount")
    if (
        isinstance(selection_count, bool)
        or not isinstance(selection_count, int)
        or selection_count < 1
        or selection_count > len(contents)
    ):
        raise ValueError("This bundle has an invalid number of item types to select.")

    candidates: list[tuple[dict[str, Any], int]] = []
    for content in contents:
        if not isinstance(content, dict):
            raise ValueError("This bundle has invalid contents.")
        weight = content.get("chanceWeight", 1)
        if isinstance(weight, bool) or not isinstance(weight, int) or not 0 <= weight <= 1_000_000:
            raise ValueError("This bundle has an invalid item chance weight.")
        if weight > 0:
            candidates.append((content, weight))

    if selection_count > len(candidates):
        raise ValueError("This bundle does not have enough selectable item types.")

    selected: list[dict[str, Any]] = []
    for _ in range(selection_count):
        total_weight = sum(weight for _, weight in candidates)
        roll = secrets.randbelow(total_weight)
        for index, (content, weight) in enumerate(candidates):
            if roll < weight:
                selected.append(content)
                candidates.pop(index)
                break
            roll -= weight
    return selected


def validate_store_thumbnail_url(thumbnail_url: str | None) -> str | None:
    if thumbnail_url is None or not thumbnail_url.strip():
        return None
    if not re.fullmatch(r"/assets/store-thumbnails/[a-f0-9]{32}\.(?:png|jpg|webp)", thumbnail_url):
        raise HTTPException(status_code=400, detail="Invalid store thumbnail URL.")
    return thumbnail_url


class PurgeGuestProfilesBody(BaseModel):
    inactiveDays: StrictInt = Field(ge=1, le=36500)
    expectedCount: StrictInt = Field(ge=0, le=10_000_000)


def make_dev_tools_session(expires_at: int) -> str:
    payload = str(expires_at)
    signature = hmac.new(DEV_TOOLS_SESSION_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def has_dev_tools_access(request: Request) -> bool:
    raw_session = request.cookies.get(DEV_TOOLS_SESSION_COOKIE, "")
    expires_raw, separator, signature = raw_session.partition(".")
    if not separator or not expires_raw.isdigit() or not signature:
        return False

    expires_at = int(expires_raw)
    if expires_at <= int(time.time()):
        return False

    expected = make_dev_tools_session(expires_at)
    return hmac.compare_digest(raw_session, expected)


def get_token_profile(auth_user: dict[str, Any]) -> tuple[str, int] | None:
    try:
        user_id = int(auth_user.get("sub", 0))
    except (TypeError, ValueError):
        return None
    if user_id > 0:
        return "user", user_id
    if auth_user.get("sboxSteamId"):
        try:
            sbox_profile_id = int(auth_user.get("sboxProfileId") or auth_user.get("guestProfileId", 0))
        except (TypeError, ValueError):
            return None
        return ("sbox", sbox_profile_id) if sbox_profile_id > 0 else None
    try:
        guest_profile_id = int(auth_user.get("guestProfileId", 0))
    except (TypeError, ValueError):
        return None
    return ("guest", guest_profile_id) if guest_profile_id > 0 else None


def get_request_profile_access(request: Request) -> tuple[dict[str, Any], dict[str, Any]] | None:
    auth_user = parse_token(request.cookies.get(AUTH_SESSION_COOKIE, ""))
    if not auth_user:
        return None
    identity = get_token_profile(auth_user)
    if not identity:
        return None
    profile_access = get_profile_access(*identity)
    if not profile_access or profile_access["is_banned"]:
        return None
    return auth_user, {**profile_access, "profile_type": identity[0], "profile_id": identity[1]}


def get_editor_actor(request: Request) -> dict[str, Any]:
    if has_dev_tools_access(request):
        return {"permission_level": "Owner", "profile_type": None, "profile_id": None}

    profile = get_request_profile_access(request)
    if not profile:
        raise HTTPException(status_code=401, detail="A signed-in editor account is required")
    return profile[1]


def permission_rank(permission_level: str) -> int:
    try:
        return PERMISSION_LEVELS.index(permission_level)
    except ValueError:
        return 0


def world_profile_key(profile_type: str, profile_id: int) -> str:
    return f"{profile_type}:{profile_id}"


def get_world_role(world: dict[str, Any], player: dict[str, Any]) -> str:
    lock = world.get("world_lock")
    if not isinstance(lock, dict):
        return "admin" if player.get("world_bypass") is True else "player"

    profile_key = str(player.get("profile_key") or "")
    if profile_key and profile_key == lock.get("owner_key"):
        return "owner"
    if profile_key and any(
        str(admin.get("profile_key") or "") == profile_key
        for admin in lock.get("admins", [])
        if isinstance(admin, dict)
    ):
        return "admin"
    if player.get("world_bypass") is True:
        return "admin"
    if permission_rank(str(player.get("permission_level", "Player"))) >= permission_rank("Admin"):
        return "server_admin"
    return "public" if lock.get("public_access") is True else "player"


def can_edit_world(world: dict[str, Any], player: dict[str, Any]) -> bool:
    lock = world.get("world_lock")
    if not isinstance(lock, dict):
        return True
    return lock.get("public_access") is True or get_world_role(world, player) in {"owner", "admin"}


def can_edit_door_settings(world: dict[str, Any], player: dict[str, Any]) -> bool:
    lock = world.get("world_lock")
    return isinstance(lock, dict) and (
        lock.get("public_access") is True or get_world_role(world, player) in {"owner", "admin"}
    )


def can_manage_world_lock(world: dict[str, Any], player: dict[str, Any]) -> bool:
    return get_world_role(world, player) == "owner"


async def deny_world_edit(websocket: WebSocket, player: dict[str, Any], message: str) -> None:
    now = time.time()
    if now - float(player.get("_last_world_edit_denial", 0)) < 1:
        return
    player["_last_world_edit_denial"] = now
    await ws_send(websocket, {"type": "system_message", "message": message})


def serialize_world_lock(world: dict[str, Any]) -> dict[str, Any] | None:
    lock = world.get("world_lock")
    if not isinstance(lock, dict):
        return None
    active_names = {
        str(player.get("profile_key") or ""): str(player.get("username") or "Player")
        for player in world.get("players", {}).values()
        if isinstance(player, dict) and player.get("profile_key")
    }
    return {
        "x": int(lock["x"]),
        "y": int(lock["y"]),
        "ownerName": active_names.get(
            str(lock.get("owner_key") or ""),
            str(lock.get("owner_name") or "Player"),
        ),
        "admins": [
            active_names.get(
                str(admin.get("profile_key") or ""),
                str(admin.get("username") or "Player"),
            )
            for admin in lock.get("admins", [])
            if isinstance(admin, dict)
        ],
        "adminProfiles": [
            {
                "profileKey": str(admin.get("profile_key") or ""),
                "username": active_names.get(
                    str(admin.get("profile_key") or ""),
                    str(admin.get("username") or "Player"),
                ),
            }
            for admin in lock.get("admins", [])
            if isinstance(admin, dict) and admin.get("profile_key")
        ],
        "publicAccess": lock.get("public_access") is True,
    }


def get_door_block_type(block_id: int) -> str:
    block = BLOCKS_BY_ID.get(int(block_id)) or {}
    return str(block.get("BLOCK_TYPE", "")).strip().upper()


def get_world_door_configs(world: dict[str, Any]) -> dict[int, dict[str, Any]]:
    configs = world_utils.sanitize_door_configs(
        world.get("door_configs"), int(world.get("width", 0)), int(world.get("height", 0))
    )
    world["door_configs"] = configs
    return configs


def serialize_door_configs(world: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(index): serialize_door_config(config)
        for index, config in get_world_door_configs(world).items()
    }


def serialize_door_config(config: dict[str, Any]) -> dict[str, Any]:
    return {
        "doorId": str(config.get("door_id") or ""),
        "label": str(config.get("label") or ""),
        "targetWorld": str(config.get("target_world") or ""),
        "targetDoorId": str(config.get("target_door_id") or ""),
        "walkable": config.get("walkable") is True,
    }


def prune_world_door_configs(world: dict[str, Any]) -> dict[int, dict[str, Any]]:
    configs = get_world_door_configs(world)
    foreground = world.get("foreground", [])
    width = int(world.get("width", 0))
    retained: dict[int, dict[str, Any]] = {}
    for index, config in configs.items():
        if index >= len(foreground):
            continue
        block_type = get_door_block_type(int(foreground[index]))
        if block_type == "DOOR_ENTERABLE":
            retained[index] = {
                **config,
                "walkable": False,
            }
        elif block_type == "DOOR_WALKABLE":
            retained[index] = {
                **config,
                "door_id": "",
                "label": "",
                "target_world": "",
                "target_door_id": "",
            }
    world["door_configs"] = retained
    return retained


def update_door_config_for_tile(world: dict[str, Any], x: int, y: int) -> bool:
    index = y * int(world["width"]) + x
    configs = get_world_door_configs(world)
    block_type = get_door_block_type(int(world["foreground"][index]))
    if block_type not in {"DOOR_ENTERABLE", "DOOR_WALKABLE"}:
        return configs.pop(index, None) is not None

    existing = configs.get(index, {})
    normalized = {
        "door_id": str(existing.get("door_id") or "") if block_type == "DOOR_ENTERABLE" else "",
        "label": str(existing.get("label") or "") if block_type == "DOOR_ENTERABLE" else "",
        "target_world": str(existing.get("target_world") or "") if block_type == "DOOR_ENTERABLE" else "",
        "target_door_id": str(existing.get("target_door_id") or "") if block_type == "DOOR_ENTERABLE" else "",
        "walkable": existing.get("walkable") is True if block_type == "DOOR_WALKABLE" else False,
    }
    if existing == normalized:
        return False
    configs[index] = normalized
    return True


def find_world_door_by_id(world: dict[str, Any], door_id: str) -> tuple[int, int, int] | None:
    requested_id = door_id.strip().casefold()
    if not requested_id:
        return None

    width = int(world["width"])
    foreground = world.get("foreground", [])
    for index, config in sorted(get_world_door_configs(world).items()):
        if index >= len(foreground) or get_door_block_type(int(foreground[index])) != "DOOR_ENTERABLE":
            continue
        if str(config.get("door_id") or "").casefold() == requested_id:
            return index, index % width, index // width
    return None


def get_door_arrival_position(world: dict[str, Any], door_id: str) -> tuple[float, float] | None:
    if not door_id:
        spawn_x, spawn_y = get_spawn_from_door(world)
        return spawn_x, spawn_y

    arrival_door = find_world_door_by_id(world, door_id)
    if arrival_door is None:
        return None
    _, arrival_x, arrival_y = arrival_door
    return float(arrival_x + 0.14), float(arrival_y + 0.08)


def is_player_on_door_tile(player: dict[str, Any], door_x: int, door_y: int) -> bool:
    try:
        player_x = float(player["x"])
        player_y = float(player["y"])
    except (KeyError, TypeError, ValueError):
        return False

    player_center_x = player_x + PLAYER_COLLIDER_WIDTH / 2
    player_feet_y = player_y + PLAYER_COLLIDER_HEIGHT
    return (
        door_x <= player_center_x < door_x + 1
        and door_y <= player_y + PLAYER_COLLIDER_HEIGHT / 2 < door_y + 1
        and abs(player_feet_y - (door_y + 1)) <= 0.2
    )


def is_player_using_world_door(
    world: dict[str, Any],
    player: dict[str, Any],
    tile_x: int,
    tile_y: int,
) -> bool:
    door = sanitize_door(world.get("door"), int(world["width"]), int(world["height"]))
    return (
        tile_x == door["x"]
        and tile_y == door["y"]
        and is_player_on_door_tile(player, door["x"], door["y"])
    )


def get_entered_walkable_door_tile(
    world: dict[str, Any],
    previous_x: float,
    previous_y: float,
    x: float,
    y: float,
) -> tuple[int, int] | None:
    width = int(world.get("width", 0))
    height = int(world.get("height", 0))
    previous_tile = (
        int(previous_x + PLAYER_COLLIDER_WIDTH / 2),
        int(previous_y + PLAYER_COLLIDER_HEIGHT / 2),
    )
    entered_tile = (
        int(x + PLAYER_COLLIDER_WIDTH / 2),
        int(y + PLAYER_COLLIDER_HEIGHT / 2),
    )
    tile_x, tile_y = entered_tile
    if previous_tile == entered_tile or tile_x < 0 or tile_x >= width or tile_y < 0 or tile_y >= height:
        return None

    index = tile_y * width + tile_x
    foreground = world.get("foreground", [])
    if index >= len(foreground) or get_door_block_type(int(foreground[index])) != "DOOR_WALKABLE":
        return None

    return entered_tile


def world_exists(name: str) -> bool:
    if name in world_cache:
        return True
    with get_db() as conn:
        return conn.execute("SELECT 1 FROM worlds WHERE name = ?", (name,)).fetchone() is not None


def get_world_lock_block_ids() -> set[int]:
    refresh_block_definitions_if_changed()
    return {
        block_id
        for block_id, block in BLOCKS_BY_ID.items()
        if str(block.get("BLOCK_TYPE", "")).strip().upper() == "WORLD_LOCK"
    }


def get_world_lock_block_id() -> int | None:
    block_ids = get_world_lock_block_ids()
    return min(block_ids) if block_ids else None


def is_world_lock_block(block_id: int) -> bool:
    return block_id in get_world_lock_block_ids()


def claim_world_lock_block(
    world: dict[str, Any],
    x: int,
    y: int,
    player: dict[str, Any],
    block_id: int | None = None,
) -> bool:
    if isinstance(world.get("world_lock"), dict):
        return False

    block_ids = get_world_lock_block_ids()
    block_id = min(block_ids) if block_id is None and block_ids else block_id
    width = int(world.get("width", 0))
    height = int(world.get("height", 0))
    foreground = world.get("foreground")
    background = world.get("background")
    if (
        block_id is None
        or block_id not in block_ids
        or not isinstance(foreground, list)
        or x < 0
        or x >= width
        or y < 0
        or y >= height
        or len(foreground) != width * height
        or (isinstance(background, list) and len(background) != width * height)
    ):
        return False

    lock_index = y * width + x
    for tiles in (foreground, background):
        if not isinstance(tiles, list):
            continue
        if any(tile_id in block_ids for index, tile_id in enumerate(tiles) if index != lock_index):
            return False

    foreground[lock_index] = block_id
    if isinstance(background, list) and background[lock_index] in block_ids:
        background[lock_index] = 0
    world["world_lock"] = {
        "x": x,
        "y": y,
        "owner_key": str(player.get("profile_key") or ""),
        "owner_name": str(player.get("username") or "Player"),
        "admins": [],
        "public_access": False,
    }
    return True


def synchronize_world_lock_block(world: dict[str, Any]) -> bool:
    lock = world.get("world_lock")
    block_ids = get_world_lock_block_ids()
    if not block_ids:
        return False

    foreground = world.get("foreground")
    background = world.get("background")
    if not isinstance(foreground, list):
        return False

    try:
        width = int(world["width"])
        height = int(world["height"])
    except (KeyError, TypeError, ValueError):
        return False
    if (
        width <= 0
        or height <= 0
        or len(foreground) != width * height
        or (isinstance(background, list) and len(background) != width * height)
    ):
        return False

    changed = False
    if not isinstance(lock, dict):
        lock_index = next((i for i, tile_id in enumerate(foreground) if tile_id in block_ids), None)
        if lock_index is not None:
            lock_x, lock_y = lock_index % width, lock_index // width
        elif isinstance(background, list):
            lock_index = next((i for i, tile_id in enumerate(background) if tile_id in block_ids), None)
            if lock_index is None:
                return False
            lock_x, lock_y = lock_index % width, lock_index // width
        else:
            return False
        world["world_lock"] = {
            "x": lock_x,
            "y": lock_y,
            "owner_key": "",
            "owner_name": "World Lock",
            "admins": [],
            "public_access": False,
        }
        lock = world["world_lock"]
        changed = True

    try:
        x = int(lock["x"])
        y = int(lock["y"])
    except (KeyError, TypeError, ValueError):
        return False

    if (
        x < 0
        or x >= width
        or y < 0
        or y >= height
    ):
        return False

    lock_index = y * width + x
    foreground_tile = foreground[lock_index]
    background_tile = background[lock_index] if isinstance(background, list) else None
    lock_block_id = (
        foreground_tile
        if foreground_tile in block_ids
        else background_tile
        if background_tile in block_ids
        else min(block_ids)
    )
    for index, tile_id in enumerate(foreground):
        if index != lock_index and tile_id in block_ids:
            foreground[index] = 0
            changed = True
    if isinstance(background, list):
        for index, tile_id in enumerate(background):
            if tile_id in block_ids:
                background[index] = 0
                changed = True
    if foreground[lock_index] != lock_block_id:
        foreground[lock_index] = lock_block_id
        changed = True
    return changed


def update_world_player_roles(world: dict[str, Any]) -> list[dict[str, Any]]:
    updates = []
    for player in world.get("players", {}).values():
        if not isinstance(player, dict):
            continue
        role = get_world_role(world, player)
        name_color = {
            "owner": "#22c55e",
            "admin": "#86efac",
        }.get(role, str(player.get("profile_name_color") or "#FFFFFF"))
        skin_color = str(player.get("skin_color") or DEFAULT_SKIN_COLOR)
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", skin_color):
            skin_color = DEFAULT_SKIN_COLOR
        player["world_role"] = role
        player["name_color"] = name_color
        player["skin_color"] = skin_color.upper()
        updates.append({
            "type": "player_profile_updated",
            "id": player.get("id"),
            "username": player.get("username", "player"),
            "nameColor": name_color,
            "skinColor": skin_color.upper(),
            "permissionLevel": player.get("permission_level", "Player"),
            "worldRole": role,
        })
    return updates


def require_owner_editor_actor(request: Request) -> dict[str, Any]:
    actor = get_editor_actor(request)
    if permission_rank(actor["permission_level"]) < permission_rank("Owner"):
        raise HTTPException(status_code=403, detail="Only Owners may perform this action")
    return actor


def valid_user_delete_pin(pin: str) -> bool:
    submitted_pin = pin.strip()
    return bool(
        USER_DELETE_PIN
        and submitted_pin
        and hmac.compare_digest(submitted_pin, USER_DELETE_PIN)
    )


def require_user_editor_pin(request: Request) -> None:
    if not USER_DELETE_PIN:
        raise HTTPException(status_code=503, detail="User editor PIN is not configured")
    if not valid_user_delete_pin(request.headers.get("x-pixelverse-user-editor-pin", "")):
        raise HTTPException(status_code=403, detail="Incorrect user editor PIN")


def regular_guest_purge_candidates(inactive_days: int, *, now: int | None = None) -> tuple[int, list[int]]:
    current_time = int(time.time()) if now is None else int(now)
    cutoff = current_time - inactive_days * 24 * 60 * 60
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT gp.id
            FROM guest_profiles gp
            WHERE COALESCE(
                NULLIF(gp.last_login_at, 0),
                NULLIF(gp.last_connected_at, 0),
                gp.created_at
            ) <= ?
              AND COALESCE(gp.permission_level, 'Player') != 'Owner'
            ORDER BY gp.id
            """,
            (cutoff,),
        ).fetchall()
    online_guest_ids: set[int] = set()
    for client in clients.values():
        if client.get("profile_type") != "guest":
            continue
        try:
            online_guest_ids.add(int(client.get("profile_id") or 0))
        except (TypeError, ValueError):
            continue
    eligible_ids = [int(row["id"]) for row in rows if int(row["id"]) not in online_guest_ids]
    return cutoff, eligible_ids


def set_auth_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        AUTH_SESSION_COOKIE,
        token,
        max_age=7 * 24 * 60 * 60,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )


def ensure_auth_profile_not_banned(auth_user: dict[str, Any]) -> dict[str, Any]:
    identity = get_token_profile(auth_user)
    profile_access = get_profile_access(*identity) if identity else None
    if not profile_access:
        raise HTTPException(status_code=401, detail="Invalid profile")
    if profile_access["is_banned"]:
        raise HTTPException(status_code=403, detail="This account is banned")
    return profile_access


@asynccontextmanager
async def lifespan(_app: FastAPI):
    bundle_path = PUBLIC_DIR / "build" / "game.bundle.js"
    source_paths = [BASE_DIR / "scripts" / "build_bundle.py", PUBLIC_DIR / "game.js"]
    source_paths.extend((PUBLIC_DIR / "game").glob("*.js"))
    if not bundle_path.is_file() or any(path.stat().st_mtime > bundle_path.stat().st_mtime for path in source_paths):
        subprocess.run(
            [sys.executable, str(BASE_DIR / "scripts" / "build_bundle.py")],
            cwd=BASE_DIR,
            check=True,
        )

    async def periodic_flush() -> None:
        while True:
            await asyncio.sleep(30)
            for world in list(world_cache.values()):
                await asyncio.to_thread(save_world, world)

    async def periodic_db_backup() -> None:
        await asyncio.to_thread(backup_database)
        while True:
            await asyncio.sleep(30 * 60)
            await asyncio.to_thread(backup_database)

    async def periodic_damage_regen() -> None:
        while True:
            await asyncio.sleep(0.5)
            now_monotonic = time.monotonic()
            for world in list(world_cache.values()):
                expired = collect_expired_tile_damage(world, now_monotonic)
                for entry in expired:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "tile_damage_clear",
                            "x": int(entry["x"]),
                            "y": int(entry["y"]),
                            "layer": str(entry["layer"]),
                        },
                    )

    flush_task = asyncio.create_task(periodic_flush())
    regen_task = asyncio.create_task(periodic_damage_regen())
    backup_task = asyncio.create_task(periodic_db_backup())
    try:
        yield
    finally:
        flush_task.cancel()
        regen_task.cancel()
        backup_task.cancel()
        for world in list(world_cache.values()):
            await asyncio.to_thread(save_world, world)


app = FastAPI(lifespan=lifespan)
initialize_db()
refresh_block_definitions_if_changed(force=True)


@app.middleware("http")
async def protect_dev_tools(request: Request, call_next):
    path = request.url.path.strip("/")
    is_editor_page = path in EDITOR_PAGE_NAMES
    is_editor_api = path.startswith("api/tools/") and path != "api/tools/dev-access"
    if (is_editor_page or is_editor_api) and not has_dev_tools_access(request):
        is_user_editor = path == "user-editor.html" or path.startswith("api/tools/users")
        profile = get_request_profile_access(request)
        if is_user_editor and profile:
            return await call_next(request)
        required_level = "Admin"
        actual_level = profile[1]["permission_level"] if profile else ""
        if not profile or permission_rank(actual_level) < permission_rank(required_level):
            if is_editor_page:
                return RedirectResponse(f"/?devTools=1&returnTo=/{path}", status_code=303)
            status_code = 401 if not profile else 403
            return JSONResponse({"detail": "Insufficient permission for developer tools"}, status_code=status_code)
    return await call_next(request)


@app.post("/api/tools/dev-access")
def unlock_dev_tools(payload: DevToolsPinBody, response: Response) -> dict[str, Any]:
    if not hmac.compare_digest(payload.pin.strip(), DEV_TOOLS_PIN):
        raise HTTPException(status_code=403, detail="Incorrect developer tools PIN")

    expires_at = int(time.time()) + DEV_TOOLS_SESSION_SECONDS
    response.set_cookie(
        DEV_TOOLS_SESSION_COOKIE,
        make_dev_tools_session(expires_at),
        max_age=DEV_TOOLS_SESSION_SECONDS,
        httponly=True,
        samesite="lax",
    )
    return {"ok": True, "expiresAt": expires_at}


register_editor_routes(
    app,
    public_dir=PUBLIC_DIR,
    blocks_path=BLOCKS_PATH,
    seeds_path=SEEDS_PATH,
    weather_path=WEATHER_PATH,
    events_path=EVENTS_PATH,
    news_path=NEWS_PATH,
    splices_path=SPLICES_PATH,
    load_blocks_payload=load_blocks_payload,
    load_seeds_payload=load_seeds_payload,
    load_weather_payload=load_weather_payload,
    refresh_block_definitions_if_changed=refresh_block_definitions_if_changed,
)


def user_editor_profile_payload(row: Any, profile_type: str, *, detailed: bool) -> dict[str, Any]:
    permission_level = str(row["permission_level"] or "Player")
    if permission_level not in PERMISSION_LEVELS:
        permission_level = "Player"
    account_type = {"user": "registered", "guest": "guest", "sbox": "s&box"}[profile_type]
    result: dict[str, Any] = {
        "id": int(row["id"]),
        "profileType": profile_type,
        "accountType": account_type,
        "username": str(row["username"]),
        "lastLoginAt": int(row["last_login_at"] or 0) or None,
        "permissionLevel": permission_level,
        "isBanned": bool(row["is_banned"]),
        "online": any(
            client.get("world_name")
            and client.get("profile_type") == profile_type
            and int(client.get("profile_id") or 0) == int(row["id"])
            for client in clients.values()
        ),
    }
    if detailed:
        name_color = str(row["name_color"] or "#FFFFFF")
        result.update({
            "nameColor": name_color if re.fullmatch(r"#[0-9a-fA-F]{6}", name_color) else "#FFFFFF",
            "gems": max(0, int(row["gems"] or 0)),
            "inventorySlots": max(1, int(row["inventory_slots"] or 20)),
            "inventory": inventory_to_client_payload(parse_inventory_json(row["inventory_json"])),
        })
    return result


def load_user_editor_profile(profile_type: str, profile_id: int) -> Any:
    if profile_type == "user":
        sql = "SELECT id, username, gems, inventory_json, inventory_slots, permission_level, name_color, is_banned, last_login_at FROM users WHERE id = ?"
    elif profile_type == "guest":
        sql = """
            SELECT id, username, gems, inventory_json, inventory_slots,
                   permission_level, name_color, is_banned, last_login_at
            FROM guest_profiles WHERE id = ?
        """
    elif profile_type == "sbox":
        sql = """
            SELECT id, username, gems, inventory_json, inventory_slots,
                   permission_level, name_color, is_banned, last_login_at
            FROM sbox_profiles WHERE id = ?
        """
    else:
        raise HTTPException(status_code=404, detail="Profile not found")

    with get_db() as conn:
        row = conn.execute(sql, (profile_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    return row


@app.get("/api/tools/users")
def get_user_editor_profiles(request: Request) -> dict[str, Any]:
    require_user_editor_pin(request)
    actor = get_editor_actor(request)
    with get_db() as conn:
        users = conn.execute(
            "SELECT id, username, gems, inventory_json, inventory_slots, permission_level, name_color, is_banned, last_login_at FROM users ORDER BY username COLLATE NOCASE"
        ).fetchall()
        guests = conn.execute(
            """
            SELECT id, username, gems, inventory_json, inventory_slots,
                   permission_level, name_color, is_banned, last_login_at
            FROM guest_profiles ORDER BY username COLLATE NOCASE
            """
        ).fetchall()
        sbox_profiles = conn.execute(
            """
            SELECT id, username, gems, inventory_json, inventory_slots,
                   permission_level, name_color, is_banned, last_login_at
            FROM sbox_profiles ORDER BY username COLLATE NOCASE
            """
        ).fetchall()

    profiles = [
        user_editor_profile_payload(row, "user", detailed=True) for row in users
    ] + [
        user_editor_profile_payload(row, "guest", detailed=True) for row in guests
    ] + [
        user_editor_profile_payload(row, "sbox", detailed=True) for row in sbox_profiles
    ]
    profiles.sort(key=lambda profile: (profile["username"].casefold(), profile["profileType"], profile["id"]))
    return {
        "profiles": profiles,
        "permissionLevels": list(PERMISSION_LEVELS),
        "actorPermissionLevel": actor["permission_level"],
        "actorProfileType": actor.get("profile_type"),
        "actorProfileId": actor.get("profile_id"),
        "canEditRoles": True,
        "canEditProfileData": True,
    }


@app.put("/api/tools/users/{profile_type}/{profile_id}")
async def save_user_editor_profile(
    profile_type: str,
    profile_id: int,
    payload: UserEditorSaveBody,
    request: Request,
) -> dict[str, Any]:
    require_user_editor_pin(request)
    actor = get_editor_actor(request)
    actor_rank = permission_rank(actor["permission_level"])
    if profile_id <= 0:
        raise HTTPException(status_code=404, detail="Profile not found")

    load_user_editor_profile(profile_type, profile_id)
    if payload.isBanned is not None and actor_rank < permission_rank("Mod"):
        raise HTTPException(status_code=403, detail="Mods or higher are required to change ban status")

    updates: dict[str, Any] = {}
    if payload.permissionLevel is not None:
        if payload.permissionLevel not in PERMISSION_LEVELS:
            raise HTTPException(status_code=400, detail="Invalid permission level")
        updates["permission_level"] = payload.permissionLevel
    if payload.nameColor is not None:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", payload.nameColor):
            raise HTTPException(status_code=400, detail="Name color must be a six-digit hex color")
        updates["name_color"] = payload.nameColor.upper()
    if payload.gems is not None:
        updates["gems"] = payload.gems
    if payload.inventorySlots is not None:
        updates["inventory_slots"] = payload.inventorySlots
    if payload.inventory is not None:
        normalized_inventory: dict[str, int] = {}
        for key, count in payload.inventory.items():
            if not parse_inventory_key(key) or isinstance(count, bool) or count < 0 or count > 1_000_000_000:
                raise HTTPException(status_code=400, detail="Inventory contains an invalid item or count")
            if count > 0:
                normalized_inventory[key] = count
        updates["inventory_json"] = serialize_inventory_json(normalized_inventory)
    if payload.isBanned is not None:
        updates["is_banned"] = int(payload.isBanned)
    if not updates:
        raise HTTPException(status_code=400, detail="No profile changes were provided")

    if profile_type not in {"user", "guest", "sbox"}:
        raise HTTPException(status_code=404, detail="Profile not found")
    table = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}[profile_type]
    assignments = ", ".join(f"{column} = ?" for column in updates)
    with get_db() as conn:
        conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?",
            (*updates.values(), profile_id),
        )

    updated_row = load_user_editor_profile(profile_type, profile_id)
    inventory = parse_inventory_json(updated_row["inventory_json"])
    for client in list(clients.values()):
        if client.get("profile_type") != profile_type or int(client.get("profile_id") or 0) != profile_id:
            continue
        world = world_cache.get(str(client.get("world_name") or ""))
        player = world.get("players", {}).get(client["id"]) if world else None
        if player is not None and world is not None:
            player["username"] = str(updated_row["username"])
            player.update({
                "permission_level": str(updated_row["permission_level"] or "Player"),
                "profile_name_color": str(updated_row["name_color"] or "#FFFFFF"),
                "gems": int(updated_row["gems"] or 0),
                "inventory_slots": int(updated_row["inventory_slots"] or 20),
                "inventory": inventory,
            })
            profile_updates = update_world_player_roles(world)
            await ws_send(client["ws"], {
                "type": "gems_update",
                "gems": player["gems"],
            })
            await ws_send(client["ws"], {
                "type": "inventory_update",
                "inventory": inventory_to_client_payload(inventory),
            })
            await ws_send(client["ws"], {
                "type": "inventory_slots",
                "inventorySlots": player["inventory_slots"],
            })
            for profile_update in profile_updates:
                await broadcast_to_world(world, profile_update)
        if bool(updated_row["is_banned"]):
            await leave_world(client, world_cache)
            await client["ws"].close(code=4003, reason="Account banned")

    return {
        "ok": True,
        "profile": user_editor_profile_payload(updated_row, profile_type, detailed=True),
    }


@app.delete("/api/tools/users/{profile_type}/{profile_id}")
async def delete_user_editor_profile(
    profile_type: str,
    profile_id: int,
    request: Request,
) -> dict[str, Any]:
    require_user_editor_pin(request)
    actor = require_owner_editor_actor(request)
    if profile_id <= 0:
        raise HTTPException(status_code=404, detail="Profile not found")

    row = load_user_editor_profile(profile_type, profile_id)
    target_role = str(row["permission_level"] or "Player")
    if target_role == "Owner":
        raise HTTPException(status_code=403, detail="Owner profiles cannot be deleted")
    if actor.get("profile_type") == profile_type and int(actor.get("profile_id") or 0) == profile_id:
        raise HTTPException(status_code=403, detail="You cannot delete the account currently signed in")

    with get_db() as conn:
        table = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}[profile_type]
        deleted = conn.execute(
            f"DELETE FROM {table} WHERE id = ? AND COALESCE(permission_level, 'Player') != 'Owner'",
            (profile_id,),
        )
        if deleted.rowcount != 1:
            raise HTTPException(status_code=403, detail="Owner profiles cannot be deleted")

    for client in list(clients.values()):
        if client.get("profile_type") != profile_type or int(client.get("profile_id") or 0) != profile_id:
            continue
        await leave_world(client, world_cache)
        await client["ws"].close(code=4004, reason="Account deleted")

    return {"ok": True, "deleted": True}


@app.get("/api/tools/users/guest-purge-preview")
def preview_inactive_guest_purge(request: Request, inactiveDays: int = 30) -> dict[str, Any]:
    require_user_editor_pin(request)
    require_owner_editor_actor(request)
    if inactiveDays < 1 or inactiveDays > 36500:
        raise HTTPException(status_code=422, detail="Inactive days must be between 1 and 36,500")
    cutoff, eligible_ids = regular_guest_purge_candidates(inactiveDays)
    return {
        "inactiveDays": inactiveDays,
        "eligibleCount": len(eligible_ids),
        "cutoffAt": cutoff,
    }


@app.post("/api/tools/users/purge-guests")
def purge_inactive_guest_profiles(
    payload: PurgeGuestProfilesBody,
    request: Request,
) -> dict[str, Any]:
    require_user_editor_pin(request)
    require_owner_editor_actor(request)

    cutoff, eligible_ids = regular_guest_purge_candidates(payload.inactiveDays)
    if len(eligible_ids) != payload.expectedCount:
        raise HTTPException(status_code=409, detail="Eligible guest count changed; refresh the preview before purging")
    deleted_count = 0
    with get_db() as conn:
        for profile_id in eligible_ids:
            deleted = conn.execute(
                """
                DELETE FROM guest_profiles
                WHERE id = ?
                  AND COALESCE(
                      NULLIF(last_login_at, 0),
                      NULLIF(last_connected_at, 0),
                      created_at
                  ) <= ?
                  AND COALESCE(permission_level, 'Player') != 'Owner'
                """,
                (profile_id, cutoff),
            )
            deleted_count += deleted.rowcount

    return {
        "ok": True,
        "deletedCount": deleted_count,
        "inactiveDays": payload.inactiveDays,
    }


@app.post("/api/tools/users/{profile_type}/{profile_id}/kick")
async def kick_user_editor_profile(profile_type: str, profile_id: int, request: Request) -> dict[str, Any]:
    require_user_editor_pin(request)
    actor = get_editor_actor(request)
    row = load_user_editor_profile(profile_type, profile_id)
    target_role = str(row["permission_level"] or "Player")
    actor_rank = permission_rank(actor["permission_level"])
    target_rank = permission_rank(target_role)
    if (
        (actor_rank == permission_rank("Mod") and target_rank >= permission_rank("Mod"))
        or (actor_rank == permission_rank("Admin") and target_rank >= permission_rank("Owner"))
    ):
        raise HTTPException(status_code=403, detail="You cannot kick a profile at or above your permission level")

    kicked = False
    for client in list(clients.values()):
        if (
            client.get("world_name")
            and client.get("profile_type") == profile_type
            and int(client.get("profile_id") or 0) == profile_id
        ):
            await leave_world(client, world_cache)
            await client["ws"].close(code=4002, reason="Removed by a moderator")
            kicked = True
    return {"ok": True, "kicked": kicked}


@app.get("/api/tools/worlds/editor-list")
def get_world_editor_list() -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute("SELECT name FROM worlds ORDER BY name ASC").fetchall()
    names = {str(row["name"]) for row in rows}
    names.update(world_cache.keys())
    return {"worlds": sorted(names)}


@app.get("/api/tools/worlds/editor-data")
def get_world_editor_data(name: str) -> dict[str, Any]:
    world_name = normalize_name(name)
    if not world_name or len(world_name) > 24:
        raise HTTPException(status_code=400, detail="World name must be 1-24 characters")

    if world_name not in world_cache:
        with get_db() as conn:
            row = conn.execute("SELECT 1 FROM worlds WHERE name = ?", (world_name,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="World not found")

    world = get_world(world_name)
    block_payload = load_blocks_payload()
    seeds_payload = load_seeds_payload()
    atlases = []
    seen_atlas_ids = set()
    for atlas_list in (block_payload.get("atlases", []), seeds_payload.get("atlases", [])):
        if not isinstance(atlas_list, list):
            continue
        for atlas in atlas_list:
            if not isinstance(atlas, dict) or atlas.get("ATLAS_ID") is None:
                continue
            atlas_key = str(atlas["ATLAS_ID"]).strip().lower()
            if not atlas_key or atlas_key in seen_atlas_ids:
                continue
            seen_atlas_ids.add(atlas_key)
            atlases.append(atlas)
    return {
        "world": {
            "name": world["name"],
            "width": world["width"],
            "height": world["height"],
            "foreground": world["foreground"],
            "background": world["background"],
            "door": sanitize_door(world.get("door"), world["width"], world["height"]),
            "doorConfigs": serialize_door_configs(world),
        },
        "atlases": atlases,
        "blocks": block_payload.get("blocks", []),
        "seeds": seeds_payload.get("seeds", []),
        "gemDrops": serialize_gem_drops(world),
        "itemDrops": serialize_seed_drops(world),
        "plantedTrees": serialize_planted_trees(world),
        "serverTimeMs": int(time.time() * 1000),
    }


@app.post("/api/tools/worlds/save")
async def save_world_editor_data(payload: SaveWorldEditorBody) -> dict[str, Any]:
    world_name = normalize_name(payload.name)
    if not world_name:
        raise HTTPException(status_code=400, detail="World name is required")
    cell_count = payload.width * payload.height
    if cell_count > 250_000:
        raise HTTPException(status_code=400, detail="World size cannot exceed 250,000 tiles")
    if len(payload.foreground) != cell_count or len(payload.background) != cell_count:
        raise HTTPException(status_code=400, detail="Tile layers must match the world dimensions")
    if any(tile_id < 0 for tile_id in payload.foreground + payload.background):
        raise HTTPException(status_code=400, detail="Block IDs cannot be negative")
    if payload.door and (payload.door.x >= payload.width or payload.door.y >= payload.height):
        raise HTTPException(status_code=400, detail="Door position must be inside the world")

    world = world_cache.get(world_name)
    if world is None:
        with get_db() as conn:
            row = conn.execute("SELECT 1 FROM worlds WHERE name = ?", (world_name,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="World not found")
        world = get_world(world_name)

    updated_world = copy.deepcopy(world)
    updated_world["width"] = payload.width
    updated_world["height"] = payload.height
    updated_world["foreground"] = payload.foreground
    updated_world["background"] = payload.background
    updated_world["door_configs"] = dict(world.get("door_configs") or {})
    if isinstance(updated_world.get("world_lock"), dict):
        updated_world["world_lock"]["x"] = min(
            max(0, int(updated_world["world_lock"].get("x", 0))),
            payload.width - 1,
        )
        updated_world["world_lock"]["y"] = min(
            max(0, int(updated_world["world_lock"].get("y", 0))),
            payload.height - 1,
        )
    previous_door = sanitize_door(world.get("door"), world["width"], world["height"])
    updated_world["door"] = sanitize_door(
        {"x": payload.door.x, "y": payload.door.y} if payload.door else world.get("door"),
        payload.width,
        payload.height,
    )
    updated_world["tile_damage"] = {}
    updated_world["players"] = {
        client_id: {
            **player,
            "x": max(0.0, min(float(payload.width - 1), float(player.get("x", 0)))),
            "y": max(0.0, min(float(payload.height - 1), float(player.get("y", 0)))),
        }
        for client_id, player in world.get("players", {}).items()
    }

    enforce_bedrock_under_door(updated_world, previous_door=previous_door)
    prune_world_door_configs(updated_world)
    synchronize_world_lock_block(updated_world)
    update_world_player_roles(updated_world)

    entity_events: list[dict[str, Any]] = []
    for change in payload.entityChanges:
        entity_events.extend(apply_world_editor_entity_change(updated_world, change))

    await asyncio.to_thread(world_utils.save_world, updated_world)
    world_cache[world_name] = updated_world

    await broadcast_to_world(
        updated_world,
        {
            "type": "world_editor_updated",
            "width": updated_world["width"],
            "height": updated_world["height"],
            "foreground": updated_world["foreground"],
            "background": updated_world["background"],
            "door": updated_world["door"],
            "doorConfigs": serialize_door_configs(updated_world),
            "worldLock": serialize_world_lock(updated_world),
            "players": [
                {
                    "id": player["id"],
                    "username": player["username"],
                    "nameColor": player.get("name_color", "#FFFFFF"),
                    "skinColor": player.get("skin_color", DEFAULT_SKIN_COLOR),
                    "permissionLevel": player.get("permission_level", "Player"),
                    "worldRole": player.get("world_role", "player"),
                    "x": player["x"],
                    "y": player["y"],
                }
                for player in updated_world["players"].values()
            ],
        },
    )
    for event in entity_events:
        await broadcast_to_world(updated_world, event)
    return {
        "ok": True,
        "name": world_name,
        "width": payload.width,
        "height": payload.height,
        "door": updated_world["door"],
        "gemDrops": serialize_gem_drops(updated_world),
        "itemDrops": serialize_seed_drops(updated_world),
        "plantedTrees": serialize_planted_trees(updated_world),
        "serverTimeMs": int(time.time() * 1000),
    }


def apply_world_editor_entity_change(
    world: dict[str, Any],
    change: WorldEditorEntityChangeBody,
) -> list[dict[str, Any]]:
    action = change.action.strip().lower()
    entity_type = change.entityType.strip().lower()
    if action not in {"add", "erase"} or entity_type not in {"tree", "item", "gem"}:
        raise HTTPException(status_code=400, detail="Unsupported world entity action")

    events: list[dict[str, Any]] = []
    if action == "erase":
        entity_id = str(change.id or "").strip()
        if not entity_id:
            raise HTTPException(status_code=400, detail="An entity ID is required to erase")
        if entity_type == "tree":
            trees = world_utils.ensure_world_tree_state(world)
            tree_key = next(
                (
                    key
                    for key, tree in trees.items()
                    if isinstance(tree, dict) and str(tree.get("id", "")) == entity_id
                ),
                None,
            )
            if tree_key is None:
                raise HTTPException(status_code=404, detail="Tree not found")
            tree = trees.pop(tree_key)
            events.append({"type": "tree_removed", "id": entity_id, "x": int(tree["x"]), "y": int(tree["y"])})
        elif entity_type == "item":
            items = world_utils.ensure_world_seed_state(world)
            if entity_id not in items:
                raise HTTPException(status_code=404, detail="Dropped item not found")
            items.pop(entity_id)
            events.append({"type": "seed_drop_remove", "id": entity_id})
        else:
            gems = world_utils.ensure_world_gem_state(world)
            if entity_id not in gems:
                raise HTTPException(status_code=404, detail="Gem drop not found")
            gems.pop(entity_id)
            events.append({"type": "gem_drop_remove", "id": entity_id})
    else:
        if change.x is None or change.y is None or not (
            0 <= change.x < int(world["width"]) and 0 <= change.y < int(world["height"])
        ):
            raise HTTPException(status_code=400, detail="Entity position must be inside the world")
        tile_x = int(change.x)
        tile_y = int(change.y)
        if entity_type == "tree":
            if change.itemId is None:
                raise HTTPException(status_code=400, detail="Choose a tree seed")
            seed = world_utils.get_item_definition(change.itemId, "seed")
            if not isinstance(seed, dict) or not isinstance(seed.get("TREE"), dict):
                raise HTTPException(status_code=400, detail="The selected seed does not grow a tree")
            if world_utils.get_planted_tree_at(world, tile_x, tile_y):
                raise HTTPException(status_code=409, detail="A tree already occupies that tile")
            tree = place_planted_tree(world, tile_x, tile_y, change.itemId, int(time.time() * 1000))
            if tree is None:
                raise HTTPException(status_code=400, detail="Could not plant that tree")
            tree_data = next(
                entry for entry in serialize_planted_trees(world) if entry["id"] == tree["id"]
            )
            events.append({"type": "tree_planted", "tree": tree_data, "serverTimeMs": int(time.time() * 1000)})
        elif entity_type == "item":
            if change.itemId is None:
                raise HTTPException(status_code=400, detail="Choose an item ID")
            item_type = normalize_item_type(change.itemType)
            drop = world_utils.spawn_item_drop_center(
                world,
                tile_x,
                tile_y,
                change.itemId,
                item_type=item_type,
                allow_tile_stack=True,
            )
            if drop is None:
                raise HTTPException(status_code=400, detail="Could not create that dropped item")
            drop_data = next(
                entry for entry in serialize_seed_drops(world) if entry["id"] == drop["id"]
            )
            events.append({"type": "seed_drop_spawn", "drop": drop_data})
        else:
            if change.value is None:
                raise HTTPException(status_code=400, detail="Choose a gem value")
            drops = world_utils.spawn_gem_drops(world, tile_x, tile_y, change.value)
            if not drops:
                raise HTTPException(status_code=400, detail="Could not create gem drops")
            events.extend(
                {
                    "type": "gem_drop_spawn",
                    "drop": {
                        "id": str(drop["id"]),
                        "x": float(drop["x"]),
                        "y": float(drop["y"]),
                        "value": int(drop["value"]),
                    },
                }
                for drop in drops
            )

    return events


async def schedule_world_save(world_name: str, only_weather: bool = False) -> None:
    # delegate to world_utils implementation
    await world_utils.schedule_world_save(world_name, only_weather)


def get_world(name_input: str | None) -> dict[str, Any]:
    # thin wrapper around world_utils implementation
    return world_utils.get_world(name_input)


@app.get("/")
def root() -> FileResponse:
    return FileResponse(PUBLIC_DIR / "index.html")


@app.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)


@app.post("/internal/prepare_restart")
async def prepare_restart() -> JSONResponse:
    """Notify all connected clients that the server is updating, then close sockets.

    This endpoint is intended to be called by local administration tooling (start.bat)
    prior to killing the process so clients receive a graceful notice and hard-refresh.
    """
    await _broadcast_to_all_clients(
        {
            "type": "server_update",
            "countdown": 0,
            "message": "Game is updating. You will be disconnected",
        }
    )

    # Close sockets to ensure clients enter reconnect flow promptly.
    for client in list(clients.values()):
        try:
            await client["ws"].close()
        except Exception:
            pass

    return JSONResponse({"status": "ok"})


@app.post("/api/auth/register")
def register(payload: RegisterBody, request: Request, response: Response) -> dict[str, Any]:
    username = normalize_name(payload.username)

    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Username already exists")

        now = int(time.time())
        password_hash = hash_password(payload.password)
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, password_hash, now),
        )
        lastrowid = cursor.lastrowid
        if lastrowid is None:
            raise HTTPException(status_code=500, detail="Failed to create user")
        user_id = int(lastrowid)

    record_user_login(user_id)
    token = create_token(user_id, username)
    set_auth_session_cookie(response, request, token)
    return {"token": token, "user": {"id": user_id, "username": username, "profileType": "user"}}


@app.post("/api/auth/login")
def login(payload: LoginBody, request: Request, response: Response) -> dict[str, Any]:
    username = normalize_name(payload.username)

    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if bool(user["is_banned"]):
        raise HTTPException(status_code=403, detail="This account is banned")

    user_id = int(user["id"])
    record_user_login(user_id)
    token = create_token(user_id, user["username"])
    set_auth_session_cookie(response, request, token)
    return {
        "token": token,
        "user": {"id": int(user["id"]), "username": user["username"], "profileType": "user"},
    }


@app.post("/api/auth/guest")
def guest_login(payload: GuestLoginBody, request: Request, response: Response) -> dict[str, Any]:
    profile = get_or_create_guest_profile(payload.deviceId)
    if not profile:
        raise HTTPException(status_code=400, detail="Invalid guest device id")

    profile_id = int(profile["id"])
    profile_access = get_profile_access("guest", profile_id)
    if not profile_access or profile_access["is_banned"]:
        raise HTTPException(status_code=403, detail="This account is banned")
    record_guest_login(profile_id)
    guest_id = -(1_000_000 + profile_id)
    guest_username = str(profile["username"])

    token = create_token(
        guest_id,
        guest_username,
        extra_claims={
            "guestProfileId": profile_id,
            "guestDeviceId": str(profile["device_id"]),
        },
    )
    set_auth_session_cookie(response, request, token)
    return {
        "token": token,
        "user": {
            "id": guest_id,
            "username": guest_username,
            "profileType": "guest",
        },
    }


@app.post("/api/auth/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(AUTH_SESSION_COOKIE, path="/", samesite="lax")
    return {"ok": True}


def validate_sbox_auth_token(steam_id: str, token: str) -> bool:
    request = urllib.request.Request(
        "https://public.facepunch.com/sbox/auth/token",
        data=json.dumps({"steamid": int(steam_id), "token": token}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            if response.status != 200:
                raise HTTPException(status_code=502, detail="Unable to validate s&box account")
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in {400, 401, 403}:
            return False
        raise HTTPException(status_code=502, detail="Unable to validate s&box account") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise HTTPException(status_code=502, detail="Unable to reach s&box account validation") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=502, detail="Invalid response from s&box account validation") from error

    if not isinstance(result, dict):
        raise HTTPException(status_code=502, detail="Invalid response from s&box account validation")

    status = result.get("status", result.get("Status"))
    verified_steam_id = result.get("steamid", result.get("SteamId"))
    return status == "ok" and str(verified_steam_id) == steam_id


@app.post("/api/auth/sbox")
async def sbox_login(payload: SboxLoginBody, request: Request, response: Response) -> dict[str, Any]:
    steam_id = payload.steamId.strip()
    if not re.fullmatch(r"[0-9]{1,20}", steam_id) or not 0 < int(steam_id) <= (2**64 - 1):
        raise HTTPException(status_code=422, detail="Invalid s&box Steam ID")

    if not await asyncio.to_thread(validate_sbox_auth_token, steam_id, payload.token):
        raise HTTPException(status_code=401, detail="Invalid s&box authentication token")

    profile = await asyncio.to_thread(
        get_or_create_sbox_profile,
        steam_id,
        payload.displayName,
    )
    profile_id = int(profile["id"])
    profile_access = get_profile_access("sbox", profile_id)
    if not profile_access or profile_access["is_banned"]:
        raise HTTPException(status_code=403, detail="This account is banned")
    await asyncio.to_thread(record_sbox_login, profile["id"])
    sbox_profile_id = int(profile["id"])
    guest_id = -(1_000_000 + sbox_profile_id)
    token = create_token(
        guest_id,
        str(profile["username"]),
        extra_claims={
            "guestProfileId": sbox_profile_id,
            "sboxProfileId": sbox_profile_id,
            "sboxSteamId": steam_id,
        },
    )
    set_auth_session_cookie(response, request, token)
    return {
        "token": token,
        "user": {
            "id": guest_id,
            "username": str(profile["username"]),
            "profileType": "sbox",
        },
    }


@app.get("/api/worlds")
def list_worlds(
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")

    token = authorization[7:]
    auth_user = parse_token(token)
    if not auth_user:
        raise HTTPException(status_code=401, detail="Invalid token")
    ensure_auth_profile_not_banned(auth_user)
    set_auth_session_cookie(response, request, token)

    with get_db() as conn:
        rows = conn.execute("SELECT name FROM worlds ORDER BY name ASC").fetchall()

    names = [str(row["name"]) for row in rows]
    if "start" not in names:
        names.insert(0, "start")

    return {"worlds": names}


@app.get("/api/bootstrap")
def bootstrap_payload(authorization: str | None = Header(default=None)) -> JSONResponse:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")

    token = authorization[7:]
    auth_user = parse_token(token)
    if not auth_user:
        raise HTTPException(status_code=401, detail="Invalid token")
    ensure_auth_profile_not_banned(auth_user)

    blocks_payload = load_blocks_payload()

    texture47_atlas_ids: set[str] = set()
    for block in blocks_payload.get("blocks", []):
        if not isinstance(block, dict):
            continue

        texture47_id = str(block.get("TEXTURE47_ID", "")).strip().lower()
        if texture47_id:
            texture47_atlas_ids.add(texture47_id)
            continue

        # Backward compatibility: legacy Texture47 blocks used string ATLAS_ID directly.
        atlas_id = str(block.get("ATLAS_ID", "")).strip().lower()
        if atlas_id and not isinstance(block.get("ATLAS_TEXTURE"), dict):
            texture47_atlas_ids.add(atlas_id)

    payload = {
        "blocks": blocks_payload,
        "seeds": load_seeds_payload(),
        "weather": load_weather_payload(),
        "texture47Configs": load_texture47_configs(PUBLIC_DIR, texture47_atlas_ids),
    }
    return JSONResponse(
        payload,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/store")
def get_store_catalog() -> JSONResponse:
    return JSONResponse(
        {"items": load_store_catalog()},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/tools/store/thumbnail")
async def upload_store_thumbnail(file: UploadFile = File(...)) -> dict[str, Any]:
    data = await file.read(3 * 1024 * 1024 + 1)
    if not data or len(data) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Store thumbnails must be non-empty and no larger than 3 MB.")

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        extension = "webp"
    else:
        raise HTTPException(status_code=400, detail="Store thumbnails must be PNG, JPEG, or WebP images.")

    thumbnail_directory = PUBLIC_DIR / "assets" / "store-thumbnails"
    thumbnail_directory.mkdir(parents=True, exist_ok=True)
    filename = f"{secrets.token_hex(16)}.{extension}"
    thumbnail_path = thumbnail_directory / filename
    try:
        thumbnail_path.write_bytes(data)
    except OSError as error:
        raise HTTPException(status_code=500, detail=f"Could not save store thumbnail: {error}") from error
    return {"ok": True, "thumbnailUrl": f"/assets/store-thumbnails/{filename}"}


@app.get("/api/tools/store")
def get_store_editor_catalog() -> dict[str, Any]:
    return {
        "items": load_store_catalog(),
        "blocks": load_blocks_payload(),
        "seeds": load_seeds_payload(),
    }


@app.put("/api/tools/store")
def save_store_catalog(payload: SaveStoreBody) -> dict[str, Any]:
    block_ids = set(BLOCKS_BY_ID)
    seed_payload = load_seeds_payload()
    seed_ids = {
        int(seed.get("ITEM_ID", seed.get("SEED_ID", -1)))
        for seed in seed_payload.get("seeds", [])
        if isinstance(seed, dict)
    }
    items: list[dict[str, Any]] = []
    seen_item_keys: set[tuple[str, int]] = set()
    seen_store_ids: set[str] = set()

    def item_definition(item_type: str, item_id: int) -> dict[str, Any] | None:
        if item_type == "block":
            return BLOCKS_BY_ID.get(item_id)
        return next(
            (
                seed for seed in seed_payload.get("seeds", [])
                if isinstance(seed, dict)
                and int(seed.get("ITEM_ID", seed.get("SEED_ID", -1))) == item_id
            ),
            None,
        )

    for entry in payload.items:
        if isinstance(entry, StoreBundleBody):
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", entry.bundleId):
                raise HTTPException(status_code=400, detail="Bundle IDs may only contain letters, numbers, underscores, and hyphens.")
            if entry.selectionCount is not None and entry.selectionCount > sum(
                content.chanceWeight > 0 for content in entry.items
            ):
                raise HTTPException(
                    status_code=400,
                    detail="A loot bundle needs at least as many selectable item types as its selection count.",
                )
            bundle_store_id = f"bundle:{entry.bundleId}"
            if bundle_store_id in seen_store_ids:
                raise HTTPException(status_code=400, detail="Bundle IDs must be unique.")
            seen_store_ids.add(bundle_store_id)
            bundle_items: list[dict[str, Any]] = []
            bundle_keys: set[tuple[str, int]] = set()
            for content in entry.items:
                item_type = content.itemType.strip().lower()
                if item_type not in {"block", "seed"}:
                    raise HTTPException(status_code=400, detail="Bundle contents must be blocks or seeds.")
                allowed_ids = block_ids if item_type == "block" else seed_ids
                if content.itemId not in allowed_ids:
                    raise HTTPException(status_code=400, detail=f"Unknown {item_type} item ID {content.itemId}.")
                key = (item_type, content.itemId)
                if key in bundle_keys:
                    raise HTTPException(status_code=400, detail="A bundle cannot list the same item more than once.")
                bundle_keys.add(key)
                definition = item_definition(item_type, content.itemId)
                bundle_items.append({
                    "itemType": item_type,
                    "itemId": content.itemId,
                    "count": content.count,
                    "chanceWeight": content.chanceWeight,
                    "name": str((definition or {}).get("NAME", f"{item_type.title()} {content.itemId}")),
                })
            saved_bundle = {
                "kind": "bundle",
                "bundleId": entry.bundleId,
                "storeId": bundle_store_id,
                "name": entry.name.strip() or "Bundle",
                "description": entry.description.strip(),
                "price": entry.price,
                "thumbnailUrl": validate_store_thumbnail_url(entry.thumbnailUrl),
                "items": bundle_items,
            }
            if entry.selectionCount is not None:
                saved_bundle["selectionCount"] = entry.selectionCount
            items.append(saved_bundle)
            continue

        item_type = entry.itemType.strip().lower()
        if item_type not in {"block", "seed"}:
            raise HTTPException(status_code=400, detail="Store items must be blocks or seeds.")
        allowed_ids = block_ids if item_type == "block" else seed_ids
        if entry.itemId not in allowed_ids:
            raise HTTPException(status_code=400, detail=f"Unknown {item_type} item ID {entry.itemId}.")
        key = (item_type, entry.itemId)
        if key in seen_item_keys:
            raise HTTPException(status_code=400, detail=f"{item_type.title()} {entry.itemId} is listed more than once.")
        seen_item_keys.add(key)
        store_id = f"{item_type}:{entry.itemId}"
        if store_id in seen_store_ids:
            raise HTTPException(status_code=400, detail="Store entry IDs must be unique.")
        seen_store_ids.add(store_id)
        definition = item_definition(item_type, entry.itemId)
        default_name = str((definition or {}).get("NAME", f"{item_type.title()} {entry.itemId}"))
        items.append({
            "kind": "item",
            "storeId": store_id,
            "itemType": item_type,
            "itemId": entry.itemId,
            "name": entry.name.strip() or default_name,
            "description": entry.description.strip(),
            "price": entry.price,
            "thumbnailUrl": validate_store_thumbnail_url(entry.thumbnailUrl),
        })

    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = STORE_PATH.with_name(f"{STORE_PATH.name}.{secrets.token_hex(8)}.tmp")
    try:
        temporary_path.write_text(
            json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary_path, STORE_PATH)
    except OSError as error:
        temporary_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Could not save the store catalog: {error}") from error
    return {"ok": True, "items": items}


@app.get("/api/news")
def current_news(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")

    auth_user = parse_token(authorization[7:])
    if not auth_user:
        raise HTTPException(status_code=401, detail="Invalid token")
    ensure_auth_profile_not_banned(auth_user)

    identity = get_token_profile(auth_user)
    if not identity:
        raise HTTPException(status_code=401, detail="Invalid profile")
    return {"news": get_unseen_news_for_client({
        "profile_type": identity[0],
        "profile_id": identity[1],
    })}


def get_public_cache_headers(safe_path: str) -> dict[str, str]:
    lower = safe_path.lower()

    # Keep HTML and bundle entrypoint fresh so deployments propagate quickly.
    if lower in {
        "index.html",
        "build/game.bundle.js",
        "assets/atlases/utility_atlas.png",
    }:
        return {"Cache-Control": "no-cache"}

    # Heavily cache static assets and JSON data consumed by the bundle.
    if lower.startswith("assets/") or lower.startswith("data/"):
        return {"Cache-Control": "public, max-age=31536000, immutable"}

    if lower.endswith((".png", ".svg", ".jpg", ".jpeg", ".webp", ".gif", ".json", ".css", ".js")):
        return {"Cache-Control": "public, max-age=31536000, immutable"}

    return {"Cache-Control": "no-cache"}


clients: dict[str, dict[str, Any]] = {}
SESSION_REPLACED_CLOSE_CODE = 4005
SESSION_TAKEOVER_MESSAGE = "you where logged in already somewhere else. Logging you in"
active_profile_sessions: dict[tuple[str, int], str] = {}
server_update_task: asyncio.Task[None] | None = None


def get_client_profile_identity(client: dict[str, Any]) -> tuple[str, int] | None:
    profile_type = client.get("profile_type")
    profile_id = client.get("profile_id")
    if (
        profile_type not in {"user", "guest", "sbox"}
        or not isinstance(profile_id, int)
        or isinstance(profile_id, bool)
        or profile_id <= 0
    ):
        return None
    return profile_type, profile_id


async def claim_profile_session(profile_identity: tuple[str, int], client_id: str) -> bool:
    for previous_identity, active_client_id in list(active_profile_sessions.items()):
        if active_client_id == client_id and previous_identity != profile_identity:
            del active_profile_sessions[previous_identity]

    active_profile_sessions[profile_identity] = client_id
    replaced_existing_client = False
    for existing_client in list(clients.values()):
        if active_profile_sessions.get(profile_identity) != client_id:
            return False
        if (
            existing_client.get("id") == client_id
            or get_client_profile_identity(existing_client) != profile_identity
        ):
            continue

        await leave_world(existing_client, world_cache)
        if active_profile_sessions.get(profile_identity) != client_id:
            return False
        await existing_client["ws"].close(
            code=SESSION_REPLACED_CLOSE_CODE,
            reason="Logged in on another client",
        )
        replaced_existing_client = True
    return replaced_existing_client


def release_profile_session(profile_identity: tuple[str, int], client_id: str) -> None:
    if active_profile_sessions.get(profile_identity) == client_id:
        del active_profile_sessions[profile_identity]


async def authenticate_websocket_profile(
    websocket: WebSocket,
    token: str,
) -> tuple[dict[str, Any], tuple[str, int], dict[str, Any]] | None:
    auth_user = parse_token(token)
    if not auth_user:
        await ws_send(websocket, {"type": "error", "message": "Authentication required"})
        return None

    profile_identity = get_token_profile(auth_user)
    if not profile_identity:
        await ws_send(websocket, {"type": "error", "message": "Invalid profile"})
        return None

    profile_access = get_profile_access(*profile_identity)
    if not profile_access:
        await ws_send(websocket, {"type": "error", "message": "Invalid profile"})
        return None
    if profile_access["is_banned"]:
        await ws_send(websocket, {"type": "error", "message": "This account is banned"})
        return None
    return auth_user, profile_identity, profile_access


def get_unseen_news_for_client(client: dict[str, Any]) -> dict[str, Any] | None:
    try:
        with NEWS_PATH.open("r", encoding="utf-8") as handle:
            news_document = json.load(handle)
        active_id = str(news_document.get("activeId", ""))
        active_page = next(
            (page for page in news_document.get("pages", []) if isinstance(page, dict) and str(page.get("id")) == active_id),
            None,
        )
        if not active_page:
            return None

        try:
            active_revision = max(1, int(news_document.get("activeRevision", 1) or 1))
        except Exception:
            active_revision = 1
        revision = f"{active_id}:{active_revision}:{int(active_page.get('revision', 1) or 1)}"
        profile_type = str(client.get("profile_type") or "")
        profile_id = int(client.get("profile_id") or 0)
        if profile_type not in {"user", "guest", "sbox"} or profile_id <= 0:
            user_id = int(client.get("user_id") or 0)
            guest_profile_id = int(client.get("guest_profile_id") or 0)
            sbox_profile_id = int(client.get("sbox_profile_id") or 0)
            if user_id > 0:
                profile_type, profile_id = "user", user_id
            elif sbox_profile_id > 0:
                profile_type, profile_id = "sbox", sbox_profile_id
            else:
                profile_type, profile_id = "guest", guest_profile_id
        if get_news_seen_revision(profile_type, profile_id) == revision:
            return None

        news_payload = dict(active_page)
        news_payload["revision"] = revision
        set_news_seen_revision(profile_type, profile_id, revision)
        return news_payload
    except Exception:
        return None


def get_current_news() -> dict[str, Any] | None:
    try:
        with NEWS_PATH.open("r", encoding="utf-8") as handle:
            news_document = json.load(handle)
        active_id = str(news_document.get("activeId", ""))
        active_page = next(
            (
                page
                for page in news_document.get("pages", [])
                if isinstance(page, dict) and str(page.get("id")) == active_id
            ),
            None,
        )
        return dict(active_page) if active_page else None
    except Exception:
        return None


async def _broadcast_to_all_clients(payload: dict[str, Any]) -> None:
    for client in list(clients.values()):
        try:
            await ws_send(client["ws"], payload)
        except Exception:
            pass


async def _run_server_update(countdown: int) -> None:
    for remaining in range(countdown, 0, -1):
        await _broadcast_to_all_clients(
            {
                "type": "server_update",
                "countdown": remaining,
                "message": f"Game is updating in {remaining} second{'s' if remaining != 1 else ''}.",
            }
        )
        await asyncio.sleep(1)

    await _broadcast_to_all_clients(
        {
            "type": "server_update",
            "countdown": 0,
            "message": "Game is updating now. You will be disconnected.",
        }
    )

    for world in list(world_cache.values()):
        await asyncio.to_thread(save_world, world)

    for client in list(clients.values()):
        try:
            await client["ws"].close()
        except Exception:
            pass

    # Rebuild the client bundle so /update actually deploys code changes, matching start.bat's flow.
    build_script = BASE_DIR / "scripts" / "build_bundle.py"
    if build_script.is_file():
        try:
            await asyncio.to_thread(
                subprocess.run,
                [sys.executable, str(build_script)],
                cwd=BASE_DIR,
                env=os.environ.copy(),
                check=True,
            )
        except Exception as exc:
            print(f"[update] bundle build failed, restarting with existing bundle: {exc}", flush=True)

    # Detach the child from this process's console so it doesn't compete for stdio/input
    # with the launcher window, and keep logging to the same log file the launcher redirects to.
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    log_path = BASE_DIR / "server.log"
    with log_path.open("a", encoding="utf-8") as log_file:
        subprocess.Popen(
            [sys.executable, str(BASE_DIR / "app.py")],
            cwd=BASE_DIR,
            env=os.environ.copy(),
            creationflags=creationflags,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=log_file,
            close_fds=True,
        )
    os._exit(0)


async def schedule_server_update(countdown: int) -> None:
    global server_update_task
    if server_update_task is not None and not server_update_task.done():
        return
    server_update_task = asyncio.create_task(_run_server_update(countdown))


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:  # pyright: ignore[reportGeneralTypeIssues]
    global random  # ensure module-level random is used throughout handler
    await websocket.accept()

    client_id = secrets.token_hex(8)
    client = {
        "id": client_id,
        "user_id": None,
        "guest_profile_id": None,
        "sbox_profile_id": None,
        "profile_type": None,
        "profile_id": None,
        "username": None,
        "world_name": None,
        "ws": websocket,
    }
    clients[client_id] = client

    await ws_send(websocket, {"type": "connected", "id": client_id})

    try:
        while True:
            text = await websocket.receive_text()
            try:
                msg = json.loads(text)
            except Exception:
                continue

            current_profile_identity = get_client_profile_identity(client)
            if (
                current_profile_identity is not None
                and active_profile_sessions.get(current_profile_identity) != client_id
            ):
                break

            msg_type = msg.get("type")

            if msg_type == "ping":
                await ws_send(
                    websocket,
                    {
                        "type": "pong",
                        "clientSentAt": msg.get("clientSentAt"),
                    },
                )
                continue

            if msg_type == "claim_session":
                authenticated_profile = await authenticate_websocket_profile(
                    websocket,
                    str(msg.get("token", "")),
                )
                if authenticated_profile is None:
                    continue

                auth_user, profile_identity, _ = authenticated_profile
                await leave_world(client, world_cache)
                client["profile_type"], client["profile_id"] = profile_identity
                client["username"] = str(auth_user.get("username", "player"))
                client["user_id"] = profile_identity[1] if profile_identity[0] == "user" else None
                client["guest_profile_id"] = profile_identity[1] if profile_identity[0] == "guest" else None
                client["sbox_profile_id"] = profile_identity[1] if profile_identity[0] == "sbox" else None

                replaced_existing_client = await claim_profile_session(profile_identity, client_id)
                if active_profile_sessions.get(profile_identity) != client_id:
                    break
                if replaced_existing_client:
                    await ws_send(
                        websocket,
                        {
                            "type": "system_message",
                            "message": SESSION_TAKEOVER_MESSAGE,
                        },
                    )
                await ws_send(websocket, {"type": "session_claimed"})
                continue

            if msg_type == "join_world":
                authenticated_profile = await authenticate_websocket_profile(
                    websocket,
                    str(msg.get("token", "")),
                )
                if authenticated_profile is None:
                    continue
                auth_user, profile_identity, profile_access = authenticated_profile

                world = get_world(str(msg.get("world", "start")))
                arrival_door_id = msg.get("arrivalDoorId", "")
                if not isinstance(arrival_door_id, str):
                    await ws_send(websocket, {"type": "error", "message": "Invalid destination door ID."})
                    continue
                arrival_door_id = arrival_door_id.strip()[:32]
                arrival_position = get_door_arrival_position(world, arrival_door_id)
                if arrival_position is None:
                    await ws_send(websocket, {"type": "error", "message": "The destination door could not be found."})
                    continue
                client["profile_type"], client["profile_id"] = profile_identity
                replaced_existing_client = await claim_profile_session(profile_identity, client_id)
                if active_profile_sessions.get(profile_identity) != client_id:
                    break
                await leave_world(client, world_cache)
                if active_profile_sessions.get(profile_identity) != client_id:
                    break

                if synchronize_world_lock_block(world):
                    lock = world.get("world_lock")
                    lock_x = int(lock["x"])
                    lock_y = int(lock["y"])
                    lock_index = lock_y * world["width"] + lock_x
                    await schedule_world_save(world["name"])
                    for update in update_world_player_roles(world):
                        await broadcast_to_world(world, update)
                    await broadcast_to_world(
                        world,
                        {
                            "type": "tile_updated",
                            "x": lock_x,
                            "y": lock_y,
                            "tile": world["foreground"][lock_index],
                            "foreground": world["foreground"][lock_index],
                            "background": world["background"][lock_index],
                        },
                    )
                client["username"] = str(auth_user.get("username", "player"))
                client["user_id"] = profile_identity[1] if profile_identity[0] == "user" else None
                client["guest_profile_id"] = profile_identity[1] if profile_identity[0] == "guest" else None
                client["sbox_profile_id"] = profile_identity[1] if profile_identity[0] == "sbox" else None
                client["world_name"] = world["name"]
                news_payload = get_unseen_news_for_client(client)
                spawn_x, spawn_y = arrival_position

                reconnect_x = msg.get("reconnectX")
                reconnect_y = msg.get("reconnectY")
                reconnect_x_value = None
                reconnect_y_value = None
                try:
                    reconnect_x_value = float(reconnect_x)
                    reconnect_y_value = float(reconnect_y)
                except Exception:
                    reconnect_x_value = None
                    reconnect_y_value = None

                if reconnect_x_value is not None and reconnect_y_value is not None:
                    spawn_x = max(0.0, min(float(world["width"] - 1), reconnect_x_value))
                    spawn_y = max(0.0, min(float(world["height"] - 1), reconnect_y_value))

                persisted_gems = 0
                persisted_inventory: dict[str, int] = {}
                persisted_slots = 20
                if isinstance(client.get("user_id"), int) and int(client.get("user_id", 0)) > 0:
                    persisted_gems = await asyncio.to_thread(get_user_gems, int(client["user_id"]))
                    persisted_inventory = await asyncio.to_thread(get_user_inventory, int(client["user_id"]))
                    persisted_slots = await asyncio.to_thread(get_user_inventory_slots, int(client["user_id"]))
                elif isinstance(client.get("guest_profile_id"), int) and int(client.get("guest_profile_id", 0)) > 0:
                    persisted_gems = await asyncio.to_thread(get_guest_profile_gems, int(client["guest_profile_id"]))
                    persisted_inventory = await asyncio.to_thread(
                        get_guest_profile_inventory, int(client["guest_profile_id"])
                    )
                    # also load slot limit using helper
                    persisted_slots = await asyncio.to_thread(
                        get_guest_profile_inventory_slots, int(client["guest_profile_id"]))
                elif isinstance(client.get("sbox_profile_id"), int) and int(client.get("sbox_profile_id", 0)) > 0:
                    persisted_gems = await asyncio.to_thread(get_sbox_profile_gems, int(client["sbox_profile_id"]))
                    persisted_inventory = await asyncio.to_thread(
                        get_sbox_profile_inventory, int(client["sbox_profile_id"])
                    )
                    persisted_slots = await asyncio.to_thread(
                        get_sbox_profile_inventory_slots, int(client["sbox_profile_id"])
                    )

                if active_profile_sessions.get(profile_identity) != client_id:
                    break

                # add player to world state
                world["players"][client_id] = {
                    "id": client_id,
                    "username": client["username"],
                    "permission_level": profile_access["permission_level"],
                    "name_color": profile_access["name_color"],
                    "profile_name_color": profile_access["name_color"],
                    "skin_color": profile_access["skin_color"],
                    "profile_skin_color": profile_access["skin_color"],
                    "profile_key": world_profile_key(profile_identity[0], profile_identity[1]),
                    "x": spawn_x,
                    "y": spawn_y,
                    "facing_x": 1,
                    "gems": int(persisted_gems),
                    "inventory": normalize_inventory(persisted_inventory),
                    "inventory_slots": int(persisted_slots),
                    "fly_enabled": False,
                    "noclip_enabled": False,
                    "world_bypass": False,
                    "ws": websocket,
                }
                initialize_player_health(world["players"][client_id], time.monotonic())
                update_world_player_roles(world)

                # notify other clients already in the world that a new player has joined
                await broadcast_to_world(
                    world,
                    {
                        "type": "player_joined",
                        "player": {
                            "id": client_id,
                            "username": client["username"],
                            "nameColor": world["players"][client_id]["name_color"],
                            "skinColor": world["players"][client_id]["skin_color"],
                            "permissionLevel": profile_access["permission_level"],
                            "worldRole": world["players"][client_id]["world_role"],
                            "x": spawn_x,
                            "y": spawn_y,
                        },
                    },
                    except_client_id=client_id,
                )

                # send snapshot to joining client
                await ws_send(
                    websocket,
                    {
                        "type": "world_snapshot",
                        "serverTimeMs": int(time.time() * 1000),
                        "world": {
                            "name": world["name"],
                            "width": world["width"],
                            "height": world["height"],
                            "foreground": world["foreground"],
                            "background": world["background"],
                            "door": sanitize_door(world.get("door"), world["width"], world["height"]),
                            "doorConfigs": serialize_door_configs(world),
                            "tiles": world["foreground"],
                            "weather": int(world.get("weather", 1)),
                            "bio": str(world.get("bio", "")),
                            "createdAt": int(world.get("created_at", 0)),
                            "worldLock": serialize_world_lock(world),
                            "players": [
                                {
                                    "id": p["id"],
                                    "username": p["username"],
                                    "nameColor": p.get("name_color", "#FFFFFF"),
                                    "skinColor": p.get("skin_color", DEFAULT_SKIN_COLOR),
                                    "permissionLevel": p.get("permission_level", "Player"),
                                    "worldRole": p.get("world_role", "player"),
                                    "x": p["x"],
                                    "y": p["y"],
                                }
                                for p in world["players"].values()
                            ],
                            "tileDamage": serialize_tile_damage(world),
                            "gemDrops": serialize_gem_drops(world),
                            "seedDrops": serialize_seed_drops(world),
                            "plantedTrees": serialize_planted_trees(world),
                            "pinatas": serialize_pinatas(world),
                        },
                        "selfId": client_id,
                        "gems": int(world["players"][client_id].get("gems", 0)),
                        "inventory": inventory_to_client_payload(world["players"][client_id].get("inventory", {})),
                        "inventorySlots": int(world["players"][client_id].get("inventory_slots", persisted_slots)),
                        "health": world["players"][client_id]["health"],
                        "maxHealth": PLAYER_MAX_HEALTH,
                        "store": load_store_catalog(),
                        "news": news_payload,
                    },
                )
                if replaced_existing_client:
                    await ws_send(
                        websocket,
                        {
                            "type": "system_message",
                            "message": SESSION_TAKEOVER_MESSAGE,
                        },
                    )
                continue

            if msg_type == "set_inventory_slots":
                # client requesting to change their personal inventory limit
                slots = msg.get("slots")
                try:
                    slots = max(1, int(slots))
                except Exception:
                    continue
                # update persisted value for authenticated user or guest
                if isinstance(client.get("user_id"), int) and client.get("user_id", 0) > 0:
                    await asyncio.to_thread(set_user_inventory_slots, int(client["user_id"]), slots)
                elif isinstance(client.get("guest_profile_id"), int) and client.get("guest_profile_id", 0) > 0:
                    await asyncio.to_thread(
                        set_guest_profile_inventory_slots,
                        int(client["guest_profile_id"]),
                        slots,
                    )
                elif isinstance(client.get("sbox_profile_id"), int) and client.get("sbox_profile_id", 0) > 0:
                    await asyncio.to_thread(
                        set_sbox_profile_inventory_slots,
                        int(client["sbox_profile_id"]),
                        slots,
                    )
                # also update our in‑memory player state if inside a world
                if client_id and world_cache and client_id in world_cache[client.get("world_name", "")]["players"]:
                    world_cache[client.get("world_name")]["players"][client_id]["inventory_slots"] = slots
                # tell the client their new limit
                await ws_send(websocket, {"type": "inventory_slots", "inventorySlots": slots})
                continue

            if msg_type == "get_store_catalog":
                await ws_send(
                    websocket,
                    {
                        "type": "store_catalog_update",
                        "store": load_store_catalog(),
                    },
                )
                continue

            if msg_type == "buy_store_item":
                player = world_cache.get(str(client.get("world_name") or ""), {}).get("players", {}).get(client_id)
                if not isinstance(player, dict):
                    await ws_send(websocket, {
                        "type": "store_purchase_result",
                        "ok": False,
                        "message": "Join a world before purchasing store items.",
                    })
                    continue

                requested_store_id = msg.get("storeId")
                store_entry = None
                if isinstance(requested_store_id, str):
                    store_entry = next(
                        (
                            entry for entry in load_store_catalog()
                            if store_entry_id(entry) == requested_store_id
                        ),
                        None,
                    )
                else:
                    raw_item_id = msg.get("itemId")
                    item_type = str(msg.get("itemType") or "").strip().lower()
                    if (
                        item_type in {"block", "seed"}
                        and isinstance(raw_item_id, int)
                        and not isinstance(raw_item_id, bool)
                        and raw_item_id >= 0
                    ):
                        store_entry = next(
                            (
                                entry for entry in load_store_catalog()
                                if entry.get("itemType") == item_type
                                and entry.get("itemId") == raw_item_id
                            ),
                            None,
                        )
                if store_entry is None:
                    await ws_send(websocket, {
                        "type": "store_purchase_result",
                        "ok": False,
                        "message": "That store entry is invalid or no longer available.",
                    })
                    continue

                profile_identity = get_client_profile_identity(client)
                if profile_identity is None:
                    await ws_send(websocket, {
                        "type": "store_purchase_result",
                        "ok": False,
                        "message": "Your profile could not be verified.",
                    })
                    continue

                try:
                    if store_entry.get("kind") == "bundle":
                        selected_bundle_contents = select_store_bundle_contents(store_entry)
                        bundle_contents = [
                            (
                                str(content.get("itemType") or ""),
                                int(content.get("itemId", -1)),
                                int(content.get("count", 0)),
                            )
                            for content in selected_bundle_contents
                        ]
                    else:
                        selected_bundle_contents = [{
                            "itemType": str(store_entry.get("itemType") or ""),
                            "itemId": int(store_entry.get("itemId", -1)),
                            "count": 1,
                            "name": str(store_entry.get("name") or ""),
                        }]
                        bundle_contents = [(
                            selected_bundle_contents[0]["itemType"],
                            selected_bundle_contents[0]["itemId"],
                            selected_bundle_contents[0]["count"],
                        )]
                    gems, inventory = await asyncio.to_thread(
                        purchase_profile_store_items,
                        profile_identity[0],
                        profile_identity[1],
                        bundle_contents,
                        int(store_entry["price"]),
                    )
                except (LookupError, ValueError, TypeError, OverflowError) as error:
                    await ws_send(websocket, {
                        "type": "store_purchase_result",
                        "ok": False,
                        "message": str(error),
                    })
                    continue

                player["gems"] = gems
                player["inventory"] = inventory
                await ws_send(websocket, {
                    "type": "store_purchase_result",
                    "ok": True,
                    "storeId": store_entry_id(store_entry),
                    "name": str(store_entry.get("name") or ""),
                    "isLootBundle": (
                        store_entry.get("kind") == "bundle"
                        and store_entry.get("selectionCount") is not None
                    ),
                    "contents": [
                        {
                            "itemType": str(content.get("itemType") or ""),
                            "itemId": int(content.get("itemId", -1)),
                            "count": int(content.get("count", 0)),
                            "name": str(content.get("name") or ""),
                        }
                        for content in selected_bundle_contents
                    ],
                })
                await ws_send(websocket, {"type": "gems_update", "gems": gems})
                await ws_send(websocket, {
                    "type": "inventory_update",
                    "inventory": inventory_to_client_payload(inventory),
                })
                continue

            if msg_type == "set_skin_color":
                skin_color = msg.get("skinColor")
                if not isinstance(skin_color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", skin_color):
                    await ws_send(websocket, {
                        "type": "error",
                        "message": "Skin color must be a six-digit hex color",
                    })
                    continue

                profile_type = client.get("profile_type")
                profile_id = client.get("profile_id")
                if profile_type not in {"user", "guest", "sbox"} or not isinstance(profile_id, int) or profile_id <= 0:
                    await ws_send(websocket, {"type": "error", "message": "Join a world before changing skin color"})
                    continue

                world_name = client.get("world_name")
                world = world_cache.get(str(world_name or ""))
                player = world.get("players", {}).get(client_id) if world else None
                if not isinstance(player, dict):
                    await ws_send(websocket, {"type": "error", "message": "Join a world before changing skin color"})
                    continue

                try:
                    normalized_skin_color = await asyncio.to_thread(
                        set_profile_skin_color,
                        profile_type,
                        profile_id,
                        skin_color,
                    )
                except ValueError as error:
                    await ws_send(websocket, {"type": "error", "message": str(error)})
                    continue

                player["skin_color"] = normalized_skin_color
                player["profile_skin_color"] = normalized_skin_color
                for profile_update in update_world_player_roles(world):
                    await broadcast_to_world(world, profile_update)
                continue

            if msg_type == "leave_world":
                await leave_world(client, world_cache)
                continue

            world_name = client.get("world_name")
            if not world_name:
                continue

            world = world_cache.get(world_name)
            if not world:
                continue

            if msg_type == "world_lock_place":
                player = world["players"].get(client_id)
                if not isinstance(player, dict):
                    continue
                if isinstance(world.get("world_lock"), dict):
                    await ws_send(websocket, {"type": "system_message", "message": "This world already has a World Lock."})
                    continue

                try:
                    lock_x = int(msg.get("x"))
                    lock_y = int(msg.get("y"))
                except (TypeError, ValueError):
                    await ws_send(websocket, {"type": "system_message", "message": "Choose a valid tile for the World Lock."})
                    continue
                if lock_x < 0 or lock_x >= world["width"] or lock_y < 0 or lock_y >= world["height"]:
                    continue

                if not claim_world_lock_block(world, lock_x, lock_y, player):
                    message = (
                        "This world already has a World Lock."
                        if get_world_lock_block_ids()
                        else "World Lock block type is not configured."
                    )
                    await ws_send(websocket, {"type": "system_message", "message": message})
                    continue
                for cleared in clear_tile_damage(world, lock_x, lock_y, None):
                    await broadcast_to_world(
                        world,
                        {
                            "type": "tile_damage_clear",
                            "x": int(cleared["x"]),
                            "y": int(cleared["y"]),
                            "layer": str(cleared["layer"]),
                        },
                    )
                profile_updates = update_world_player_roles(world)
                await schedule_world_save(world["name"])
                lock_index = lock_y * world["width"] + lock_x
                await broadcast_to_world(
                    world,
                    {
                        "type": "tile_updated",
                        "x": lock_x,
                        "y": lock_y,
                        "tile": world["foreground"][lock_index],
                        "foreground": world["foreground"][lock_index],
                        "background": world["background"][lock_index],
                    },
                )
                await broadcast_to_world(world, {
                    "type": "world_lock_updated",
                    "worldLock": serialize_world_lock(world),
                })
                for update in profile_updates:
                    await broadcast_to_world(world, update)
                continue

            if msg_type == "world_lock_update":
                player = world["players"].get(client_id)
                lock = world.get("world_lock")
                if not isinstance(player, dict) or not isinstance(lock, dict):
                    continue
                if not can_manage_world_lock(world, player):
                    await ws_send(websocket, {"type": "system_message", "message": "Only the World Lock owner can change its settings."})
                    continue

                target_id = str(msg.get("grantPlayerId") or "").strip()
                remove_admin_key = str(msg.get("removeAdminKey") or "").strip()
                if target_id and remove_admin_key:
                    await ws_send(websocket, {"type": "system_message", "message": "Choose either grant or remove World Lock access."})
                    continue

                target = None
                target_key = ""
                if target_id:
                    target = world["players"].get(target_id)
                    if not isinstance(target, dict):
                        await ws_send(websocket, {"type": "system_message", "message": "That player is no longer in this world."})
                        continue
                    target_key = str(target.get("profile_key") or "")
                    if not target_key or target_key == lock.get("owner_key"):
                        await ws_send(websocket, {"type": "system_message", "message": "That player already has World Lock access."})
                        continue

                admins = lock.get("admins")
                if not isinstance(admins, list):
                    admins = []
                if remove_admin_key and (
                    remove_admin_key == str(lock.get("owner_key") or "")
                    or not any(
                        isinstance(admin, dict)
                        and str(admin.get("profile_key") or "") == remove_admin_key
                        for admin in admins
                    )
                ):
                    await ws_send(websocket, {"type": "system_message", "message": "That World Lock admin was not found."})
                    continue

                if "publicAccess" in msg:
                    if not isinstance(msg["publicAccess"], bool):
                        await ws_send(websocket, {"type": "system_message", "message": "Invalid public access setting."})
                        continue
                    lock["public_access"] = msg["publicAccess"]

                if target is not None:
                    if not any(
                        isinstance(admin, dict) and admin.get("profile_key") == target_key
                        for admin in admins
                    ):
                        admins.append({
                            "profile_key": target_key,
                            "username": str(target.get("username") or "Player"),
                        })
                    lock["admins"] = admins

                if remove_admin_key:
                    lock["admins"] = [
                        admin
                        for admin in admins
                        if not (
                            isinstance(admin, dict)
                            and str(admin.get("profile_key") or "") == remove_admin_key
                        )
                    ]

                profile_updates = update_world_player_roles(world)
                await schedule_world_save(world["name"])
                await broadcast_to_world(world, {
                    "type": "world_lock_updated",
                    "worldLock": serialize_world_lock(world),
                })
                for update in profile_updates:
                    await broadcast_to_world(world, update)
                continue

            if msg_type == "door_config_update":
                player = world["players"].get(client_id)
                if not isinstance(player, dict):
                    continue
                if not can_edit_door_settings(world, player):
                    await deny_world_edit(
                        websocket,
                        player,
                        (
                            "Place a World Lock before assigning door settings."
                            if not isinstance(world.get("world_lock"), dict)
                            else "Only the world owner or admins can edit doors unless public access is enabled."
                        ),
                    )
                    continue

                try:
                    door_x = int(msg.get("x"))
                    door_y = int(msg.get("y"))
                except (TypeError, ValueError):
                    await ws_send(websocket, {"type": "system_message", "message": "Choose a valid door tile."})
                    continue
                if not (0 <= door_x < world["width"] and 0 <= door_y < world["height"]):
                    continue

                refresh_block_definitions_if_changed()
                door_index = door_y * world["width"] + door_x
                block_type = get_door_block_type(int(world["foreground"][door_index]))
                configs = get_world_door_configs(world)
                if block_type == "DOOR_ENTERABLE":
                    raw_door_id = msg.get("doorId", "")
                    raw_label = msg.get("label", configs.get(door_index, {}).get("label", ""))
                    raw_target_world = msg.get("targetWorld", "")
                    raw_target_door_id = msg.get("targetDoorId", "")
                    if not all(
                        isinstance(value, str)
                        for value in (raw_door_id, raw_label, raw_target_world, raw_target_door_id)
                    ):
                        await ws_send(websocket, {"type": "system_message", "message": "Door label, IDs, and destination must be text."})
                        continue
                    door_id = raw_door_id.strip()
                    label = raw_label.strip()
                    target_world_input = raw_target_world.strip()
                    target_door_id = raw_target_door_id.strip()
                    if len(door_id) > 32 or len(target_door_id) > 32 or len(target_world_input) > 24 or len(label) > 48:
                        await ws_send(websocket, {"type": "system_message", "message": "Door IDs are limited to 32 characters, labels to 48, and world names to 24."})
                        continue
                    target_world = normalize_name(target_world_input) if target_world_input else ""
                    if target_world_input and not target_world:
                        await ws_send(websocket, {"type": "system_message", "message": "Enter a valid destination world name."})
                        continue
                    config = {
                        "door_id": door_id,
                        "label": label,
                        "target_world": target_world,
                        "target_door_id": target_door_id,
                        "walkable": False,
                    }
                elif block_type == "DOOR_WALKABLE":
                    if not isinstance(msg.get("walkable"), bool):
                        await ws_send(websocket, {"type": "system_message", "message": "Choose whether this door should allow passage."})
                        continue
                    config = {
                        "door_id": "",
                        "label": "",
                        "target_world": "",
                        "target_door_id": "",
                        "walkable": msg["walkable"],
                    }
                else:
                    await ws_send(websocket, {"type": "system_message", "message": "That tile does not have door settings."})
                    continue

                configs[door_index] = config
                await schedule_world_save(world["name"])
                await broadcast_to_world(
                    world,
                    {
                        "type": "door_config_updated",
                        "x": door_x,
                        "y": door_y,
                        "config": serialize_door_config(config),
                        "playerId": client_id,
                    },
                )
                continue

            if msg_type == "respawn":
                did_respawn = await respawn_player_to_door(
                    world=world,
                    player_id=client_id,
                    get_spawn_from_door=get_spawn_from_door,
                    broadcast_to_world=broadcast_to_world,
                    announce_death=True,
                )
                if not did_respawn:
                    continue
                player = world["players"].get(client_id)
                if player is not None:
                    initialize_player_health(player, time.monotonic())
                    await ws_send(
                        websocket,
                        {
                            "type": "player_health",
                            "health": PLAYER_MAX_HEALTH,
                            "maxHealth": PLAYER_MAX_HEALTH,
                        },
                    )
                continue

            if msg_type == "player_move":
                player = world["players"].get(client_id)
                if not player:
                    continue

                try:
                    x = float(msg.get("x", 0))
                    y = float(msg.get("y", 0))
                except Exception:
                    continue

                x = max(0, min(world["width"] - 1, x))
                y = max(0, min(world["height"] - 1, y))

                previous_x = float(player["x"])
                previous_y = float(player["y"])

                entered_walkable_door = get_entered_walkable_door_tile(
                    world,
                    previous_x,
                    previous_y,
                    x,
                    y,
                )

                horizontal_delta = x - previous_x
                if horizontal_delta > 0.001:
                    player["facing_x"] = 1
                elif horizontal_delta < -0.001:
                    player["facing_x"] = -1

                player["x"] = x
                player["y"] = y

                await broadcast_to_world(
                    world,
                    {"type": "player_moved", "id": client_id, "x": x, "y": y},
                    except_client_id=client_id,
                )
                if entered_walkable_door is not None:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "door_walked",
                            "id": client_id,
                            "x": entered_walkable_door[0],
                            "y": entered_walkable_door[1],
                        },
                    )

                now_monotonic = time.monotonic()
                health_changed = regenerate_player_health(player, now_monotonic)
                player_died = False
                hazard_triggered = False
                hazard_contact = find_player_hazard_contact(
                    world,
                    BLOCKS_BY_ID,
                    previous_x,
                    previous_y,
                    x,
                    y,
                    can_pass_world_doors=can_manage_world_lock(world, player),
                    noclip_enabled=bool(player.get("noclip_enabled", False)),
                )
                if (
                    hazard_contact is not None
                    and hazard_contact.block_type in {"DEATH", "HURT", "BURN"}
                    and hazard_contact.damage > 0
                ):
                    if apply_player_hazard_damage(
                        player,
                        hazard_contact.damage,
                        now_monotonic,
                    ):
                        health_changed = True
                        hazard_triggered = True
                        player_died = float(player.get("health", PLAYER_MAX_HEALTH)) <= 0

                if hazard_contact is not None and (
                    hazard_contact.velocity_x != 0 or hazard_contact.velocity_y != 0
                ):
                    if should_trigger_player_bounce(player, now_monotonic):
                        await ws_send(
                            websocket,
                            {
                                "type": "player_bounce",
                                "blockType": hazard_contact.block_type,
                                "velocityX": hazard_contact.velocity_x,
                                "velocityY": hazard_contact.velocity_y,
                            },
                        )
                        hazard_triggered = True

                if hazard_triggered and hazard_contact is not None:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "block_triggered",
                            "blockType": hazard_contact.block_type,
                            "soundType": hazard_contact.sound_type,
                            "x": hazard_contact.tile_x,
                            "y": hazard_contact.tile_y,
                        },
                    )

                if health_changed:
                    await ws_send(
                        websocket,
                        {
                            "type": "player_health",
                            "health": round(float(player.get("health", PLAYER_MAX_HEALTH)), 2),
                            "maxHealth": PLAYER_MAX_HEALTH,
                        },
                    )

                if float(player.get("health", PLAYER_MAX_HEALTH)) <= 0:
                    if player_died:
                        await broadcast_to_world(
                            world,
                            {
                                "type": "player_died",
                                "id": client_id,
                                "x": float(player.get("x", x)),
                                "y": float(player.get("y", y)),
                            },
                        )
                    did_respawn = await respawn_player_to_door(
                        world=world,
                        player_id=client_id,
                        get_spawn_from_door=get_spawn_from_door,
                        broadcast_to_world=broadcast_to_world,
                    )
                    if did_respawn:
                        initialize_player_health(player, time.monotonic())
                        await ws_send(
                            websocket,
                            {
                                "type": "player_health",
                                "health": PLAYER_MAX_HEALTH,
                                "maxHealth": PLAYER_MAX_HEALTH,
                            },
                        )
                    continue

                collected_ids, collected_total = collect_gems_for_player(world, player)
                if collected_total > 0:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "gem_collected",
                            "collectorId": client_id,
                            "x": int(float(player.get("x", x)) + PLAYER_COLLIDER_WIDTH / 2),
                            "y": int(float(player.get("y", y)) + PLAYER_COLLIDER_HEIGHT / 2),
                        },
                    )
                    player["gems"] = int(player.get("gems", 0)) + collected_total
                    if isinstance(client.get("user_id"), int) and int(client.get("user_id", 0)) > 0:
                        await asyncio.to_thread(set_user_gems, int(client["user_id"]), int(player["gems"]))
                    elif isinstance(client.get("guest_profile_id"), int) and int(client.get("guest_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_guest_profile_gems, int(client["guest_profile_id"]), int(player["gems"]))
                    elif isinstance(client.get("sbox_profile_id"), int) and int(client.get("sbox_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_sbox_profile_gems, int(client["sbox_profile_id"]), int(player["gems"]))
                    await schedule_world_save(world["name"])

                    await ws_send(
                        websocket,
                        {
                            "type": "gem_count",
                            "gems": int(player["gems"]),
                            "delta": int(collected_total),
                        },
                    )

                    if collected_ids:
                        await broadcast_to_world(
                            world,
                            {
                                "type": "gem_drop_remove_batch",
                                "ids": collected_ids,
                                "collectorId": client_id,
                            },
                        )

                # compute current inventory for capacity check
                current_inventory = normalize_inventory(player.get("inventory", {}))
                slots_limit = int(player.get("inventory_slots", 0)) or None
                collected_item_drop_ids, collected_items, overflow = collect_item_drops_for_player(
                    world,
                    player,
                    slots_limit,
                    current_inventory,
                )
                if overflow:
                    # notify the player that their inventory is full, but avoid spamming the client repeatedly
                    now = time.time()
                    last_alert = float(player.get("_last_inventory_full_alert", 0))
                    if now - last_alert > 1.0:
                        player["_last_inventory_full_alert"] = now
                        await ws_send(websocket, {"type": "system_message", "message": "Inventory full"})
                if collected_item_drop_ids:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "item_collected",
                            "collectorId": client_id,
                            "x": int(float(player.get("x", x)) + PLAYER_COLLIDER_WIDTH / 2),
                            "y": int(float(player.get("y", y)) + PLAYER_COLLIDER_HEIGHT / 2),
                        },
                    )
                    await schedule_world_save(world["name"])
                    item_counts: dict[tuple[str, int], int] = {}
                    for entry in collected_items:
                        try:
                            item_type = str(entry.get("itemType", "seed")).strip().lower()
                            item_id = int(entry.get("itemId", -1))
                        except Exception:
                            continue

                        item_type = normalize_item_type(item_type)
                        if item_id < 0:
                            continue

                        key = (item_type, item_id)
                        item_counts[key] = item_counts.get(key, 0) + 1

                    inventory = normalize_inventory(player.get("inventory", {}))
                    for (item_type, item_id), count in item_counts.items():
                        if item_id < 0 or count <= 0:
                            continue
                        inventory_key = make_inventory_key(item_type, item_id)
                        inventory[inventory_key] = int(inventory.get(inventory_key, 0)) + int(count)
                    player["inventory"] = inventory

                    if isinstance(client.get("user_id"), int) and int(client.get("user_id", 0)) > 0:
                        await asyncio.to_thread(set_user_inventory, int(client["user_id"]), inventory)
                    elif isinstance(client.get("guest_profile_id"), int) and int(client.get("guest_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_guest_profile_inventory, int(client["guest_profile_id"]), inventory)
                    elif isinstance(client.get("sbox_profile_id"), int) and int(client.get("sbox_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_sbox_profile_inventory, int(client["sbox_profile_id"]), inventory)

                    if collected_item_drop_ids:
                        await broadcast_to_world(
                            world,
                            {
                                "type": "seed_drop_remove_batch",
                                "ids": collected_item_drop_ids,
                                "collectorId": client_id,
                            },
                        )

                    await ws_send(
                        websocket,
                        {
                            "type": "seed_collected",
                            "drops": [
                                {
                                    "itemType": str(item_type),
                                    "itemId": int(item_id),
                                    "count": int(count),
                                }
                                for (item_type, item_id), count in sorted(item_counts.items(), key=lambda entry: (entry[0][0], entry[0][1]))
                            ],
                        },
                    )
                    await ws_send(
                        websocket,
                        {
                            "type": "inventory_update",
                            "inventory": inventory_to_client_payload(inventory),
                        },
                    )
                continue

            if msg_type == "drop_inventory_seed":
                player = world["players"].get(client_id)
                if not isinstance(player, dict):
                    continue

                try:
                    item_id = int(msg.get("itemId", msg.get("item_id", msg.get("seedId", msg.get("seed_id", -1)))))
                except Exception:
                    item_id = -1

                drop_item_type = normalize_item_type(msg.get("itemType", msg.get("item_type", "seed")))

                try:
                    drop_count = int(msg.get("count", 1))
                except Exception:
                    drop_count = 1

                item_id = int(item_id)
                drop_count = max(1, min(99, int(drop_count)))
                if item_id < 0:
                    continue

                inventory = normalize_inventory(player.get("inventory", {}))
                inventory_key = make_inventory_key(drop_item_type, item_id)
                current_count = int(inventory.get(inventory_key, 0))
                if current_count <= 0:
                    continue

                # Clamp to what the player actually owns.
                drop_count = min(drop_count, current_count)
                if drop_count <= 0:
                    continue

                try:
                    player_center_x = float(player.get("x", 0.0)) + 0.36
                    player_center_y = float(player.get("y", 0.0)) + 0.46
                except Exception:
                    player_center_x = 0.36
                    player_center_y = 0.46

                facing_x = -1 if int(player.get("facing_x", 1)) < 0 else 1
                drop_tile_x = max(0, min(world["width"] - 1, int(player_center_x) + facing_x))
                drop_tile_y = max(0, min(world["height"] - 1, int(player_center_y)))

                spawned_item_drops: list[dict[str, Any]] = []
                for _ in range(drop_count):
                    spawned_item_drop = spawn_item_drop(
                        world,
                        drop_tile_x,
                        drop_tile_y,
                        item_id,
                        item_type=drop_item_type,
                        allow_tile_stack=True,
                    )
                    if spawned_item_drop is None:
                        break
                    spawned_item_drops.append(spawned_item_drop)

                actual_drop_count = len(spawned_item_drops)
                if actual_drop_count <= 0:
                    continue

                next_count = current_count - actual_drop_count
                if next_count <= 0:
                    inventory.pop(inventory_key, None)
                else:
                    inventory[inventory_key] = next_count
                player["inventory"] = inventory

                if isinstance(client.get("user_id"), int) and int(client.get("user_id", 0)) > 0:
                    await asyncio.to_thread(set_user_inventory, int(client["user_id"]), inventory)
                elif isinstance(client.get("guest_profile_id"), int) and int(client.get("guest_profile_id", 0)) > 0:
                    await asyncio.to_thread(set_guest_profile_inventory, int(client["guest_profile_id"]), inventory)
                elif isinstance(client.get("sbox_profile_id"), int) and int(client.get("sbox_profile_id", 0)) > 0:
                    await asyncio.to_thread(set_sbox_profile_inventory, int(client["sbox_profile_id"]), inventory)

                for spawned_item_drop in spawned_item_drops:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "seed_drop_spawn",
                            "drop": {
                                "id": str(spawned_item_drop["id"]),
                                "x": float(spawned_item_drop["x"]),
                                "y": float(spawned_item_drop["y"]),
                                "itemId": int(spawned_item_drop.get("item_id", spawned_item_drop.get("seed_id", -1))),
                                "itemType": str(spawned_item_drop.get("item_type", "seed")),
                            },
                        },
                    )

                await ws_send(
                    websocket,
                    {
                        "type": "inventory_update",
                        "inventory": inventory_to_client_payload(inventory),
                    },
                )
                await schedule_world_save(world["name"])
                continue

            if msg_type == "pinata_hit":
                # player is hitting a spawned pinata
                pinata_id = str(msg.get("id", "")).strip()
                if pinata_id:
                    pinatas = world.setdefault("pinatas", {})
                    pinata = pinatas.get(pinata_id)
                    if isinstance(pinata, dict):
                        # decrement strength
                        try:
                            pinata["strength"] = max(0, int(pinata.get("strength", 1)) - 1)
                        except Exception:
                            pinata["strength"] = 0
                        if pinata["strength"] <= 0:
                            # break it
                            pinatas.pop(pinata_id, None)
                            await broadcast_to_world(world, {"type": "pinata_remove", "id": pinata_id})
                            # spawn burst items as defined on the pinata
                            base_x = int(pinata.get("x", 0))
                            base_y = int(pinata.get("y", 0))
                            items = pinata.get("burst_items", [])
                            radius = int(pinata.get("burst_radius", 0))
                            mode = str(pinata.get("burst_mode", "area")).lower()
                            width = int(world.get("width", 0))
                            height = int(world.get("height", 0))
                            for entry in items:
                                if not isinstance(entry, dict):
                                    continue
                                try:
                                    chance = float(entry.get("CHANCE", 1.0))
                                except Exception:
                                    chance = 1.0
                                if random.random() >= chance:
                                    continue
                                try:
                                    minc = int(entry.get("MIN", 1))
                                except Exception:
                                    minc = 1
                                try:
                                    maxc = int(entry.get("MAX", minc))
                                except Exception:
                                    maxc = minc
                                if maxc < minc:
                                    maxc = minc
                                count = random.randint(minc, maxc) if maxc > minc else minc
                                item_type = str(entry.get("ITEM_TYPE", "seed"))
                                try:
                                    item_id = int(entry.get("ITEM_ID", -1))
                                except Exception:
                                    item_id = -1
                                for _ in range(count):
                                    # choose a tile that is open (not occupied by a block)
                                    if radius > 0:
                                        # sample a few points within the radius until we find an open spot
                                        tx, ty = base_x, base_y
                                        for _try in range(20):
                                            cand_x = base_x + random.randint(-radius, radius)
                                            cand_y = base_y + random.randint(-radius, radius)
                                            if width > 0 and height > 0:
                                                cand_x = max(0, min(width - 1, cand_x))
                                                cand_y = max(0, min(height - 1, cand_y))
                                            fg = world.get("foreground", [])
                                            idx = cand_y * width + cand_x
                                            if idx < len(fg) and fg[idx] == 0:
                                                tx, ty = cand_x, cand_y
                                                break
                                        else:
                                            # fallback: ask command_runtime helper
                                            tx, ty = _choose_event_location(world, "any")
                                    else:
                                        tx, ty = _choose_event_location(world, "any")
                                    drop = spawn_item_drop_center(world, tx, ty, item_id, item_type=item_type, allow_tile_stack=True)
                                    if drop is not None:
                                        await broadcast_to_world(
                                            world,
                                            {
                                                "type": "seed_drop_spawn",
                                                "drop": {
                                                    "id": str(drop.get("id", "")),
                                                    "x": float(drop.get("x", 0)),
                                                    "y": float(drop.get("y", 0)),
                                                    "itemId": int(
                                                        drop.get("item_id", drop.get("seed_id", -1))
                                                    ),
                                                    "itemType": str(drop.get("item_type", "seed")),
                                                },
                                            },
                                        )
                            await schedule_world_save(world["name"])
                        else:
                            await broadcast_to_world(world, {"type": "pinata_update", "id": pinata_id, "strength": pinata["strength"]})
                continue

            if msg_type == "set_tile":
                refresh_block_definitions_if_changed()

                try:
                    x = int(msg.get("x"))
                    y = int(msg.get("y"))
                    tile = int(msg.get("tile", 0))
                except Exception:
                    continue

                if x < 0 or x >= world["width"] or y < 0 or y >= world["height"]:
                    continue

                index = y * world["width"] + x
                action = str(msg.get("action", "place")).lower()
                player = world["players"].get(client_id)
                if not isinstance(player, dict):
                    continue
                if action == "break" and is_player_using_world_door(world, player, x, y):
                    await leave_world(client, world_cache)
                    await ws_send(websocket, {"type": "world_exit"})
                    continue
                if (
                    action == "break"
                    and get_door_block_type(int(world["foreground"][index])) == "DOOR_ENTERABLE"
                    and is_player_on_door_tile(player, x, y)
                ):
                    if time.time() < float(player.get("_door_travel_pending_until", 0)):
                        continue
                    config = get_world_door_configs(world).get(index, {})
                    target_world_input = str(config.get("target_world") or "").strip()
                    target_world = normalize_name(target_world_input) if target_world_input else world["name"]
                    target_door_id = str(config.get("target_door_id") or "").strip()[:32]
                    if target_world_input or target_door_id:
                        if not target_world or not world_exists(target_world):
                            await ws_send(websocket, {"type": "system_message", "message": "The destination world does not exist."})
                            continue
                        destination = world if target_world == world["name"] else get_world(target_world)
                        if target_door_id and find_world_door_by_id(destination, target_door_id) is None:
                            await ws_send(websocket, {"type": "system_message", "message": "The destination door ID could not be found."})
                            continue
                        if target_world == world["name"]:
                            arrival_position = get_door_arrival_position(world, target_door_id)
                            if arrival_position is None:
                                await ws_send(websocket, {"type": "system_message", "message": "The destination door could not be found."})
                                continue
                            player["_door_travel_pending_until"] = (
                                time.time() + DOOR_INTERACTION_COOLDOWN_SECONDS
                            )
                            await broadcast_to_world(
                                world,
                                {
                                    "type": "door_used",
                                    "id": client_id,
                                    "x": x,
                                    "y": y,
                                },
                            )
                            player["x"], player["y"] = arrival_position
                            player["facing_x"] = 1
                            teleport_update = {
                                "type": "player_moved",
                                "id": client_id,
                                "x": player["x"],
                                "y": player["y"],
                                "teleport": True,
                            }
                            await ws_send(websocket, teleport_update)
                            await broadcast_to_world(
                                world,
                                teleport_update,
                                except_client_id=client_id,
                            )
                            continue

                        player["_door_travel_pending_until"] = time.time() + 3
                        await broadcast_to_world(
                            world,
                            {
                                "type": "door_used",
                                "id": client_id,
                                "x": x,
                                "y": y,
                            },
                        )
                        await ws_send(
                            websocket,
                            {
                                "type": "door_travel",
                                "world": target_world,
                                "arrivalDoorId": target_door_id,
                            },
                        )
                        continue
                    if str(config.get("door_id") or "").strip():
                        await ws_send(
                            websocket,
                            {"type": "system_message", "message": "This door is an entry point but has no destination configured."},
                        )
                        continue
                if not can_edit_world(world, player):
                    await deny_world_edit(websocket, player, "This world is locked. Only the owner or world admins can build here.")
                    continue
                creative_action = bool(msg.get("creative", False))
                world_lock_block_ids = get_world_lock_block_ids()
                world_lock_changed = False
                world_lock_profile_updates: list[dict[str, Any]] = []
                changed_tiles: set[tuple[int, int]] = set()
                placement_consumes_inventory = False
                placement_inventory: dict[str, int] | None = None
                placement_inventory_key = ""
                placement_inventory_count = 0

                updated = False
                target_layer = "foreground"
                if action == "break":
                    existing_tree = get_planted_tree_at(world, x, y)
                    if existing_tree is not None and not is_tree_fully_grown(existing_tree, int(time.time() * 1000)):
                        seed_def = get_item_definition(int(existing_tree.get("seed_id", -1)), "seed")
                        toughness = get_tree_toughness(seed_def)
                        current_hits = int(existing_tree.get("hits", 0)) + 1
                        await broadcast_to_world(
                            world,
                            {
                                "type": "tree_punched",
                                "id": str(existing_tree.get("id", "")),
                                "x": int(existing_tree.get("x", x)),
                                "y": int(existing_tree.get("y", y)),
                            },
                        )

                        if current_hits >= toughness:
                            remove_planted_tree_at(world, x, y)
                            reclaim_seed_id = int(existing_tree.get("seed_id", -1))
                            if reclaim_seed_id >= 0 and random.random() < get_tree_seed_drop_chance(seed_def):
                                reclaim_drop = spawn_item_drop_center(
                                    world,
                                    x,
                                    y,
                                    reclaim_seed_id,
                                    item_type="seed",
                                    allow_tile_stack=True,
                                )
                                if reclaim_drop is not None:
                                    await broadcast_to_world(
                                        world,
                                        {
                                            "type": "seed_drop_spawn",
                                            "drop": {
                                                "id": str(reclaim_drop["id"]),
                                                "x": float(reclaim_drop["x"]),
                                                "y": float(reclaim_drop["y"]),
                                                "itemId": int(reclaim_drop.get("item_id", reclaim_seed_id)),
                                                "itemType": str(reclaim_drop.get("item_type", "seed")),
                                            },
                                        },
                                    )
                            await schedule_world_save(world["name"])
                            await broadcast_to_world(
                                world,
                                {
                                    "type": "tree_removed",
                                    "id": str(existing_tree.get("id", "")),
                                    "x": int(existing_tree.get("x", x)),
                                    "y": int(existing_tree.get("y", y)),
                                },
                            )
                        else:
                            existing_tree["hits"] = current_hits
                            await broadcast_to_world(
                                world,
                                {
                                    "type": "tree_damage_update",
                                    "id": str(existing_tree.get("id", "")),
                                    "x": int(existing_tree.get("x", x)),
                                    "y": int(existing_tree.get("y", y)),
                                    "hits": current_hits,
                                    "maxHits": toughness,
                                },
                            )
                        continue

                    removed_tree = remove_planted_tree_at(world, x, y)
                    if removed_tree is not None:
                        # use the roll decided at plant time (or cached lazily) so the
                        # fruit-on-leaves display the player saw matches the actual harvest.
                        tree_drops = get_or_roll_tree_harvest_drops(removed_tree) or []
                        print(f"[tree] harvest_drops={tree_drops} for tree at {x},{y}")
                        if not tree_drops:
                            print(f"[tree] no drops defined for seed_id={removed_tree.get('seed_id')}\n")
                        for tree_drop in tree_drops or []:
                            # support both camelCase and uppercase keys
                            tree_item_id = _resolve_item_id(tree_drop, "itemId", "ITEM_ID", "ID", "SEED_ID", default=-1)
                            try:
                                tree_item_id = int(tree_item_id)
                            except Exception:
                                tree_item_id = -1
                            tree_item_type = normalize_item_type(
                                tree_drop.get("itemType", tree_drop.get("ITEM_TYPE", "seed")),
                                default="seed",
                            )
                            if tree_item_id < 0:
                                continue

                            try:
                                drop_count = int(tree_drop.get("count", tree_drop.get("COUNT", 1)))
                            except Exception:
                                drop_count = 1
                            drop_count = max(0, drop_count)

                            for _ in range(drop_count):
                                tree_seed_drop = spawn_item_drop_center(
                                    world,
                                    x,
                                    y,
                                    tree_item_id,
                                    item_type=tree_item_type,
                                    allow_tile_stack=True,
                                )
                                if tree_seed_drop is not None:
                                    print(f"[tree] spawned seed drop {tree_seed_drop} from tree at {x},{y}")
                                    await broadcast_to_world(
                                        world,
                                        {
                                            "type": "seed_drop_spawn",
                                            "drop": {
                                                "id": str(tree_seed_drop["id"]),
                                                "x": float(tree_seed_drop["x"]),
                                                "y": float(tree_seed_drop["y"]),
                                                "itemId": int(tree_seed_drop.get("item_id", tree_seed_drop.get("seed_id", -1))),
                                                "itemType": str(tree_seed_drop.get("item_type", "seed")),
                                            },
                                        },
                                    )
                                else:
                                    print(f"[tree] failed to spawn seed drop for item {tree_item_id} at {x},{y}")
                        # gems from trees
                        gem_total = get_tree_gem_drop_total(removed_tree)
                        if gem_total > 0:
                            print(f"[tree] spawning {gem_total} gems from tree at {x},{y}")
                            spawned_drops = spawn_gem_drops(world, x, y, gem_total)
                            for drop in spawned_drops:
                                await broadcast_to_world(
                                    world,
                                    {
                                        "type": "gem_drop_spawn",
                                        "drop": {
                                            "id": str(drop["id"]),
                                            "x": float(drop["x"]),
                                            "y": float(drop["y"]),
                                            "value": int(drop["value"]),
                                        },
                                    },
                                )

                        await schedule_world_save(world["name"])
                        await broadcast_to_world(
                            world,
                            {
                                "type": "tree_removed",
                                "id": str(removed_tree.get("id", "")),
                                "x": int(removed_tree.get("x", x)),
                                "y": int(removed_tree.get("y", y)),
                                "harvested": True,
                            },
                        )
                        continue

                    target_tile = 0
                    if world["foreground"][index] != 0:
                        target_layer = "foreground"
                        target_tile = int(world["foreground"][index])
                    elif world["background"][index] != 0:
                        target_layer = "background"
                        target_tile = int(world["background"][index])

                    if target_tile <= 0:
                        continue

                    lock = world.get("world_lock")
                    if (
                        target_tile in world_lock_block_ids
                        and isinstance(lock, dict)
                        and lock.get("x") == x
                        and lock.get("y") == y
                        and not can_manage_world_lock(world, player)
                    ):
                        await ws_send(websocket, {
                            "type": "system_message",
                            "message": "Only the World Lock owner can break this lock.",
                        })
                        continue

                    if not is_breakable(target_tile):
                        continue

                    damage_state = apply_tile_hit(world, x, y, target_layer, target_tile)
                    current_hits = int(damage_state.get("hits", 0))
                    max_hits = max(1, int(damage_state.get("max_hits", 1)))

                    if current_hits >= max_hits:
                        broken_tile_id = target_tile
                        if target_layer == "foreground":
                            world["foreground"][index] = 0
                        else:
                            world["background"][index] = 0

                        lock = world.get("world_lock")
                        if (
                            broken_tile_id in world_lock_block_ids
                            and isinstance(lock, dict)
                            and lock.get("x") == x
                            and lock.get("y") == y
                        ):
                            world["world_lock"] = None
                            world_lock_changed = True
                            world_lock_profile_updates = update_world_player_roles(world)

                        clear_tile_damage(world, x, y, target_layer)
                        updated = True

                        gem_total = get_block_gem_drop_total(broken_tile_id)
                        if gem_total > 0:
                            spawned_drops = spawn_gem_drops(world, x, y, gem_total)
                            for drop in spawned_drops:
                                await broadcast_to_world(
                                    world,
                                    {
                                        "type": "gem_drop_spawn",
                                        "drop": {
                                            "id": str(drop["id"]),
                                            "x": float(drop["x"]),
                                            "y": float(drop["y"]),
                                            "value": int(drop["value"]),
                                        },
                                    },
                                )

                        seed_drop_ids = get_block_seed_drop_ids(broken_tile_id)
                        for seed_drop_id in seed_drop_ids:
                            seed_drop = spawn_item_drop_center(
                                world,
                                x,
                                y,
                                seed_drop_id,
                                item_type="seed",
                            )
                            if seed_drop is not None:
                                await broadcast_to_world(
                                    world,
                                    {
                                        "type": "seed_drop_spawn",
                                        "drop": {
                                            "id": str(seed_drop["id"]),
                                            "x": float(seed_drop["x"]),
                                            "y": float(seed_drop["y"]),
                                            "itemId": int(seed_drop.get("item_id", seed_drop.get("seed_id", -1))),
                                            "itemType": str(seed_drop.get("item_type", "seed")),
                                        },
                                    },
                                )

                        self_drop_ids = get_block_self_drop_seed_ids(broken_tile_id)
                        for self_drop_id in self_drop_ids:
                            self_drop = spawn_item_drop_center(
                                world,
                                x,
                                y,
                                self_drop_id,
                                item_type="block",
                            )
                            if self_drop is not None:
                                await broadcast_to_world(
                                    world,
                                    {
                                        "type": "seed_drop_spawn",
                                        "drop": {
                                            "id": str(self_drop["id"]),
                                            "x": float(self_drop["x"]),
                                            "y": float(self_drop["y"]),
                                            "itemId": int(self_drop.get("item_id", self_drop.get("seed_id", -1))),
                                            "itemType": str(self_drop.get("item_type", "block")),
                                        },
                                    },
                                )
                    else:
                        await broadcast_to_world(
                            world,
                            {
                                "type": "tile_damage_update",
                                "x": x,
                                "y": y,
                                "layer": target_layer,
                                "hits": current_hits,
                                "maxHits": max_hits,
                            },
                        )
                        continue
                else:
                    tile = max(0, tile)
                    if tile <= 0:
                        continue
                    if tile in world_lock_block_ids and isinstance(world.get("world_lock"), dict):
                        await ws_send(websocket, {"type": "system_message", "message": "This world already has a World Lock."})
                        continue

                    if not creative_action:
                        place_item_type = normalize_item_type(msg.get("itemType", msg.get("item_type", "block")), "block")
                        try:
                            place_item_id = int(msg.get("itemId", msg.get("item_id", tile)))
                        except Exception:
                            place_item_id = -1

                        if place_item_type != "block" or place_item_id != tile:
                            continue

                        placement_inventory = normalize_inventory(player.get("inventory", {}))
                        placement_inventory_key = make_inventory_key("block", tile)
                        placement_inventory_count = int(placement_inventory.get(placement_inventory_key, 0))
                        if placement_inventory_count <= 0:
                            continue
                        placement_consumes_inventory = True

                    if tile not in BLOCKS_BY_ID:
                        continue

                    block_def = BLOCKS_BY_ID.get(tile) or {}
                    block_type = str(block_def.get("BLOCK_TYPE", "")).upper()

                    # Platforms share the foreground layer with solid blocks.
                    # Only explicit BACKGROUND blocks are placed in background.
                    place_in_background = block_type == "BACKGROUND"

                    # Allow placing background blocks behind planted trees,
                    # but prevent foreground placement on top of trees.
                    if get_planted_tree_at(world, x, y) is not None and not place_in_background:
                        continue

                    if place_in_background:
                        if world["background"][index] == 0:
                            world["background"][index] = tile
                            target_layer = "background"
                            updated = True
                            changed_tiles.add((x, y))
                    else:
                        if world["foreground"][index] == 0:
                            door_block_id = int(RUNTIME_BLOCK_IDS.get("door", int(RUNTIME_BLOCK_IDS.get("air", 0))))
                            if tile == door_block_id:
                                previous_door = sanitize_door(world.get("door"), world["width"], world["height"])
                                before_foreground = list(world["foreground"])
                                before_background = list(world["background"])

                                world["door"] = sanitize_door({"x": x, "y": y}, world["width"], world["height"])
                                enforce_bedrock_under_door(world, previous_door=previous_door)

                                for before_layer, after_layer in (
                                    (before_foreground, world["foreground"]),
                                    (before_background, world["background"]),
                                ):
                                    for tile_index, (old_value, new_value) in enumerate(
                                        zip(before_layer, after_layer)
                                    ):
                                        if int(new_value) != int(old_value):
                                            changed_tiles.add((tile_index % world["width"], tile_index // world["width"]))

                                updated = len(changed_tiles) > 0
                            else:
                                world["foreground"][index] = tile
                                changed_tiles.add((x, y))
                                updated = True
                            target_layer = "foreground"

                if not updated:
                    continue

                if action != "break" and tile in world_lock_block_ids:
                    if not claim_world_lock_block(world, x, y, player, block_id=tile):
                        world["foreground"][index] = 0
                        await ws_send(websocket, {"type": "system_message", "message": "This world already has a World Lock."})
                        continue
                    world_lock_changed = True
                    world_lock_profile_updates = update_world_player_roles(world)

                if placement_consumes_inventory and placement_inventory is not None and placement_inventory_key:
                    next_block_count = placement_inventory_count - 1
                    if next_block_count <= 0:
                        placement_inventory.pop(placement_inventory_key, None)
                    else:
                        placement_inventory[placement_inventory_key] = next_block_count
                    player["inventory"] = placement_inventory

                    if isinstance(client.get("user_id"), int) and int(client.get("user_id", 0)) > 0:
                        await asyncio.to_thread(set_user_inventory, int(client["user_id"]), placement_inventory)
                    elif isinstance(client.get("guest_profile_id"), int) and int(client.get("guest_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_guest_profile_inventory, int(client["guest_profile_id"]), placement_inventory)
                    elif isinstance(client.get("sbox_profile_id"), int) and int(client.get("sbox_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_sbox_profile_inventory, int(client["sbox_profile_id"]), placement_inventory)

                    await ws_send(
                        websocket,
                        {
                            "type": "inventory_update",
                            "inventory": inventory_to_client_payload(placement_inventory),
                        },
                    )

                if not changed_tiles:
                    changed_tiles.add((x, y))

                for changed_x, changed_y in sorted(changed_tiles):
                    for cleared in clear_tile_damage(world, changed_x, changed_y, None):
                        await broadcast_to_world(
                            world,
                            {
                                "type": "tile_damage_clear",
                                "x": int(cleared["x"]),
                                "y": int(cleared["y"]),
                                "layer": str(cleared["layer"]),
                            },
                        )

                door_config_events = []
                for changed_x, changed_y in sorted(changed_tiles):
                    if update_door_config_for_tile(world, changed_x, changed_y):
                        changed_index = changed_y * world["width"] + changed_x
                        config = get_world_door_configs(world).get(changed_index)
                        door_config_events.append({
                            "type": "door_config_updated",
                            "x": changed_x,
                            "y": changed_y,
                            "config": serialize_door_config(config) if config is not None else None,
                        })

                await schedule_world_save(world["name"])

                for changed_x, changed_y in sorted(changed_tiles):
                    changed_index = changed_y * world["width"] + changed_x
                    await broadcast_to_world(
                        world,
                        {
                            "type": "tile_updated",
                            "x": changed_x,
                            "y": changed_y,
                            "tile": world["foreground"][changed_index],
                            "foreground": world["foreground"][changed_index],
                            "background": world["background"][changed_index],
                        },
                    )
                for event in door_config_events:
                    await broadcast_to_world(world, event)
                if world_lock_changed:
                    await broadcast_to_world(
                        world,
                        {
                            "type": "world_lock_updated",
                            "worldLock": serialize_world_lock(world),
                        },
                    )
                    for update in world_lock_profile_updates:
                        await broadcast_to_world(world, update)
                continue

            if msg_type == "plant_seed":
                try:
                    x = int(msg.get("x"))
                    y = int(msg.get("y"))
                    seed_id = int(msg.get("itemId", msg.get("item_id", msg.get("seedId", msg.get("seed_id", -1)))))
                except Exception:
                    continue

                if x < 0 or x >= world["width"] or y < 0 or y >= world["height"]:
                    continue

                if seed_id < 0:
                    continue

                if get_item_definition(seed_id, "seed") is None:
                    continue

                player = world["players"].get(client_id)
                if not isinstance(player, dict):
                    continue
                if not can_edit_world(world, player):
                    await deny_world_edit(websocket, player, "This world is locked. Only the owner or world admins can build here.")
                    continue
                creative_planting = bool(msg.get("creative", False))

                inventory: dict[str, int] | None = None
                seed_inventory_key = ""
                current_seed_count = 0
                if not creative_planting:
                    inventory = normalize_inventory(player.get("inventory", {}))
                    seed_inventory_key = make_inventory_key("seed", seed_id)
                    current_seed_count = int(inventory.get(seed_inventory_key, 0))
                    if current_seed_count <= 0:
                        continue

                index = y * world["width"] + x
                # Planting must happen in an empty foreground tile (background is allowed).
                target_foreground = int(world["foreground"][index])
                if target_foreground != 0:
                    continue

                existing_tree = get_planted_tree_at(world, x, y)
                if existing_tree is not None:
                    first_seed_id = int(existing_tree.get("seed_id", -1))
                    if is_tree_fully_grown(existing_tree, int(time.time() * 1000)):
                        await ws_send(
                            websocket,
                            {
                                "type": "splice_result",
                                "playerId": client_id,
                                "success": False,
                                "message": "I can't splice a fully grown tree",
                            },
                        )
                        continue

                    if bool(existing_tree.get("spliced", False)):
                        await ws_send(
                            websocket,
                            {
                                "type": "splice_result",
                                "playerId": client_id,
                                "success": False,
                                "message": "This tree has already been spliced!",
                            },
                        )
                        continue

                    result_seed_id = find_splice_result_seed_id(first_seed_id, seed_id)
                    if result_seed_id is None:
                        await ws_send(
                            websocket,
                            {
                                "type": "splice_result",
                                "playerId": client_id,
                                "success": False,
                                "message": "These seeds can't be spliced",
                            },
                        )
                        continue

                    result_seed = get_item_definition(result_seed_id, "seed")
                    if result_seed is None:
                        continue

                    existing_tree["seed_id"] = int(result_seed_id)
                    existing_tree["planted_at_ms"] = int(time.time() * 1000)
                    existing_tree["spliced"] = True
                    # the fruit yield is tied to the seed - re-roll it for the new
                    # spliced result instead of keeping the pre-splice seed's roll.
                    existing_tree.pop("harvest_drops", None)
                    spliced_ready_drops = get_or_roll_tree_harvest_drops(existing_tree, result_seed)
                    if not creative_planting and inventory is not None and seed_inventory_key:
                        next_seed_count = current_seed_count - 1
                        if next_seed_count <= 0:
                            inventory.pop(seed_inventory_key, None)
                        else:
                            inventory[seed_inventory_key] = next_seed_count
                        player["inventory"] = inventory
                        if isinstance(client.get("user_id"), int) and int(client["user_id"]) > 0:
                            await asyncio.to_thread(set_user_inventory, int(client["user_id"]), inventory)
                        elif isinstance(client.get("guest_profile_id"), int) and int(client["guest_profile_id"]) > 0:
                            await asyncio.to_thread(set_guest_profile_inventory, int(client["guest_profile_id"]), inventory)
                        elif isinstance(client.get("sbox_profile_id"), int) and int(client["sbox_profile_id"]) > 0:
                            await asyncio.to_thread(set_sbox_profile_inventory, int(client["sbox_profile_id"]), inventory)
                        await ws_send(websocket, {"type": "inventory_update", "inventory": inventory_to_client_payload(inventory)})

                    tree_name = str(result_seed.get("NAME", "")).strip()
                    if tree_name:
                        tree_name = re.sub(r"\bseed\b", "Tree", tree_name, flags=re.IGNORECASE)
                    else:
                        tree_name = str(result_seed.get("TREE", {}).get("NAME", f"Tree {result_seed_id}")).strip()
                    message = f"I spliced the seeds into a {tree_name if tree_name.lower().endswith('tree') else f'{tree_name} Tree'}!"
                    await schedule_world_save(world["name"])
                    await ws_send(websocket, {"type": "splice_result", "playerId": client_id, "success": True, "message": message})
                    await broadcast_to_world(
                        world,
                        {
                            "type": "tree_planted",
                            "tree": {
                                "id": str(existing_tree.get("id", "")),
                                "x": int(x),
                                "y": int(y),
                                "itemId": int(result_seed_id),
                                "seedId": int(result_seed_id),
                                "plantedAtMs": int(existing_tree.get("planted_at_ms", 0)),
                                "readyDrops": [
                                    {
                                        "itemId": int(rolled.get("ITEM_ID", -1)),
                                        "itemType": str(rolled.get("ITEM_TYPE", "seed")),
                                        "count": int(rolled.get("COUNT", 1)),
                                    }
                                    for rolled in spliced_ready_drops
                                ],
                            },
                            "playPlantSound": False,
                            "serverTimeMs": int(time.time() * 1000),
                        },
                    )
                    continue

                # Planting requires a supporting solid foreground block directly below.
                below_y = y + 1
                if below_y >= world["height"]:
                    continue

                below_index = below_y * world["width"] + x
                support_tile = int(world["foreground"][below_index])
                if support_tile <= 0:
                    continue

                # Do not allow planting on/with door tiles as support.
                door_block_id = int(RUNTIME_BLOCK_IDS.get("door", int(RUNTIME_BLOCK_IDS.get("air", 0))))
                if support_tile == door_block_id:
                    continue

                # Only SOLID/PLATFORM blocks are valid support for planted trees -
                # BACKGROUND and DECO blocks (e.g. grass tufts) don't count, matching
                # Growtopia's rule that trees need solid ground/platforms beneath them.
                support_block_def = BLOCKS_BY_ID.get(support_tile) or {}
                support_block_type = str(support_block_def.get("BLOCK_TYPE", "")).upper()
                if support_block_type not in ("SOLID", "PLATFORM"):
                    continue

                planted_tree = place_planted_tree(world, x, y, seed_id, int(time.time() * 1000))
                if planted_tree is None:
                    continue

                if not creative_planting and inventory is not None and seed_inventory_key:
                    next_seed_count = current_seed_count - 1
                    if next_seed_count <= 0:
                        inventory.pop(seed_inventory_key, None)
                    else:
                        inventory[seed_inventory_key] = next_seed_count
                    player["inventory"] = inventory

                    if isinstance(client.get("user_id"), int) and int(client.get("user_id", 0)) > 0:
                        await asyncio.to_thread(set_user_inventory, int(client["user_id"]), inventory)
                    elif isinstance(client.get("guest_profile_id"), int) and int(client.get("guest_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_guest_profile_inventory, int(client["guest_profile_id"]), inventory)
                    elif isinstance(client.get("sbox_profile_id"), int) and int(client.get("sbox_profile_id", 0)) > 0:
                        await asyncio.to_thread(set_sbox_profile_inventory, int(client["sbox_profile_id"]), inventory)

                await schedule_world_save(world["name"])
                if not creative_planting and inventory is not None:
                    await ws_send(
                        websocket,
                        {
                            "type": "inventory_update",
                            "inventory": inventory_to_client_payload(inventory),
                        },
                    )
                await broadcast_to_world(
                    world,
                    {
                        "type": "tree_planted",
                        "tree": {
                            "id": str(planted_tree.get("id", "")),
                            "x": int(planted_tree.get("x", x)),
                            "y": int(planted_tree.get("y", y)),
                            "itemId": int(planted_tree.get("seed_id", seed_id)),
                            "seedId": int(planted_tree.get("seed_id", seed_id)),
                            "plantedAtMs": int(planted_tree.get("planted_at_ms", 0)),
                            "readyDrops": [
                                {
                                    "itemId": int(rolled.get("ITEM_ID", -1)),
                                    "itemType": str(rolled.get("ITEM_TYPE", "seed")),
                                    "count": int(rolled.get("COUNT", 1)),
                                }
                                for rolled in get_or_roll_tree_harvest_drops(planted_tree)
                            ],
                        },
                        "playPlantSound": True,
                        "serverTimeMs": int(time.time() * 1000),
                    },
                )
                continue

            if msg_type == "chat_message":
                message_text = str(msg.get("message", "")).strip()
                if not message_text:
                    continue

                if len(message_text) > 160:
                    message_text = message_text[:160]

                player = world["players"].get(client_id)
                username = client.get("username") or (player.get("username") if player else "player")
                command_sender_original: tuple[float, float] | None = None
                if player:
                    try:
                        command_sender_original = (float(player.get("x", 0.0)), float(player.get("y", 0.0)))
                    except Exception:
                        command_sender_original = None

                command_result = process_chat_command(
                    raw_message=message_text,
                    client_id=client_id,
                    client_username=str(username),
                    world=world,
                    permission_level=str((player or {}).get("permission_level", "Player")),
                    world_access=bool(player and can_edit_world(world, player)),
                )

                if command_result is not None:
                    await apply_command_result(
                        command_result=command_result,
                        websocket=websocket,
                        world=world,
                        client_id=client_id,
                        command_sender_original=command_sender_original,
                        mouse_tile=msg.get("mouseTile"),
                        ws_send=ws_send,
                        broadcast_to_world=broadcast_to_world,
                        clear_tile_damage=clear_tile_damage,
                        schedule_world_save=schedule_world_save,
                        sanitize_door=sanitize_door,
                        enforce_bedrock_under_door=enforce_bedrock_under_door,
                        get_spawn_from_door=get_spawn_from_door,
                        get_current_news=get_current_news,
                    )

                    if command_result.get("world_role_changed"):
                        for update in update_world_player_roles(world):
                            await broadcast_to_world(world, update)

                    update_countdown = command_result.get("update_countdown")
                    if update_countdown is not None:
                        await schedule_server_update(int(update_countdown))

                    continue

                await broadcast_to_world(
                    world,
                    {
                        "type": "chat_message",
                        "id": client_id,
                        "username": username,
                        "nameColor": str(player.get("name_color", "#FFFFFF")) if player else "#FFFFFF",
                        "message": message_text,
                    },
                )
                continue

    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await leave_world(client, world_cache)
        profile_identity = get_client_profile_identity(client)
        if profile_identity is not None:
            release_profile_session(profile_identity, client_id)
        clients.pop(client_id, None)


@app.get("/{file_path:path}")
def public_files(file_path: str) -> FileResponse:
    safe_path = file_path.strip("/")
    if not safe_path:
        safe_path = "index.html"

    # Serve bundled client only; avoid exposing modular source entrypoints.
    if safe_path == "game.js" or (safe_path.startswith("game/") and safe_path.endswith(".js")):
        raise HTTPException(status_code=404, detail="Not Found")

    target = (PUBLIC_DIR / safe_path).resolve()
    public_root = PUBLIC_DIR.resolve()

    if not str(target).startswith(str(public_root)):
        raise HTTPException(status_code=404, detail="Not Found")

    if not target.is_file():
        raise HTTPException(status_code=404, detail="Not Found")

    return FileResponse(target, headers=get_public_cache_headers(safe_path))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=PORT, access_log=False)