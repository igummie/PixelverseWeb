from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any


PLAYER_MAX_HEALTH = 100.0
PLAYER_HEALTH_REGEN_DELAY_SECONDS = 3.0
PLAYER_HEALTH_REGEN_PER_SECOND = 15.0
PLAYER_DAMAGE_INVINCIBILITY_SECONDS = 0.2
PLAYER_BOUNCE_RETRIGGER_SECONDS = 0.2
PLAYER_COLLIDER_WIDTH = 0.72
PLAYER_COLLIDER_HEIGHT = 0.92
PLAYER_GRAVITY = 28.0
DEFAULT_HURT_DAMAGE = 10
DEFAULT_BOUNCE_STRENGTH = 1.0
PLAYER_HAZARD_CONTACT_EPSILON = 0.05

HAZARD_BLOCK_TYPES = {"DEATH", "HURT", "BURN", "BOUNCE", "BOUNCE_ROUND"}
_NON_SOLID_BLOCK_TYPES = {"BACKGROUND", "DECO", "DOOR_ENTERABLE"}


@dataclass(frozen=True)
class PlayerHazardContact:
    block_type: str
    tile_x: int
    tile_y: int
    sound_type: str
    damage: float
    velocity_x: float
    velocity_y: float

    @property
    def key(self) -> str:
        return f"{self.block_type}:{self.tile_x}:{self.tile_y}"


def initialize_player_health(player: dict[str, Any], now: float) -> None:
    player["health"] = PLAYER_MAX_HEALTH
    player["_health_last_damage_at"] = now
    player["_health_last_update_at"] = now
    player["_health_invincible_until"] = now
    player["_hazard_bounce_last_triggered_at"] = float("-inf")


def should_trigger_player_bounce(player: dict[str, Any], now: float) -> bool:
    last_triggered_at = _finite_number(
        player.get("_hazard_bounce_last_triggered_at"),
        float("-inf"),
    )
    if now - last_triggered_at < PLAYER_BOUNCE_RETRIGGER_SECONDS:
        return False

    player["_hazard_bounce_last_triggered_at"] = now
    return True


def regenerate_player_health(player: dict[str, Any], now: float) -> bool:
    previous_health = _bounded_health(player.get("health", PLAYER_MAX_HEALTH))
    last_damage_at = _finite_number(player.get("_health_last_damage_at"), now)
    last_update_at = _finite_number(player.get("_health_last_update_at"), now)
    regeneration_start = max(last_update_at, last_damage_at + PLAYER_HEALTH_REGEN_DELAY_SECONDS)
    regeneration_elapsed = max(0.0, now - regeneration_start)

    next_health = min(
        PLAYER_MAX_HEALTH,
        previous_health + regeneration_elapsed * PLAYER_HEALTH_REGEN_PER_SECOND,
    )
    player["health"] = next_health
    player["_health_last_update_at"] = now
    return int(previous_health) != int(next_health)


def apply_player_hazard_damage(
    player: dict[str, Any],
    damage: float,
    now: float,
) -> bool:
    invincible_until = _finite_number(player.get("_health_invincible_until"), float("-inf"))
    if now < invincible_until:
        return False

    health = _bounded_health(player.get("health", PLAYER_MAX_HEALTH))
    applied_damage = max(0.0, _finite_number(damage, 0.0))
    player["health"] = max(0.0, health - applied_damage)
    player["_health_last_damage_at"] = now
    player["_health_last_update_at"] = now
    player["_health_invincible_until"] = now + PLAYER_DAMAGE_INVINCIBILITY_SECONDS
    return True


def find_player_hazard_contact(
    world: dict[str, Any],
    blocks_by_id: dict[int, dict[str, Any]],
    previous_x: float,
    previous_y: float,
    x: float,
    y: float,
    *,
    can_pass_world_doors: bool = False,
    noclip_enabled: bool = False,
) -> PlayerHazardContact | None:
    width = int(world.get("width", 0))
    height = int(world.get("height", 0))
    if noclip_enabled or width <= 0 or height <= 0:
        return None

    start_x = previous_x + PLAYER_COLLIDER_WIDTH / 2
    start_y = previous_y + PLAYER_COLLIDER_HEIGHT / 2
    end_x = x + PLAYER_COLLIDER_WIDTH / 2
    end_y = y + PLAYER_COLLIDER_HEIGHT / 2
    half_width = PLAYER_COLLIDER_WIDTH / 2
    half_height = PLAYER_COLLIDER_HEIGHT / 2

    min_tile_x = max(
        0,
        math.ceil(min(start_x, end_x) - 1 - half_width - PLAYER_HAZARD_CONTACT_EPSILON),
    )
    max_tile_x = min(
        width - 1,
        math.floor(max(start_x, end_x) + half_width + PLAYER_HAZARD_CONTACT_EPSILON),
    )
    min_tile_y = max(
        0,
        math.ceil(min(start_y, end_y) - 1 - half_height - PLAYER_HAZARD_CONTACT_EPSILON),
    )
    max_tile_y = min(
        height - 1,
        math.floor(max(start_y, end_y) + half_height + PLAYER_HAZARD_CONTACT_EPSILON),
    )
    candidates: list[tuple[float, PlayerHazardContact]] = []

    for tile_y in range(min_tile_y, max_tile_y + 1):
        for tile_x in range(min_tile_x, max_tile_x + 1):
            block = _active_block_at(world, blocks_by_id, tile_x, tile_y, can_pass_world_doors)
            if block is None:
                continue

            block_type = str(block.get("BLOCK_TYPE", "")).strip().upper()
            if block_type not in HAZARD_BLOCK_TYPES:
                continue

            swept_contact = _segment_rect_contact(
                start_x,
                start_y,
                end_x,
                end_y,
                tile_x - half_width,
                tile_y - half_height,
                tile_x + 1 + half_width,
                tile_y + 1 + half_height,
            )
            touching_normal = _current_player_tile_contact(x, y, tile_x, tile_y)
            if touching_normal is not None:
                progress = swept_contact[0] if swept_contact is not None else 1.0
                normal_x, normal_y = touching_normal
                impact_x = end_x
                impact_y = end_y
            elif swept_contact is not None:
                progress, normal_x, normal_y = swept_contact
                impact_x = start_x + (end_x - start_x) * progress
                impact_y = start_y + (end_y - start_y) * progress
            else:
                continue

            if block_type == "BOUNCE" and normal_y > -0.5:
                continue

            if block_type == "DEATH":
                damage = PLAYER_MAX_HEALTH
                velocity_x = 0.0
                velocity_y = 0.0
            elif block_type in {"HURT", "BURN"}:
                configured_damage = (
                    block.get("DAMAGE", block.get("BURN_DAMAGE"))
                    if block_type == "HURT"
                    else block.get("BURN_DAMAGE", block.get("DAMAGE"))
                )
                damage = _bounded_stat(
                    configured_damage,
                    DEFAULT_HURT_DAMAGE,
                    1.0,
                    PLAYER_MAX_HEALTH,
                )
                bounce_strength = block.get("BOUNCE_STRENGTH")
                if bounce_strength is None:
                    velocity_x = 0.0
                    velocity_y = 0.0
                else:
                    velocity_x, velocity_y = _radial_bounce_velocity(
                        bounce_strength,
                        tile_x,
                        tile_y,
                        impact_x,
                        impact_y,
                        normal_x,
                        normal_y,
                    )
            else:
                strength = _bounded_stat(
                    block.get("BOUNCE_STRENGTH"),
                    DEFAULT_BOUNCE_STRENGTH,
                    0.0,
                    100.0,
                )
                if block_type == "BOUNCE":
                    direction_x, direction_y = 0.0, -1.0
                    speed = _bounce_speed(strength)
                    velocity_x = direction_x * speed
                    velocity_y = direction_y * speed
                else:
                    velocity_x, velocity_y = _radial_bounce_velocity(
                        strength,
                        tile_x,
                        tile_y,
                        impact_x,
                        impact_y,
                        normal_x,
                        normal_y,
                    )

                damage = 0.0

            candidates.append(
                (
                    progress,
                    PlayerHazardContact(
                        block_type,
                        tile_x,
                        tile_y,
                        _hazard_sound_type(block, block_type),
                        damage,
                        velocity_x,
                        velocity_y,
                    ),
                )
            )

    return min(candidates, key=lambda candidate: candidate[0])[1] if candidates else None


def _hazard_sound_type(block: dict[str, Any], block_type: str) -> str:
    if block_type in {"HURT", "BURN"}:
        field, choices, default = "HURT_SOUND_TYPE", {"burn", "magic"}, "burn"
    elif block_type == "DEATH":
        field, choices, default = "DEATH_SOUND_TYPE", {"sting", "explosion"}, "sting"
    else:
        field, choices, default = "BOUNCE_SOUND_TYPE", {"boing", "spring"}, "boing"

    sound_type = str(block.get(field, default)).strip().lower()
    return sound_type if sound_type in choices else default


def _current_player_tile_contact(
    x: float,
    y: float,
    tile_x: int,
    tile_y: int,
) -> tuple[float, float] | None:
    half_width = PLAYER_COLLIDER_WIDTH / 2
    half_height = PLAYER_COLLIDER_HEIGHT / 2
    center_x = x + half_width
    center_y = y + half_height
    min_x = tile_x - half_width
    min_y = tile_y - half_height
    max_x = tile_x + 1 + half_width
    max_y = tile_y + 1 + half_height
    epsilon = PLAYER_HAZARD_CONTACT_EPSILON

    if (
        center_x < min_x - epsilon
        or center_x > max_x + epsilon
        or center_y < min_y - epsilon
        or center_y > max_y + epsilon
    ):
        return None

    nearest = min(
        (
            (abs(center_y - min_y), 0.0, -1.0),
            (abs(center_x - min_x), -1.0, 0.0),
            (abs(max_x - center_x), 1.0, 0.0),
            (abs(max_y - center_y), 0.0, 1.0),
        ),
        key=lambda edge: edge[0],
    )
    return nearest[1], nearest[2]


def _radial_bounce_velocity(
    strength: Any,
    tile_x: int,
    tile_y: int,
    impact_x: float,
    impact_y: float,
    fallback_x: float,
    fallback_y: float,
) -> tuple[float, float]:
    direction_x = impact_x - (tile_x + 0.5)
    direction_y = impact_y - (tile_y + 0.5)
    length = math.hypot(direction_x, direction_y)
    if length <= 1e-9:
        direction_x, direction_y = fallback_x, fallback_y
        length = math.hypot(direction_x, direction_y)
    if length <= 1e-9:
        return 0.0, 0.0

    speed = _bounce_speed(_bounded_stat(strength, 0.0, 0.0, 200.0))
    return direction_x / length * speed, direction_y / length * speed


def _active_block_at(
    world: dict[str, Any],
    blocks_by_id: dict[int, dict[str, Any]],
    tile_x: int,
    tile_y: int,
    can_pass_world_doors: bool,
) -> dict[str, Any] | None:
    index = tile_y * int(world["width"]) + tile_x
    foreground_id = _read_tile_id(world.get("foreground"), index)
    background_id = _read_tile_id(world.get("background"), index)
    foreground = blocks_by_id.get(foreground_id)

    if foreground_id and foreground is None:
        return None
    if foreground is not None:
        foreground_type = str(foreground.get("BLOCK_TYPE", "")).strip().upper()
        passable_door = False
        if foreground_type == "DOOR_WALKABLE":
            configs = world.get("door_configs", {})
            config = configs.get(index, configs.get(str(index), {})) if isinstance(configs, dict) else {}
            passable_door = can_pass_world_doors or (
                isinstance(config, dict) and config.get("walkable") is True
            )
        if foreground_type not in _NON_SOLID_BLOCK_TYPES and not passable_door:
            return foreground

    return blocks_by_id.get(background_id) if background_id else None


def _read_tile_id(layer: Any, index: int) -> int:
    if not isinstance(layer, (list, tuple)) or index < 0 or index >= len(layer):
        return 0
    try:
        return max(0, int(layer[index]))
    except (TypeError, ValueError, OverflowError):
        return 0


def _segment_rect_contact(
    start_x: float,
    start_y: float,
    end_x: float,
    end_y: float,
    min_x: float,
    min_y: float,
    max_x: float,
    max_y: float,
) -> tuple[float, float, float] | None:
    enter = 0.0
    leave = 1.0
    normal_x = 0.0
    normal_y = 0.0

    for start, delta, minimum, maximum, axis in (
        (start_x, end_x - start_x, min_x, max_x, "x"),
        (start_y, end_y - start_y, min_y, max_y, "y"),
    ):
        if abs(delta) <= 1e-12:
            if start < minimum or start > maximum:
                return None
            continue

        near = (minimum - start) / delta
        far = (maximum - start) / delta
        if near > far:
            near, far = far, near
        if near > enter:
            enter = near
            if axis == "x":
                normal_x, normal_y = (-1.0 if delta > 0 else 1.0), 0.0
            else:
                normal_x, normal_y = 0.0, (-1.0 if delta > 0 else 1.0)
        leave = min(leave, far)
        if enter > leave:
            return None

    if leave < 0 or enter > 1:
        return None

    progress = max(0.0, enter)
    if enter <= 0 and min_x <= start_x <= max_x and min_y <= start_y <= max_y:
        nearest = min(
            (
                (abs(start_x - min_x), -1.0, 0.0),
                (abs(max_x - start_x), 1.0, 0.0),
                (abs(start_y - min_y), 0.0, -1.0),
                (abs(max_y - start_y), 0.0, 1.0),
            ),
            key=lambda edge: edge[0],
        )
        normal_x, normal_y = nearest[1], nearest[2]
    return progress, normal_x, normal_y


def _bounded_health(value: Any) -> float:
    return min(PLAYER_MAX_HEALTH, max(0.0, _finite_number(value, PLAYER_MAX_HEALTH)))


def _bounded_stat(value: Any, default: float, minimum: float, maximum: float) -> float:
    return min(maximum, max(minimum, _finite_number(value, default)))


def _bounce_speed(height_tiles: float) -> float:
    return math.sqrt(2.0 * PLAYER_GRAVITY * height_tiles)


def _finite_number(value: Any, default: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return parsed if math.isfinite(parsed) else default
