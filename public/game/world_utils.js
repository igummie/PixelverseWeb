import {state} from "./state.js";

export function getDoorLabelAtPlayerTile(world, player, blockDefs) {
  if (!world || !player || !Array.isArray(world.foreground) || !blockDefs) {
    return null;
  }

  const tileX = Math.floor(Number(player.x) + 0.36);
  const tileY = Math.floor(Number(player.y) + 0.46);
  if (!Number.isFinite(tileX) || !Number.isFinite(tileY) ||
      tileX < 0 || tileX >= world.width || tileY < 0 || tileY >= world.height) {
    return null;
  }

  const index = tileY * world.width + tileX;
  const tileId = Number(world.foreground[index] || 0);
  const block = blockDefs.get(tileId);
  const label = String(world.doorConfigs?.[index]?.label || "").trim();
  if (String(block?.BLOCK_TYPE || "").toUpperCase() !== "DOOR_ENTERABLE" || !label) {
    return null;
  }

  return { tileX, tileY, label };
}

export function removeDoorConfigForNonDoorTile(world, index, tileId, blockDefs) {
  const blockType = String(blockDefs.get(Number(tileId))?.BLOCK_TYPE || "").toUpperCase();
  if (blockType === "DOOR_ENTERABLE" || blockType === "DOOR_WALKABLE") {
    return;
  }

  if (world?.doorConfigs) {
    delete world.doorConfigs[index];
  }
}

export function getTreeAtPlayerTile(plantedTrees, player) {
  if (!plantedTrees || typeof plantedTrees.values !== "function" || !player) {
    return null;
  }

  const tileX = Math.floor(Number(player.x) + 0.36);
  const tileY = Math.floor(Number(player.y) + 0.46);
  if (!Number.isFinite(tileX) || !Number.isFinite(tileY)) {
    return null;
  }

  for (const tree of plantedTrees.values()) {
    if (Math.floor(Number(tree?.x)) === tileX && Math.floor(Number(tree?.y)) === tileY) {
      return tree;
    }
  }

  return null;
}

// wrappers around the worldRender instance stored in state
export function isTexture47Block(block) {
  return state.worldRender?.isTexture47Block(block);
}

export function getTexture47IdFromBlock(block) {
  return state.worldRender?.getTexture47IdFromBlock(block);
}

export function getTileIdAtLayer(tileX, tileY, layer = "foreground") {
  return state.worldRender?.getTileIdAtLayer(tileX, tileY, layer);
}

export function sameTexture47Group(tileX, tileY, texture47Id, layer = "foreground") {
  return state.worldRender?.sameTexture47Group(tileX, tileY, texture47Id, layer);
}

export function getTexture47Mask(tileX, tileY, texture47Id, layer = "foreground") {
  return state.worldRender?.getTexture47Mask(tileX, tileY, texture47Id, layer);
}

export function drawConnected47TileToContext(targetContext, block, drawX, drawY, layer = "foreground") {
  return state.worldRender?.drawConnected47TileToContext(targetContext, block, drawX, drawY, layer);
}

export function drawTileToContext(targetContext, tileId, drawX, drawY, layer = "foreground") {
  state.worldRender && state.worldRender.drawTileToContext(targetContext, tileId, drawX, drawY, layer);
}

export function rebuildWorldRenderCache() {
  state.worldRender && state.worldRender.rebuildWorldRenderCache();
}

export function drawWorldViewport(targetContext, cameraX, cameraY, viewportWidth, viewportHeight, zoom) {
  state.worldRender
    && state.worldRender.drawWorldViewport(targetContext, cameraX, cameraY, viewportWidth, viewportHeight, zoom);
}

export function updateWorldRenderTile(tileX, tileY) {
  state.worldRender && state.worldRender.updateWorldRenderTile(tileX, tileY);
}

export function updateWorldRenderTileArea(centerX, centerY) {
  state.worldRender && state.worldRender.updateWorldRenderTileArea(centerX, centerY);
}
