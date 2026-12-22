export function createWorldRenderController({ state, settings, callbacks }) {
  const { TILE_SIZE, TEXTURE47_COLS } = settings;
  const { getAnimatedRegularTextureRect, getRegularTextureRect } = callbacks;
  const CHUNK_SIZE_TILES = 16;
  const MAX_CACHED_CHUNKS = 48;
  const chunkCache = new Map();

  function isTexture47Block(block) {
    return !!getTexture47IdFromBlock(block);
  }

  function getTexture47IdFromBlock(block) {
    const explicitId = String(block?.TEXTURE47_ID || "").trim().toLowerCase();
    if (explicitId) {
      return explicitId;
    }

    // Backward compatibility: legacy Texture47 blocks used string ATLAS_ID directly.
    if (block?.ATLAS_TEXTURE && typeof block.ATLAS_TEXTURE === "object") {
      return "";
    }

    const legacyId = String(block?.ATLAS_ID || "").trim().toLowerCase();
    if (legacyId) {
      return legacyId;
    }

    return "";
  }

  function getTileIdAtLayer(tileX, tileY, layer = "foreground") {
    if (!state.world || tileX < 0 || tileY < 0 || tileX >= state.world.width || tileY >= state.world.height) {
      return 0;
    }

    const index = tileY * state.world.width + tileX;
    if (layer === "background") {
      return Number(state.world.background?.[index] || 0);
    }
    return Number(state.world.foreground?.[index] || 0);
  }

  function sameTexture47Group(tileX, tileY, texture47Id, layer = "foreground") {
    const neighborId = getTileIdAtLayer(tileX, tileY, layer);
    if (neighborId === 0) {
      return false;
    }

    const neighborBlock = state.blockDefs.get(neighborId);
    return !!neighborBlock && getTexture47IdFromBlock(neighborBlock) === texture47Id;
  }

  function getTexture47Mask(tileX, tileY, texture47Id, layer = "foreground") {
    const north = sameTexture47Group(tileX, tileY - 1, texture47Id, layer);
    const east = sameTexture47Group(tileX + 1, tileY, texture47Id, layer);
    const south = sameTexture47Group(tileX, tileY + 1, texture47Id, layer);
    const west = sameTexture47Group(tileX - 1, tileY, texture47Id, layer);

    const northEast = north && east && sameTexture47Group(tileX + 1, tileY - 1, texture47Id, layer);
    const southEast = south && east && sameTexture47Group(tileX + 1, tileY + 1, texture47Id, layer);
    const southWest = south && west && sameTexture47Group(tileX - 1, tileY + 1, texture47Id, layer);
    const northWest = north && west && sameTexture47Group(tileX - 1, tileY - 1, texture47Id, layer);

    let mask = 0;
    if (north) mask |= 2;
    if (east) mask |= 16;
    if (south) mask |= 64;
    if (west) mask |= 8;
    if (northEast) mask |= 1;
    if (southEast) mask |= 32;
    if (southWest) mask |= 128;
    if (northWest) mask |= 4;

    return mask;
  }

  function drawConnected47TileToContext(
    targetContext,
    block,
    drawX,
    drawY,
    layer = "foreground",
    tileXOverride = null,
    tileYOverride = null,
  ) {
    if (!state.world || !isTexture47Block(block)) {
      return false;
    }

    const texture47Id = getTexture47IdFromBlock(block);
    const texture47 = state.texture47.get(texture47Id);
    if (!texture47?.image) {
      return false;
    }

    const tileX = Number.isInteger(tileXOverride) ? tileXOverride : Math.floor(drawX / TILE_SIZE);
    const tileY = Number.isInteger(tileYOverride) ? tileYOverride : Math.floor(drawY / TILE_SIZE);
    const mask = getTexture47Mask(tileX, tileY, texture47Id, layer);
    const variants = texture47.maskVariants.get(mask) || texture47.maskVariants.get(255) || [texture47.fallbackIndex];
    const hash = Math.abs((tileX * 73856093) ^ (tileY * 19349663));
    const variantIndex = variants[hash % variants.length];
    const atlasColumns = Number.isInteger(texture47.columns) && texture47.columns > 0
      ? texture47.columns
      : TEXTURE47_COLS;

    const sourceX = (variantIndex % atlasColumns) * texture47.tileWidth;
    const sourceY = Math.floor(variantIndex / atlasColumns) * texture47.tileHeight;

    targetContext.drawImage(
      texture47.renderImage || texture47.image,
      sourceX,
      sourceY,
      texture47.tileWidth,
      texture47.tileHeight,
      drawX,
      drawY,
      TILE_SIZE,
      TILE_SIZE,
    );

    return true;
  }

  function drawTileToContext(
    targetContext,
    tileId,
    drawX,
    drawY,
    layer = "foreground",
    tileXOverride = null,
    tileYOverride = null,
  ) {
    const block = state.blockDefs.get(tileId);
    if (!block) {
      return;
    }

    if (drawConnected47TileToContext(
      targetContext,
      block,
      drawX,
      drawY,
      layer,
      tileXOverride,
      tileYOverride,
    )) {
      return;
    }

    const atlas = state.atlases.get(block.ATLAS_ID);
    if (!atlas || !atlas.image) {
      return;
    }

    const tileX = Number.isInteger(tileXOverride) ? tileXOverride : Math.floor(drawX / TILE_SIZE);
    const tileY = Number.isInteger(tileYOverride) ? tileYOverride : Math.floor(drawY / TILE_SIZE);
    let tex = null;
    if (typeof getRegularTextureRect === "function") {
      tex = getRegularTextureRect(block, tileX, tileY, performance.now());
    }
    const tileIndex = state.world ? tileY * state.world.width + tileX : -1;
    const triggeredUntil = layer === "foreground" && tileIndex >= 0
      ? state.triggeredBlockTiles?.get(tileIndex)
      : null;
    const blockType = String(block.BLOCK_TYPE || "").trim().toUpperCase();
    const triggeredTexture = triggeredUntil > performance.now() &&
        (blockType === "BOUNCE" || blockType === "BOUNCE_ROUND")
      ? block.TRIGGERED_ATLAS_TEXTURE
      : null;
    if (triggeredTexture &&
        Number.isFinite(triggeredTexture.x) && Number.isFinite(triggeredTexture.y) &&
        Number.isFinite(triggeredTexture.w) && Number.isFinite(triggeredTexture.h)) {
      tex = triggeredTexture;
    }
    if (!tex) {
      tex = getAnimatedRegularTextureRect(block, performance.now()) || block.ATLAS_TEXTURE;
    }
    if (!tex) {
      return;
    }

    targetContext.drawImage(
      atlas.image,
      tex.x,
      tex.y,
      tex.w,
      tex.h,
      drawX,
      drawY,
      TILE_SIZE,
      TILE_SIZE,
    );
  }

  function rebuildWorldRenderCache() {
    if (!state.world) {
      chunkCache.clear();
      return;
    }

    chunkCache.clear();
  }

  function chunkKey(chunkX, chunkY) {
    return `${chunkX}:${chunkY}`;
  }

  function renderChunk(chunkX, chunkY) {
    const startTileX = chunkX * CHUNK_SIZE_TILES;
    const startTileY = chunkY * CHUNK_SIZE_TILES;
    const widthTiles = Math.min(CHUNK_SIZE_TILES, state.world.width - startTileX);
    const heightTiles = Math.min(CHUNK_SIZE_TILES, state.world.height - startTileY);
    const chunkCanvas = document.createElement("canvas");
    chunkCanvas.width = widthTiles * TILE_SIZE;
    chunkCanvas.height = heightTiles * TILE_SIZE;
    const chunkContext = chunkCanvas.getContext("2d");
    chunkContext.imageSmoothingEnabled = false;

    for (let localY = 0; localY < heightTiles; localY += 1) {
      for (let localX = 0; localX < widthTiles; localX += 1) {
        const tileX = startTileX + localX;
        const tileY = startTileY + localY;
        const index = tileY * state.world.width + tileX;
        const drawX = localX * TILE_SIZE;
        const drawY = localY * TILE_SIZE;
        const backgroundTile = Number(state.world.background?.[index] || 0);
        const foregroundTile = Number(state.world.foreground?.[index] || 0);

        if (backgroundTile !== 0) {
          drawTileToContext(chunkContext, backgroundTile, drawX, drawY, "background", tileX, tileY);
        }
        if (foregroundTile !== 0) {
          drawTileToContext(chunkContext, foregroundTile, drawX, drawY, "foreground", tileX, tileY);
        }
      }
    }

    return { canvas: chunkCanvas, widthTiles, heightTiles };
  }

  function getChunk(chunkX, chunkY) {
    const key = chunkKey(chunkX, chunkY);
    let chunk = chunkCache.get(key);
    if (chunk) {
      chunkCache.delete(key);
      chunkCache.set(key, chunk);
      return chunk;
    }

    chunk = renderChunk(chunkX, chunkY);
    chunkCache.set(key, chunk);
    while (chunkCache.size > MAX_CACHED_CHUNKS) {
      chunkCache.delete(chunkCache.keys().next().value);
    }
    return chunk;
  }

  function getOccupiedDoorTiles() {
    const occupiedTiles = new Set();
    const collider = state.collider;
    if (!state.world || !collider || !state.players) {
      return occupiedTiles;
    }

    for (const player of state.players.values()) {
      const playerX = Number.isFinite(player.renderX) ? player.renderX : player.x;
      const playerY = Number.isFinite(player.renderY) ? player.renderY : player.y;
      if (!Number.isFinite(playerX) || !Number.isFinite(playerY)) {
        continue;
      }

      const tileX = Math.floor(playerX + collider.width / 2);
      const tileY = Math.floor(playerY + collider.height / 2);
      if (tileX >= 0 && tileY >= 0 && tileX < state.world.width && tileY < state.world.height) {
        occupiedTiles.add(tileY * state.world.width + tileX);
      }
    }

    return occupiedTiles;
  }

  function drawOccupiedDoors(targetContext, cameraX, cameraY, viewLeft, viewTop, viewRight, viewBottom, zoom) {
    const occupiedTiles = getOccupiedDoorTiles();
    if (occupiedTiles.size === 0) {
      return;
    }

    const startTileX = Math.floor(viewLeft / TILE_SIZE);
    const startTileY = Math.floor(viewTop / TILE_SIZE);
    const endTileX = Math.min(state.world.width - 1, Math.floor((viewRight - 1) / TILE_SIZE));
    const endTileY = Math.min(state.world.height - 1, Math.floor((viewBottom - 1) / TILE_SIZE));
    for (let tileY = startTileY; tileY <= endTileY; tileY += 1) {
      for (let tileX = startTileX; tileX <= endTileX; tileX += 1) {
        const index = tileY * state.world.width + tileX;
        if (!occupiedTiles.has(index)) {
          continue;
        }

        const tileId = Number(state.world.foreground?.[index] || 0);
        const block = state.blockDefs.get(tileId);
        const tex = block?.OCCUPIED_ATLAS_TEXTURE;
        if (String(block?.BLOCK_TYPE || "").toUpperCase() !== "DOOR_WALKABLE" ||
            !tex || !Number.isFinite(tex.x) || !Number.isFinite(tex.y) ||
            !Number.isFinite(tex.w) || !Number.isFinite(tex.h)) {
          continue;
        }

        const atlas = state.atlases.get(block.ATLAS_ID);
        if (!atlas?.image) {
          continue;
        }

        targetContext.drawImage(
          atlas.image,
          tex.x,
          tex.y,
          tex.w,
          tex.h,
          (tileX * TILE_SIZE - cameraX) * zoom,
          (tileY * TILE_SIZE - cameraY) * zoom,
          TILE_SIZE * zoom,
          TILE_SIZE * zoom,
        );
      }
    }
  }

  function expireTriggeredBlockTextures(now) {
    if (!(state.triggeredBlockTiles instanceof Map) || state.triggeredBlockTiles.size === 0) {
      return;
    }

    for (const [index, expiresAt] of state.triggeredBlockTiles) {
      if (expiresAt <= now) {
        state.triggeredBlockTiles.delete(index);
        const tileX = index % state.world.width;
        const tileY = Math.floor(index / state.world.width);
        updateWorldRenderTile(tileX, tileY);
      }
    }
  }

  function drawWorldViewport(targetContext, cameraX, cameraY, viewportWidth, viewportHeight, zoom) {
    if (!state.world || !(zoom > 0) || !(viewportWidth > 0) || !(viewportHeight > 0)) {
      return;
    }

    const chunkSizePixels = CHUNK_SIZE_TILES * TILE_SIZE;
    const worldWidthPixels = state.world.width * TILE_SIZE;
    const worldHeightPixels = state.world.height * TILE_SIZE;
    const viewLeft = Math.max(0, cameraX);
    const viewTop = Math.max(0, cameraY);
    const viewRight = Math.min(worldWidthPixels, cameraX + viewportWidth / zoom + 2);
    const viewBottom = Math.min(worldHeightPixels, cameraY + viewportHeight / zoom + 2);
    if (viewRight <= viewLeft || viewBottom <= viewTop) {
      return;
    }

    expireTriggeredBlockTextures(performance.now());

    const startChunkX = Math.floor(viewLeft / chunkSizePixels);
    const startChunkY = Math.floor(viewTop / chunkSizePixels);
    const endChunkX = Math.floor((viewRight - 1) / chunkSizePixels);
    const endChunkY = Math.floor((viewBottom - 1) / chunkSizePixels);

    for (let chunkY = startChunkY; chunkY <= endChunkY; chunkY += 1) {
      for (let chunkX = startChunkX; chunkX <= endChunkX; chunkX += 1) {
        const chunk = getChunk(chunkX, chunkY);
        const worldX = chunkX * chunkSizePixels;
        const worldY = chunkY * chunkSizePixels;
        targetContext.drawImage(
          chunk.canvas,
          (worldX - cameraX) * zoom,
          (worldY - cameraY) * zoom,
          chunk.widthTiles * TILE_SIZE * zoom,
          chunk.heightTiles * TILE_SIZE * zoom,
        );
      }
    }

    drawOccupiedDoors(
      targetContext,
      cameraX,
      cameraY,
      viewLeft,
      viewTop,
      viewRight,
      viewBottom,
      zoom,
    );
  }

  function updateWorldRenderTile(tileX, tileY) {
    if (!state.world || tileX < 0 || tileY < 0 || tileX >= state.world.width || tileY >= state.world.height) {
      return;
    }

    const chunkX = Math.floor(tileX / CHUNK_SIZE_TILES);
    const chunkY = Math.floor(tileY / CHUNK_SIZE_TILES);
    chunkCache.delete(chunkKey(chunkX, chunkY));
  }

  function updateWorldRenderTileArea(centerX, centerY) {
    for (let y = centerY - 1; y <= centerY + 1; y += 1) {
      for (let x = centerX - 1; x <= centerX + 1; x += 1) {
        updateWorldRenderTile(x, y);
      }
    }
  }

  return {
    isTexture47Block,
    getTexture47IdFromBlock,
    getTileIdAtLayer,
    sameTexture47Group,
    getTexture47Mask,
    drawConnected47TileToContext,
    drawTileToContext,
    rebuildWorldRenderCache,
    drawWorldViewport,
    updateWorldRenderTile,
    updateWorldRenderTileArea,
  };
}
