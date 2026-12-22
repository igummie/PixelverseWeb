import assert from "node:assert/strict";
import test from "node:test";

import { createWorldRenderController } from "../public/game/world_render.js";

test("occupied walkable doors use their configured alternate atlas texture", () => {
  const originalDocument = globalThis.document;
  globalThis.document = {
    createElement() {
      return {
        getContext() {
          return { drawImage() {}, imageSmoothingEnabled: false };
        },
      };
    },
  };

  try {
    const atlasImage = {};
    const state = {
      world: { width: 1, height: 1, foreground: [69], background: [0] },
      blockDefs: new Map([[
        69,
        {
          BLOCK_TYPE: "DOOR_WALKABLE",
          ATLAS_ID: 0,
          ATLAS_TEXTURE: { x: 16, y: 32, w: 16, h: 16 },
          OCCUPIED_ATLAS_TEXTURE: { x: 32, y: 32, w: 16, h: 16 },
        },
      ]]),
      atlases: new Map([[0, { image: atlasImage }]]),
      texture47: new Map(),
      collider: { width: 0.72, height: 0.92 },
      players: new Map(),
    };
    const renderer = createWorldRenderController({
      state,
      settings: { TILE_SIZE: 16, TEXTURE47_COLS: 8 },
      callbacks: {
        getAnimatedRegularTextureRect: () => null,
        getRegularTextureRect: () => null,
      },
    });

    const inactiveDraws = [];
    renderer.drawWorldViewport(
      { drawImage: (...args) => inactiveDraws.push(args) },
      0,
      0,
      16,
      16,
      1,
    );
    assert.equal(inactiveDraws.some(([image]) => image === atlasImage), false);

    state.players.set("local", {
      x: 0.14,
      y: 0.04,
      renderX: 0.14,
      renderY: 0.04,
    });
    const activeDraws = [];
    renderer.drawWorldViewport(
      { drawImage: (...args) => activeDraws.push(args) },
      0,
      0,
      16,
      16,
      1,
    );
    assert.equal(
      activeDraws.some(([image, x, y]) => image === atlasImage && x === 32 && y === 32),
      true,
    );

    state.world.foreground[0] = 68;
    state.blockDefs.set(68, {
      BLOCK_TYPE: "DOOR_ENTERABLE",
      ATLAS_ID: 0,
      ATLAS_TEXTURE: { x: 16, y: 32, w: 16, h: 16 },
      OCCUPIED_ATLAS_TEXTURE: { x: 32, y: 32, w: 16, h: 16 },
    });
    const enterableDoorDraws = [];
    renderer.drawWorldViewport(
      { drawImage: (...args) => enterableDoorDraws.push(args) },
      0,
      0,
      16,
      16,
      1,
    );
    assert.equal(
      enterableDoorDraws.some(([image, x, y]) => image === atlasImage && x === 32 && y === 32),
      false,
    );

    state.players.clear();
    const clearedDraws = [];
    renderer.drawWorldViewport(
      { drawImage: (...args) => clearedDraws.push(args) },
      0,
      0,
      16,
      16,
      1,
    );
    assert.equal(clearedDraws.some(([image]) => image === atlasImage), false);
  } finally {
    if (originalDocument === undefined) {
      delete globalThis.document;
    } else {
      globalThis.document = originalDocument;
    }
  }
});

test("triggered bounce blocks replace their base texture only during activation", () => {
  const originalDocument = globalThis.document;
  const atlasDraws = [];
  globalThis.document = {
    createElement() {
      return {
        getContext() {
          return {
            drawImage: (...args) => atlasDraws.push(args),
            imageSmoothingEnabled: false,
          };
        },
      };
    },
  };

  try {
    const atlasImage = {};
    const state = {
      world: { width: 1, height: 1, foreground: [73], background: [0] },
      blockDefs: new Map([[
        73,
        {
          BLOCK_TYPE: "BOUNCE",
          ATLAS_ID: "hazards",
          ATLAS_TEXTURE: { x: 64, y: 0, w: 32, h: 32 },
          TRIGGERED_ATLAS_TEXTURE: { x: 64, y: 32, w: 32, h: 32 },
        },
      ]]),
      atlases: new Map([["hazards", { image: atlasImage }]]),
      texture47: new Map(),
      collider: { width: 0.72, height: 0.92 },
      players: new Map(),
      triggeredBlockTiles: new Map([[0, performance.now() + 1000]]),
    };
    const renderer = createWorldRenderController({
      state,
      settings: { TILE_SIZE: 16, TEXTURE47_COLS: 8 },
      callbacks: {
        getAnimatedRegularTextureRect: () => null,
        getRegularTextureRect: () => null,
      },
    });

    renderer.drawWorldViewport(
      { drawImage() {} },
      0,
      0,
      16,
      16,
      1,
    );
    assert.equal(
      atlasDraws.some(([image, x, y]) => image === atlasImage && x === 64 && y === 32),
      true,
    );
    assert.equal(
      atlasDraws.some(([image, x, y]) => image === atlasImage && x === 64 && y === 0),
      false,
    );

    state.triggeredBlockTiles.set(0, performance.now() - 1);
    renderer.drawWorldViewport(
      { drawImage() {} },
      0,
      0,
      16,
      16,
      1,
    );
    assert.equal(
      atlasDraws.some(([image, x, y]) => image === atlasImage && x === 64 && y === 0),
      true,
    );
    assert.equal(state.triggeredBlockTiles.size, 0);
  } finally {
    if (originalDocument === undefined) {
      delete globalThis.document;
    } else {
      globalThis.document = originalDocument;
    }
  }
});
