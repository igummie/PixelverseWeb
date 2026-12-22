import assert from "node:assert/strict";
import test from "node:test";

import { TILE_SIZE } from "../public/game/constants.js";
import { createInputController } from "../public/game/input_controller.js";

test("holding place while dragging places blocks and plants seeds on each tile", () => {
  const documentListeners = new Map();
  const canvasListeners = new Map();
  const sentMessages = [];
  let intervalCallback = null;
  let selectedItemType = "block";

  globalThis.document = {
    addEventListener: (type, handler) => documentListeners.set(type, handler),
  };
  globalThis.window = {
    addEventListener() {},
    setInterval: (callback) => {
      intervalCallback = callback;
      return 1;
    },
    clearInterval: () => {
      intervalCallback = null;
    },
  };

  const canvas = {
    addEventListener: (type, handler) => canvasListeners.set(type, handler),
    getBoundingClientRect: () => ({ left: 0, top: 0 }),
  };
  const controller = createInputController({
    state: {
      world: { width: 4, height: 1 },
      camera: { x: 0, y: 0, zoom: 1 },
      mouse: { x: 0, y: 0 },
      pinatas: new Map(),
    },
    screens: { game: { classList: { contains: () => true } } },
    canvas,
    constants: { CAMERA_ZOOM_STEP: 0.1, BUILD_BREAK_ACTION_INTERVAL_MS: 150 },
    actions: {
      pauseMenu: { isPauseMenuOpen: () => false },
      handleWorldTileClick: () => false,
      handleDoorTileClick: () => false,
      isDoorWrenchOpen: () => false,
      isCreativeEnabled: () => false,
      getSelectedInventoryItem: () => ({
        itemType: selectedItemType,
        itemId: selectedItemType === "block" ? 18 : 12,
      }),
      sendWs: (message) => sentMessages.push(message),
    },
  });
  controller.bindControls();

  const movePointerToTile = (x) => {
    canvasListeners.get("mousemove")({
      clientX: x * TILE_SIZE + TILE_SIZE / 2,
      clientY: TILE_SIZE / 2,
    });
  };
  movePointerToTile(0);
  canvasListeners.get("mousedown")({ button: 2, preventDefault() {} });
  movePointerToTile(1);
  intervalCallback();
  selectedItemType = "seed";
  movePointerToTile(2);
  intervalCallback();

  assert.deepEqual(sentMessages, [
    { type: "set_tile", action: "place", x: 0, y: 0, tile: 18, itemType: "block", itemId: 18 },
    { type: "set_tile", action: "place", x: 1, y: 0, tile: 18, itemType: "block", itemId: 18 },
    { type: "plant_seed", x: 2, y: 0, seedId: 12 },
  ]);

  documentListeners.get("mouseup")({ button: 2 });
  delete globalThis.document;
  delete globalThis.window;
});
