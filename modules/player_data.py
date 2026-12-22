from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

import jwt

JWT_SECRET = os.getenv("JWT_SECRET", "dev_secret_change_me")
JWT_ALGORITHM = "HS256"
JWT_EXPIRES_SECONDS = 7 * 24 * 60 * 60
ALLOWED_ITEM_TYPES = {"seed", "block", "furniture", "clothes"}
PERMISSION_LEVELS = ("Player", "Mod", "Admin", "Owner")
DEFAULT_NAME_COLOR = "#FFFFFF"
DEFAULT_SKIN_COLOR = "#F3C151"

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "db"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "game.db"
BACKUP_DIR = DATA_DIR / "backups"
BACKUP_KEEP_COUNT = 50
PROFILE_TABLES = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}
WORLD_LOCK_UNSET = object()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_world_profile_key(profile_key: Any) -> tuple[str, int] | None:
    profile_type, separator, raw_profile_id = str(profile_key or "").partition(":")
    if not separator or profile_type not in {"user", "guest", "sbox"} or not raw_profile_id.isdigit():
        return None
    profile_id = int(raw_profile_id)
    return (profile_type, profile_id) if profile_id > 0 else None


def _world_access_entries(world_lock: Any) -> set[tuple[str, int, str]]:
    if not isinstance(world_lock, dict):
        return set()

    entries: set[tuple[str, int, str]] = set()
    owner = _parse_world_profile_key(world_lock.get("owner_key"))
    if owner:
        entries.add((*owner, "owner"))
    admins = world_lock.get("admins", [])
    if isinstance(admins, list):
        for admin in admins:
            if not isinstance(admin, dict):
                continue
            profile = _parse_world_profile_key(admin.get("profile_key"))
            if profile and profile != owner:
                entries.add((*profile, "admin"))
    return entries


def _parse_world_list(raw: Any) -> set[str]:
    try:
        worlds = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return set()
    if not isinstance(worlds, list):
        return set()
    return {
        world.strip()
        for world in worlds
        if isinstance(world, str) and world.strip()
    }


def _profile_worlds_json(
    conn: sqlite3.Connection, profile_type: str, profile_id: int
) -> tuple[set[str], set[str]] | None:
    table = PROFILE_TABLES[profile_type]
    row = conn.execute(
        f"SELECT owned_worlds_json, accessible_worlds_json FROM {table} WHERE id = ?",
        (profile_id,),
    ).fetchone()
    if not row:
        return None
    return (
        _parse_world_list(row["owned_worlds_json"]),
        _parse_world_list(row["accessible_worlds_json"]),
    )


def sync_profile_world_lists(
    world_name: str,
    world_lock: Any,
    *,
    previous_world_lock: Any = WORLD_LOCK_UNSET,
    connection: sqlite3.Connection | None = None,
) -> None:
    entries = _world_access_entries(world_lock)
    previous_entries = (
        _world_access_entries(previous_world_lock)
        if previous_world_lock is not WORLD_LOCK_UNSET
        else None
    )

    def apply(conn: sqlite3.Connection) -> None:
        if previous_entries is not None and previous_entries == entries:
            return

        affected_entries = set(entries)
        if previous_entries is not None:
            affected_entries.update(previous_entries)
        affected_profiles = {
            (profile_type, profile_id)
            for profile_type, profile_id, _ in affected_entries
        }
        if previous_entries is None:
            for profile_type, table in PROFILE_TABLES.items():
                affected_profiles.update(
                    (profile_type, int(row["id"]))
                    for row in conn.execute(f"SELECT id FROM {table}").fetchall()
                )

        current_roles = {
            (profile_type, profile_id): role
            for profile_type, profile_id, role in entries
        }
        for profile_type, profile_id in affected_profiles:
            profile_worlds = _profile_worlds_json(conn, profile_type, profile_id)
            if profile_worlds is None:
                continue
            table = PROFILE_TABLES[profile_type]
            owned_worlds, accessible_worlds = profile_worlds
            owned_worlds.discard(world_name)
            accessible_worlds.discard(world_name)
            role = current_roles.get((profile_type, profile_id))
            if role == "owner":
                owned_worlds.add(world_name)
            elif role == "admin":
                accessible_worlds.add(world_name)
            conn.execute(
                f"""
                UPDATE {table}
                SET owned_worlds_json = ?, accessible_worlds_json = ?
                WHERE id = ?
                """,
                (
                    json.dumps(sorted(owned_worlds), ensure_ascii=False),
                    json.dumps(sorted(accessible_worlds), ensure_ascii=False),
                    profile_id,
                ),
            )

    if connection is not None:
        apply(connection)
    else:
        with get_db() as conn:
            apply(conn)


def _rebuild_profile_world_lists(conn: sqlite3.Connection) -> None:
    profile_worlds: dict[tuple[str, int], dict[str, set[str]]] = {}
    for world_row in conn.execute("SELECT name, tiles_json FROM worlds").fetchall():
        try:
            tile_data = json.loads(world_row["tiles_json"])
        except (TypeError, ValueError):
            tile_data = {}
        world_lock = tile_data.get("world_lock") if isinstance(tile_data, dict) else None
        world_name = str(world_row["name"])
        for profile_type, profile_id, role in _world_access_entries(world_lock):
            lists = profile_worlds.setdefault(
                (profile_type, profile_id), {"owner": set(), "admin": set()}
            )
            lists[role].add(world_name)

    for profile_type, table in PROFILE_TABLES.items():
        updates = []
        for row in conn.execute(f"SELECT id FROM {table}").fetchall():
            profile_id = int(row["id"])
            lists = profile_worlds.get(
                (profile_type, profile_id), {"owner": set(), "admin": set()}
            )
            updates.append(
                (
                    json.dumps(sorted(lists["owner"]), ensure_ascii=False),
                    json.dumps(sorted(lists["admin"]), ensure_ascii=False),
                    profile_id,
                )
            )
        conn.executemany(
            f"""
            UPDATE {table}
            SET owned_worlds_json = ?, accessible_worlds_json = ?
            WHERE id = ?
            """,
            updates,
        )


def backup_database() -> Path | None:
    """Copy the entire sqlite database to BACKUP_DIR, pruning old backups.

    Uses sqlite3's online backup API so it is safe even while the live
    connection is being written to. Keeps only the most recent
    BACKUP_KEEP_COUNT backups, deleting older ones.
    """
    if not DB_PATH.exists():
        return None

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / f"game_{stamp}.db"

    src = sqlite3.connect(DB_PATH)
    try:
        dest = sqlite3.connect(backup_path)
        try:
            src.backup(dest)
        finally:
            dest.close()
    finally:
        src.close()

    existing = sorted(BACKUP_DIR.glob("game_*.db"), key=lambda p: p.stat().st_mtime)
    for stale in existing[:-BACKUP_KEEP_COUNT]:
        stale.unlink(missing_ok=True)

    return backup_path


def initialize_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                inventory_json TEXT NOT NULL DEFAULT '{}',
                inventory_slots INTEGER NOT NULL DEFAULT 20,
                owned_worlds_json TEXT NOT NULL DEFAULT '[]',
                accessible_worlds_json TEXT NOT NULL DEFAULT '[]',
                permission_level TEXT NOT NULL DEFAULT 'Player',
                name_color TEXT NOT NULL DEFAULT '#FFFFFF',
                skin_color TEXT NOT NULL DEFAULT '#F3C151',
                is_banned INTEGER NOT NULL DEFAULT 0,
                news_seen_revision TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                last_login_at INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS worlds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                tiles_json TEXT NOT NULL,
                door_x INTEGER,
                door_y INTEGER,
                weather INTEGER NOT NULL DEFAULT 1,
                bio TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS guest_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL,
                gems INTEGER NOT NULL DEFAULT 0,
                inventory_json TEXT NOT NULL DEFAULT '{}',
                inventory_slots INTEGER NOT NULL DEFAULT 20,
                owned_worlds_json TEXT NOT NULL DEFAULT '[]',
                accessible_worlds_json TEXT NOT NULL DEFAULT '[]',
                permission_level TEXT NOT NULL DEFAULT 'Player',
                name_color TEXT NOT NULL DEFAULT '#FFFFFF',
                skin_color TEXT NOT NULL DEFAULT '#F3C151',
                is_banned INTEGER NOT NULL DEFAULT 0,
                news_seen_revision TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                last_connected_at INTEGER NOT NULL DEFAULT 0,
                last_login_at INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        sbox_profiles_schema = """
            CREATE TABLE IF NOT EXISTS sbox_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                steam_id TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL,
                gems INTEGER NOT NULL DEFAULT 0,
                inventory_json TEXT NOT NULL DEFAULT '{}',
                inventory_slots INTEGER NOT NULL DEFAULT 20,
                owned_worlds_json TEXT NOT NULL DEFAULT '[]',
                accessible_worlds_json TEXT NOT NULL DEFAULT '[]',
                permission_level TEXT NOT NULL DEFAULT 'Player',
                name_color TEXT NOT NULL DEFAULT '#FFFFFF',
                skin_color TEXT NOT NULL DEFAULT '#F3C151',
                is_banned INTEGER NOT NULL DEFAULT 0,
                news_seen_revision TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                last_login_at INTEGER NOT NULL DEFAULT 0
            )
        """
        conn.execute(sbox_profiles_schema)

        # migrate existing tables as needed
        columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(worlds)").fetchall()
        }
        if "door_x" not in columns:
            conn.execute("ALTER TABLE worlds ADD COLUMN door_x INTEGER")
        if "door_y" not in columns:
            conn.execute("ALTER TABLE worlds ADD COLUMN door_y INTEGER")
        if "weather" not in columns:
            conn.execute("ALTER TABLE worlds ADD COLUMN weather INTEGER NOT NULL DEFAULT 1")
        if "bio" not in columns:
            conn.execute("ALTER TABLE worlds ADD COLUMN bio TEXT NOT NULL DEFAULT ''")

        user_columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        if "gems" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN gems INTEGER NOT NULL DEFAULT 0")
        if "inventory_json" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN inventory_json TEXT NOT NULL DEFAULT '{}' ")
        if "inventory_slots" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN inventory_slots INTEGER NOT NULL DEFAULT 20")
        if "owned_worlds_json" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN owned_worlds_json TEXT NOT NULL DEFAULT '[]'")
        if "accessible_worlds_json" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN accessible_worlds_json TEXT NOT NULL DEFAULT '[]'")
        if "news_seen_revision" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN news_seen_revision TEXT NOT NULL DEFAULT ''")
        for column, definition in (
            ("permission_level", "TEXT NOT NULL DEFAULT 'Player'"),
            ("name_color", "TEXT NOT NULL DEFAULT '#FFFFFF'"),
            ("skin_color", f"TEXT NOT NULL DEFAULT '{DEFAULT_SKIN_COLOR}'"),
            ("is_banned", "INTEGER NOT NULL DEFAULT 0"),
            ("last_login_at", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if column not in user_columns:
                conn.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")

        guest_columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(guest_profiles)").fetchall()
        }
        if "inventory_json" not in guest_columns:
            conn.execute("ALTER TABLE guest_profiles ADD COLUMN inventory_json TEXT NOT NULL DEFAULT '{}' ")
        if "inventory_slots" not in guest_columns:
            conn.execute("ALTER TABLE guest_profiles ADD COLUMN inventory_slots INTEGER NOT NULL DEFAULT 20")
        if "owned_worlds_json" not in guest_columns:
            conn.execute("ALTER TABLE guest_profiles ADD COLUMN owned_worlds_json TEXT NOT NULL DEFAULT '[]'")
        if "accessible_worlds_json" not in guest_columns:
            conn.execute("ALTER TABLE guest_profiles ADD COLUMN accessible_worlds_json TEXT NOT NULL DEFAULT '[]'")
        if "news_seen_revision" not in guest_columns:
            conn.execute("ALTER TABLE guest_profiles ADD COLUMN news_seen_revision TEXT NOT NULL DEFAULT ''")
        for column, definition in (
            ("permission_level", "TEXT NOT NULL DEFAULT 'Player'"),
            ("name_color", "TEXT NOT NULL DEFAULT '#FFFFFF'"),
            ("skin_color", f"TEXT NOT NULL DEFAULT '{DEFAULT_SKIN_COLOR}'"),
            ("is_banned", "INTEGER NOT NULL DEFAULT 0"),
            ("last_login_at", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if column not in guest_columns:
                conn.execute(f"ALTER TABLE guest_profiles ADD COLUMN {column} {definition}")
        if "last_connected_at" not in guest_columns:
            conn.execute("ALTER TABLE guest_profiles ADD COLUMN last_connected_at INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            "UPDATE guest_profiles SET last_connected_at = ? WHERE last_connected_at = 0",
            (int(time.time()),),
        )
        sbox_columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(sbox_profiles)").fetchall()
        }
        if "guest_profile_id" in sbox_columns:
            legacy_count = int(conn.execute("SELECT COUNT(*) FROM sbox_profiles").fetchone()[0])
            matching_count = int(
                conn.execute(
                    """
                    SELECT COUNT(*)
                    FROM sbox_profiles sp
                    JOIN guest_profiles gp ON gp.id = sp.guest_profile_id
                    """
                ).fetchone()[0]
            )
            if matching_count != legacy_count:
                raise RuntimeError("Cannot migrate s&box profiles: one or more linked guest profiles are missing")

            conn.execute("ALTER TABLE sbox_profiles RENAME TO sbox_profiles_legacy")
            conn.execute(sbox_profiles_schema)
            conn.execute(
                """
                INSERT INTO sbox_profiles (
                    id, steam_id, username, gems, inventory_json, inventory_slots,
                    permission_level, name_color, skin_color, is_banned, news_seen_revision,
                    created_at, last_login_at
                )
                SELECT gp.id, legacy.steam_id, gp.username, gp.gems, gp.inventory_json,
                       gp.inventory_slots, gp.permission_level, gp.name_color, gp.skin_color, gp.is_banned,
                       gp.news_seen_revision, gp.created_at, gp.last_login_at
                FROM sbox_profiles_legacy legacy
                JOIN guest_profiles gp ON gp.id = legacy.guest_profile_id
                """
            )
            conn.execute(
                """
                DELETE FROM guest_profiles
                WHERE id IN (SELECT guest_profile_id FROM sbox_profiles_legacy)
                """
            )
            conn.execute("DROP TABLE sbox_profiles_legacy")

        sbox_columns = {
            str(row["name"]).lower()
            for row in conn.execute("PRAGMA table_info(sbox_profiles)").fetchall()
        }
        if "owned_worlds_json" not in sbox_columns:
            conn.execute("ALTER TABLE sbox_profiles ADD COLUMN owned_worlds_json TEXT NOT NULL DEFAULT '[]'")
        if "accessible_worlds_json" not in sbox_columns:
            conn.execute("ALTER TABLE sbox_profiles ADD COLUMN accessible_worlds_json TEXT NOT NULL DEFAULT '[]'")
        if "skin_color" not in sbox_columns:
            conn.execute(
                f"ALTER TABLE sbox_profiles ADD COLUMN skin_color TEXT NOT NULL DEFAULT '{DEFAULT_SKIN_COLOR}'"
            )

        _rebuild_profile_world_lists(conn)
        conn.execute("DROP TABLE IF EXISTS profile_world_access")


def get_profile_access(profile_type: str, profile_id: int) -> dict[str, Any] | None:
    if profile_id <= 0 or profile_type not in {"user", "guest", "sbox"}:
        return None

    table = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}[profile_type]
    with get_db() as conn:
        row = conn.execute(
            f"SELECT permission_level, name_color, skin_color, is_banned FROM {table} WHERE id = ?",
            (profile_id,),
        ).fetchone()
    if not row:
        return None

    permission_level = str(row["permission_level"] or "Player")
    if permission_level not in PERMISSION_LEVELS:
        permission_level = "Player"
    name_color = str(row["name_color"] or DEFAULT_NAME_COLOR)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", name_color):
        name_color = DEFAULT_NAME_COLOR
    skin_color = str(row["skin_color"] or DEFAULT_SKIN_COLOR)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", skin_color):
        skin_color = DEFAULT_SKIN_COLOR
    return {
        "permission_level": permission_level,
        "name_color": name_color,
        "skin_color": skin_color.upper(),
        "is_banned": bool(row["is_banned"]),
    }


def set_profile_skin_color(profile_type: str, profile_id: int, skin_color: str) -> str:
    if profile_type not in PROFILE_TABLES or profile_id <= 0:
        raise ValueError("Invalid player profile")

    normalized_color = str(skin_color or "").strip().upper()
    if not re.fullmatch(r"#[0-9A-F]{6}", normalized_color):
        raise ValueError("Skin color must be a six-digit hex color")

    table = PROFILE_TABLES[profile_type]
    with get_db() as conn:
        cursor = conn.execute(
            f"UPDATE {table} SET skin_color = ? WHERE id = ?",
            (normalized_color, profile_id),
        )
    if cursor.rowcount != 1:
        raise ValueError("Player profile not found")
    return normalized_color


def get_news_seen_revision(profile_type: str, profile_id: int) -> str:
    if profile_id <= 0 or profile_type not in {"user", "guest", "sbox"}:
        return ""

    table = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}[profile_type]
    with get_db() as conn:
        row = conn.execute(f"SELECT news_seen_revision FROM {table} WHERE id = ?", (profile_id,)).fetchone()
    return str(row["news_seen_revision"] or "") if row else ""


def set_news_seen_revision(profile_type: str, profile_id: int, revision: str) -> None:
    if profile_id <= 0 or profile_type not in {"user", "guest", "sbox"}:
        return

    table = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}[profile_type]
    with get_db() as conn:
        conn.execute(
            f"UPDATE {table} SET news_seen_revision = ? WHERE id = ?",
            (str(revision or "")[:160], profile_id),
        )


def normalize_name(value: str | None, fallback: str = "") -> str:
    return (value or fallback).strip().lower()


def normalize_item_type(value: Any, default: str = "seed") -> str:
    normalized_default = str(default or "seed").strip().lower()
    if normalized_default not in ALLOWED_ITEM_TYPES:
        normalized_default = "seed"

    text = str(value or normalized_default).strip().lower()
    if text not in ALLOWED_ITEM_TYPES:
        return normalized_default
    return text


def get_user_gems(user_id: int) -> int:
    if user_id <= 0:
        return 0

    with get_db() as conn:
        row = conn.execute("SELECT gems FROM users WHERE id = ?", (user_id,)).fetchone()

    if not row:
        return 0

    try:
        return max(0, int(row["gems"]))
    except Exception:
        return 0


def set_user_gems(user_id: int, gems: int) -> None:
    if user_id <= 0:
        return

    with get_db() as conn:
        conn.execute("UPDATE users SET gems = ? WHERE id = ?", (max(0, int(gems)), user_id))


def make_inventory_key(item_type: str, item_id: int) -> str:
    normalized_type = normalize_item_type(item_type)
    return f"{normalized_type}:{int(item_id)}"


def parse_inventory_key(raw_key: Any) -> tuple[str, int] | None:
    text = str(raw_key or "").strip().lower()
    if not text:
        return None

    if ":" in text:
        kind, raw_id = text.split(":", 1)
        kind = str(kind or "").strip().lower()
        if kind not in ALLOWED_ITEM_TYPES:
            return None
        try:
            item_id = int(raw_id.strip())
        except Exception:
            return None
        if item_id < 0:
            return None
        return kind, item_id

    # Legacy inventory keys were plain numeric ids; try to infer the type.
    try:
        item_id = int(text)
    except Exception:
        return None
    if item_id < 0:
        return None

    # prefer block if we have a definition for this id
    try:
        from app import BLOCKS_BY_ID
        if isinstance(BLOCKS_BY_ID, dict) and item_id in BLOCKS_BY_ID:
            return "block", item_id
    except Exception:
        pass

    return "seed", item_id


def normalize_inventory(raw: Any) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {}

    normalized: dict[str, int] = {}
    for raw_item_key, raw_count in raw.items():
        parsed = parse_inventory_key(raw_item_key)
        if not parsed:
            continue

        item_type, item_id = parsed

        try:
            count = int(raw_count)
        except Exception:
            continue

        if count <= 0:
            continue

        key = make_inventory_key(item_type, item_id)
        normalized[key] = int(normalized.get(key, 0)) + count

    return normalized


def parse_inventory_json(raw: Any) -> dict[str, int]:
    if raw is None:
        return {}

    payload: Any = raw
    if isinstance(raw, str):
        try:
            payload = json.loads(raw)
        except Exception:
            return {}

    return normalize_inventory(payload)


def serialize_inventory_json(inventory: dict[str, int]) -> str:
    normalized = normalize_inventory(inventory)
    payload = {str(item_key): int(count) for item_key, count in sorted(normalized.items())}
    return json.dumps(payload, separators=(",", ":"))


def inventory_to_client_payload(inventory: dict[str, int]) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    normalized = normalize_inventory(inventory)
    sortable_entries: list[tuple[str, int, int]] = []
    for key, count in normalized.items():
        parsed = parse_inventory_key(key)
        if not parsed:
            continue
        item_type, item_id = parsed
        sortable_entries.append((item_type, item_id, int(count)))

    for item_type, item_id, count in sorted(sortable_entries, key=lambda entry: (entry[0], entry[1])):
        payload.append({"itemType": item_type, "itemId": int(item_id), "count": int(count)})
    return payload


def get_user_inventory(user_id: int) -> dict[str, int]:
    if user_id <= 0:
        return {}

    with get_db() as conn:
        row = conn.execute("SELECT inventory_json FROM users WHERE id = ?", (user_id,)).fetchone()

    if not row:
        return {}

    return parse_inventory_json(row["inventory_json"])


def get_user_inventory_slots(user_id: int, default: int = 20) -> int:
    if user_id <= 0:
        return default

    with get_db() as conn:
        row = conn.execute("SELECT inventory_slots FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row or row["inventory_slots"] is None:
        return default
    try:
        return int(row["inventory_slots"])
    except Exception:
        return default


def set_user_inventory_slots(user_id: int, slots: int) -> None:
    if user_id <= 0:
        return
    try:
        slots_val = max(1, int(slots))
    except Exception:
        return
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET inventory_slots = ? WHERE id = ?",
            (slots_val, user_id),
        )


def set_user_inventory(user_id: int, inventory: dict[str, int]) -> None:
    if user_id <= 0:
        return

    with get_db() as conn:
        conn.execute(
            "UPDATE users SET inventory_json = ? WHERE id = ?",
            (serialize_inventory_json(inventory), user_id),
        )


def normalize_guest_device_id(value: str | None) -> str:
    normalized = str(value or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{12,128}", normalized):
        return ""
    return normalized


def get_or_create_guest_profile(device_id: str) -> dict[str, Any] | None:
    normalized_device_id = normalize_guest_device_id(device_id)
    if not normalized_device_id:
        return None

    now = int(time.time())
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id, username, gems, inventory_json, inventory_slots FROM guest_profiles WHERE device_id = ?",
            (normalized_device_id,),
        ).fetchone()
        if existing:
            # sqlite3.Row behaves like a mapping but does not support .get()
            inventory_slots_val = existing["inventory_slots"]
            try:
                inventory_slots_val = int(inventory_slots_val)
            except Exception:
                inventory_slots_val = 20

            return {
                "id": int(existing["id"]),
                "device_id": normalized_device_id,
                "username": str(existing["username"]),
                "gems": max(0, int(existing["gems"])),
                "inventory": parse_inventory_json(existing["inventory_json"]),
                "inventory_slots": inventory_slots_val or 20,
            }

        guest_number = secrets.randbelow(900) + 100
        guest_username = f"Guest_{guest_number}"
        cursor = conn.execute(
            """
            INSERT INTO guest_profiles
                (device_id, username, gems, inventory_slots, created_at, last_connected_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (normalized_device_id, guest_username, 0, 20, now, now),
        )
        profile_id = cursor.lastrowid
        if profile_id is None:
            raise RuntimeError("Failed to create guest profile")

    return {
        "id": profile_id,
        "device_id": normalized_device_id,
        "username": guest_username,
        "gems": 0,
        "inventory": {},
        "inventory_slots": 20,
    }


def record_user_login(user_id: int, logged_in_at: int | None = None) -> None:
    if user_id <= 0:
        return
    timestamp = int(time.time()) if logged_in_at is None else int(logged_in_at)
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?",
            (timestamp, user_id),
        )


def record_guest_login(profile_id: int, logged_in_at: int | None = None) -> None:
    if profile_id <= 0:
        return
    timestamp = int(time.time()) if logged_in_at is None else int(logged_in_at)
    with get_db() as conn:
        conn.execute(
            "UPDATE guest_profiles SET last_login_at = ?, last_connected_at = ? WHERE id = ?",
            (timestamp, timestamp, profile_id),
        )


def record_sbox_login(profile_id: int, logged_in_at: int | None = None) -> None:
    if profile_id <= 0:
        return
    timestamp = int(time.time()) if logged_in_at is None else int(logged_in_at)
    with get_db() as conn:
        conn.execute(
            "UPDATE sbox_profiles SET last_login_at = ? WHERE id = ?",
            (timestamp, profile_id),
        )


def get_or_create_sbox_profile(steam_id: str, display_name: str) -> dict[str, Any]:
    normalized_steam_id = str(steam_id or "").strip()
    if not re.fullmatch(r"[0-9]{1,20}", normalized_steam_id) or int(normalized_steam_id) <= 0:
        raise ValueError("Invalid s&box Steam ID")

    username = "".join(character for character in str(display_name or "") if character.isprintable())
    username = username.strip()[:32] or f"Player_{normalized_steam_id[-4:]}"

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT id FROM sbox_profiles WHERE steam_id = ?",
            (normalized_steam_id,),
        ).fetchone()

        if existing:
            profile_id = int(existing["id"])
            conn.execute(
                "UPDATE sbox_profiles SET username = ? WHERE id = ?",
                (username, profile_id),
            )
        else:
            now = int(time.time())
            cursor = conn.execute(
                """
                INSERT INTO sbox_profiles (steam_id, username, created_at)
                VALUES (?, ?, ?)
                """,
                (normalized_steam_id, username, now),
            )
            new_profile_id = cursor.lastrowid
            if new_profile_id is None:
                raise RuntimeError("Failed to create s&box profile")
            profile_id = new_profile_id

        profile = conn.execute(
            "SELECT id, username, gems, inventory_json, inventory_slots FROM sbox_profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if not profile:
            raise RuntimeError("Failed to load s&box profile")

    return {
        "id": int(profile["id"]),
        "username": str(profile["username"]),
        "gems": max(0, int(profile["gems"])),
        "inventory": parse_inventory_json(profile["inventory_json"]),
        "inventory_slots": max(1, int(profile["inventory_slots"] or 20)),
    }


def get_guest_profile_gems(profile_id: int) -> int:
    if profile_id <= 0:
        return 0

    with get_db() as conn:
        row = conn.execute("SELECT gems FROM guest_profiles WHERE id = ?", (profile_id,)).fetchone()

    if not row:
        return 0

    try:
        return max(0, int(row["gems"]))
    except Exception:
        return 0


def get_guest_profile_inventory_slots(profile_id: int, default: int = 20) -> int:
    if profile_id <= 0:
        return default
    with get_db() as conn:
        row = conn.execute("SELECT inventory_slots FROM guest_profiles WHERE id = ?", (profile_id,)).fetchone()
    if not row or row["inventory_slots"] is None:
        return default
    try:
        return int(row["inventory_slots"])
    except Exception:
        return default


def set_guest_profile_inventory_slots(profile_id: int, slots: int) -> None:
    if profile_id <= 0:
        return
    try:
        slots_val = max(1, int(slots))
    except Exception:
        return
    with get_db() as conn:
        conn.execute(
            "UPDATE guest_profiles SET inventory_slots = ? WHERE id = ?",
            (slots_val, profile_id),
        )


def set_guest_profile_gems(profile_id: int, gems: int) -> None:
    if profile_id <= 0:
        return

    with get_db() as conn:
        conn.execute("UPDATE guest_profiles SET gems = ? WHERE id = ?", (max(0, int(gems)), profile_id))


def get_guest_profile_inventory(profile_id: int) -> dict[str, int]:
    if profile_id <= 0:
        return {}

    with get_db() as conn:
        row = conn.execute("SELECT inventory_json FROM guest_profiles WHERE id = ?", (profile_id,)).fetchone()

    if not row:
        return {}

    return parse_inventory_json(row["inventory_json"])


def set_guest_profile_inventory(profile_id: int, inventory: dict[str, int]) -> None:
    if profile_id <= 0:
        return

    with get_db() as conn:
        conn.execute(
            "UPDATE guest_profiles SET inventory_json = ? WHERE id = ?",
            (serialize_inventory_json(inventory), profile_id),
        )


def get_sbox_profile_gems(profile_id: int) -> int:
    if profile_id <= 0:
        return 0
    with get_db() as conn:
        row = conn.execute("SELECT gems FROM sbox_profiles WHERE id = ?", (profile_id,)).fetchone()
    if not row:
        return 0
    try:
        return max(0, int(row["gems"]))
    except Exception:
        return 0


def get_sbox_profile_inventory_slots(profile_id: int, default: int = 20) -> int:
    if profile_id <= 0:
        return default
    with get_db() as conn:
        row = conn.execute("SELECT inventory_slots FROM sbox_profiles WHERE id = ?", (profile_id,)).fetchone()
    if not row or row["inventory_slots"] is None:
        return default
    try:
        return int(row["inventory_slots"])
    except Exception:
        return default


def set_sbox_profile_inventory_slots(profile_id: int, slots: int) -> None:
    if profile_id <= 0:
        return
    try:
        slots_val = max(1, int(slots))
    except Exception:
        return
    with get_db() as conn:
        conn.execute(
            "UPDATE sbox_profiles SET inventory_slots = ? WHERE id = ?",
            (slots_val, profile_id),
        )


def set_sbox_profile_gems(profile_id: int, gems: int) -> None:
    if profile_id <= 0:
        return
    with get_db() as conn:
        conn.execute(
            "UPDATE sbox_profiles SET gems = ? WHERE id = ?",
            (max(0, int(gems)), profile_id),
        )


def get_sbox_profile_inventory(profile_id: int) -> dict[str, int]:
    if profile_id <= 0:
        return {}
    with get_db() as conn:
        row = conn.execute("SELECT inventory_json FROM sbox_profiles WHERE id = ?", (profile_id,)).fetchone()
    if not row:
        return {}
    return parse_inventory_json(row["inventory_json"])


def set_sbox_profile_inventory(profile_id: int, inventory: dict[str, int]) -> None:
    if profile_id <= 0:
        return
    with get_db() as conn:
        conn.execute(
            "UPDATE sbox_profiles SET inventory_json = ? WHERE id = ?",
            (serialize_inventory_json(inventory), profile_id),
        )


def purchase_profile_store_item(
    profile_type: str,
    profile_id: int,
    item_type: str,
    item_id: int,
    price: int,
) -> tuple[int, dict[str, int]]:
    return purchase_profile_store_items(
        profile_type,
        profile_id,
        [(item_type, item_id, 1)],
        price,
    )


def purchase_profile_store_items(
    profile_type: str,
    profile_id: int,
    items: list[tuple[str, int, int]],
    price: int,
) -> tuple[int, dict[str, int]]:
    tables = {"user": "users", "guest": "guest_profiles", "sbox": "sbox_profiles"}
    if profile_type not in tables or profile_id <= 0:
        raise LookupError("Profile not found")
    if not items or len(items) > 100:
        raise ValueError("Invalid store bundle")
    if isinstance(price, bool) or price < 0:
        raise ValueError("Invalid store price")

    additions: dict[str, int] = {}
    for item_type, item_id, count in items:
        normalized_type = str(item_type or "").strip().lower()
        if (
            normalized_type not in {"block", "seed"}
            or isinstance(item_id, bool)
            or not isinstance(item_id, int)
            or item_id < 0
            or isinstance(count, bool)
            or not isinstance(count, int)
            or count < 1
            or count > 999
        ):
            raise ValueError("Invalid store bundle item")
        inventory_key = make_inventory_key(normalized_type, item_id)
        additions[inventory_key] = additions.get(inventory_key, 0) + count

    table = tables[profile_type]
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            f"SELECT gems, inventory_json, inventory_slots FROM {table} WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if row is None:
            raise LookupError("Profile not found")

        gems = max(0, int(row["gems"] or 0))
        inventory = parse_inventory_json(row["inventory_json"])
        slots = max(1, int(row["inventory_slots"] or 20))
        if gems < price:
            raise ValueError("You do not have enough gems.")
        new_slots = sum(1 for key in additions if int(inventory.get(key, 0)) == 0)
        if len(inventory) + new_slots > slots:
            raise ValueError("Not enough inventory space. Please free up some inventory slots and try again.")
        for key, count in additions.items():
            if int(inventory.get(key, 0)) + count > 1_000_000_000:
                raise ValueError("You cannot carry any more of this item.")
        for key, count in additions.items():
            inventory[key] = int(inventory.get(key, 0)) + count
        gems -= price
        conn.execute(
            f"UPDATE {table} SET gems = ?, inventory_json = ? WHERE id = ?",
            (gems, serialize_inventory_json(inventory), profile_id),
        )

    return gems, inventory


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"{salt}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split(":", 1)
    except ValueError:
        return False

    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return hmac.compare_digest(digest.hex(), expected)


def create_token(user_id: int, username: str, extra_claims: dict[str, Any] | None = None) -> str:
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": now,
        "exp": now + JWT_EXPIRES_SECONDS,
    }
    if isinstance(extra_claims, dict):
        payload.update(extra_claims)
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def parse_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None

    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except Exception:
        return None
