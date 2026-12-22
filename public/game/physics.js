export function advanceHorizontalVelocity(
  currentVelocity,
  direction,
  deltaSeconds,
  maxSpeed,
  acceleration,
  deceleration,
  steeringScale = 1,
  keepMomentum = false,
) {
  let velocity = currentVelocity;
  const accelerationStep = acceleration * steeringScale * deltaSeconds;
  let accelerated = false;

  if (direction > 0 && velocity < maxSpeed) {
    velocity = Math.min(maxSpeed, velocity + accelerationStep);
    accelerated = true;
  } else if (direction < 0 && velocity > -maxSpeed) {
    velocity = Math.max(-maxSpeed, velocity - accelerationStep);
    accelerated = true;
  }

  if (!accelerated && !keepMomentum && velocity !== 0) {
    const brakingStep = deceleration * deltaSeconds;
    velocity = velocity > brakingStep
      ? velocity - brakingStep
      : velocity < -brakingStep
        ? velocity + brakingStep
        : 0;
  }

  return velocity;
}

export function createPhysicsController({ state, settings }) {
  const { EPSILON } = settings;

  function getForegroundTileId(world, tileX, tileY) {
    if (tileX < 0 || tileY < 0 || tileX >= world.width || tileY >= world.height) {
      return 0;
    }

    const index = tileY * world.width + tileX;

    if (Array.isArray(world.foreground)) {
      return Number(world.foreground[index] || 0);
    }

    if (Array.isArray(world.tiles)) {
      return Number(world.tiles[index] || 0);
    }

    return 0;
  }

  function getBackgroundTileId(world, tileX, tileY) {
    if (tileX < 0 || tileY < 0 || tileX >= world.width || tileY >= world.height) {
      return 0;
    }

    const index = tileY * world.width + tileX;
    if (Array.isArray(world.background)) {
      return Number(world.background[index] || 0);
    }

    return 0;
  }

  function hasWorldAccess(world) {
    const worldLock = world.worldLock ?? state.worldLock;
    if (!worldLock || worldLock.publicAccess === true) {
      return true;
    }

    const localPlayer = state.players?.get?.(state.selfId);
    const worldRole = String(localPlayer?.worldRole || "").toLowerCase();
    return worldRole === "owner" || worldRole === "admin";
  }

  function getCollisionKind(tileId, world, tileX, tileY) {
    if (!tileId) {
      return null;
    }

    const block = state.blockDefs.get(tileId);
    const blockType = String(block?.BLOCK_TYPE || "SOLID").toUpperCase();

    if (blockType === "BACKGROUND" || blockType === "DECO" || blockType === "DOOR_ENTERABLE") {
      return null;
    }

    if (blockType === "DOOR_WALKABLE") {
      const index = tileY * world.width + tileX;
      return world.doorConfigs?.[index]?.walkable === true || hasWorldAccess(world)
        ? null
        : "solid";
    }

    if (blockType === "PLATFORM") {
      return "platform";
    }

    return "solid";
  }

  function getCollisionKindAt(world, tileX, tileY) {
    const foregroundKind = getCollisionKind(
      getForegroundTileId(world, tileX, tileY),
      world,
      tileX,
      tileY,
    );
    if (foregroundKind) {
      return foregroundKind;
    }

    return getCollisionKind(
      getBackgroundTileId(world, tileX, tileY),
      world,
      tileX,
      tileY,
    );
  }

  function resolveHorizontal(world, oldX, oldY, proposedX) {
    const width = state.collider.width;
    const height = state.collider.height;
    let x = proposedX;

    const top = oldY;
    const bottom = oldY + height - EPSILON;
    const startY = Math.floor(top);
    const endY = Math.floor(bottom);

    if (proposedX > oldX) {
      const firstTileX = Math.floor(oldX + width - EPSILON);
      const lastTileX = Math.floor(proposedX + width - EPSILON);
      for (let tileX = firstTileX; tileX <= lastTileX; tileX += 1) {
        let blocked = false;
        for (let tileY = startY; tileY <= endY; tileY += 1) {
          if (getCollisionKindAt(world, tileX, tileY) === "solid") {
            blocked = true;
            break;
          }
        }
        if (blocked) {
          x = Math.min(x, tileX - width);
          break;
        }
      }
    } else if (proposedX < oldX) {
      const firstTileX = Math.floor(oldX);
      const lastTileX = Math.floor(proposedX);
      for (let tileX = firstTileX; tileX >= lastTileX; tileX -= 1) {
        let blocked = false;
        for (let tileY = startY; tileY <= endY; tileY += 1) {
          if (getCollisionKindAt(world, tileX, tileY) === "solid") {
            blocked = true;
            break;
          }
        }
        if (blocked) {
          x = Math.max(x, tileX + 1);
          break;
        }
      }
    }

    if (x < 0) {
      x = 0;
    }

    const maxX = world.width - width;
    if (x > maxX) {
      x = maxX;
    }

    return x;
  }

  function resolveVertical(world, currentX, oldY, proposedY, currentVelocityY) {
    const width = state.collider.width;
    const height = state.collider.height;
    let y = proposedY;
    let vy = currentVelocityY;
    let onGround = false;

    const left = currentX + EPSILON;
    const right = currentX + width - EPSILON;
    const startX = Math.floor(left);
    const endX = Math.floor(right);

    if (proposedY > oldY) {
      const oldBottom = oldY + height;
      const newBottom = proposedY + height;

      let collideTop = null;

      for (let tileX = startX; tileX <= endX; tileX += 1) {
        const startY = Math.floor(oldBottom - EPSILON);
        const endY = Math.floor(newBottom - EPSILON);

        for (let tileY = startY; tileY <= endY; tileY += 1) {
          const kind = getCollisionKindAt(world, tileX, tileY);

          if (!kind) {
            continue;
          }

          const tileTop = tileY;
          const crossedTop = oldBottom <= tileTop + 0.05 && newBottom >= tileTop;

          if (kind === "solid" && crossedTop) {
            collideTop = collideTop === null ? tileTop : Math.min(collideTop, tileTop);
          }

          if (kind === "platform" && crossedTop) {
            collideTop = collideTop === null ? tileTop : Math.min(collideTop, tileTop);
          }
        }
      }

      if (collideTop !== null) {
        y = collideTop - height;
        vy = 0;
        onGround = true;
      }
    } else if (proposedY < oldY) {
      const oldTop = oldY;
      const newTop = proposedY;

      let collideBottom = null;

      for (let tileX = startX; tileX <= endX; tileX += 1) {
        const startY = Math.floor(newTop);
        const endY = Math.floor(oldTop);

        for (let tileY = startY; tileY <= endY; tileY += 1) {
          const kind = getCollisionKindAt(world, tileX, tileY);

          if (kind !== "solid") {
            continue;
          }

          const tileBottom = tileY + 1;
          const crossedBottom = oldTop >= tileBottom - 0.05 && newTop <= tileBottom;
          if (crossedBottom) {
            collideBottom = collideBottom === null ? tileBottom : Math.max(collideBottom, tileBottom);
          }
        }
      }

      if (collideBottom !== null) {
        y = collideBottom;
        vy = 0;
      }
    }

    if (y < 0) {
      y = 0;
      vy = 0;
    }

    const maxY = world.height - height;
    if (y > maxY) {
      y = maxY;
      vy = 0;
      onGround = true;
    }

    return { y, vy, onGround };
  }

  return {
    getForegroundTileId,
    getBackgroundTileId,
    getCollisionKind,
    getCollisionKindAt,
    resolveHorizontal,
    resolveVertical,
  };
}
