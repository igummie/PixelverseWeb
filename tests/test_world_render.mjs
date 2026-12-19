import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../public/game/world_render.js", import.meta.url), "utf8");
const { createWorldRenderController } = await import(
  `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`
);

test("large worlds render and cache only visible chunks", () => {
  const previousDocument = globalThis.document;
  const canvases = [];
  const tileDraws = [];
  const tileCoordinates = [];
  let viewportDraws = 0;
  globalThis.document = {
    createElement(tagName) {
      assert.equal(tagName, "canvas");
      const context = {
        imageSmoothingEnabled: true,
        drawImage(...args) {
          tileDraws.push(args);
        },
      };
      const canvas = {
        width: 0,
        height: 0,
        getContext() {
          return context;
        },
      };
      canvases.push(canvas);
      return canvas;
    },
  };

  try {
    const worldWidth = 512;
    const worldHeight = 488;
    const foreground = new Array(worldWidth * worldHeight).fill(0);
    foreground[20 * worldWidth + 20] = 1;
    const state = {
      world: {
        width: worldWidth,
        height: worldHeight,
        foreground,
        background: new Array(worldWidth * worldHeight).fill(0),
      },
      blockDefs: new Map([[1, { ATLAS_ID: "test", ATLAS_TEXTURE: { x: 0, y: 0, w: 32, h: 32 } }]]),
      atlases: new Map([["test", { image: {} }]]),
      texture47: new Map(),
    };
    const renderer = createWorldRenderController({
      state,
      settings: { TILE_SIZE: 32, TEXTURE47_COLS: 16 },
      callbacks: {
        getRegularTextureRect(block, tileX, tileY) {
          tileCoordinates.push([tileX, tileY]);
          return block.ATLAS_TEXTURE;
        },
      },
    });

    renderer.rebuildWorldRenderCache();
    assert.equal(canvases.length, 0);

    const viewport = { drawImage() { viewportDraws += 1; } };
    renderer.drawWorldViewport(viewport, 0, 0, 800, 600, 1);
    assert.equal(canvases.length, 4);
    assert.ok(canvases.every((canvas) => canvas.width <= 512 && canvas.height <= 512));
    assert.ok(tileCoordinates.some(([tileX, tileY]) => tileX === 20 && tileY === 20));
    assert.ok(tileDraws.some((args) => args[5] === 128 && args[6] === 128));

    renderer.drawWorldViewport(viewport, 0, 0, 800, 600, 1);
    assert.equal(canvases.length, 4);
    assert.equal(viewportDraws, 8);

    renderer.updateWorldRenderTile(0, 0);
    renderer.drawWorldViewport(viewport, 0, 0, 800, 600, 1);
    assert.equal(canvases.length, 5);
  } finally {
    if (previousDocument === undefined) {
      delete globalThis.document;
    } else {
      globalThis.document = previousDocument;
    }
  }
});
