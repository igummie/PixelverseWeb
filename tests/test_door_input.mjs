import assert from "node:assert/strict";
import test from "node:test";

import { TILE_SIZE } from "../public/game/constants.js";
import { createInputController } from "../public/game/input_controller.js";

test("left-clicking a door in wrench mode opens its wrench without breaking it", () => {
  const documentListeners = new Map();
  const canvasListeners = new Map();
  const windowListeners = new Map();
  const sentMessages = [];
  let openedDoor = null;
  let wrenchOpen = false;
  let intervalStarted = false;

  globalThis.document = {
    addEventListener: (type, handler) => documentListeners.set(type, handler),
  };
  globalThis.window = {
    addEventListener: (type, handler) => windowListeners.set(type, handler),
    setInterval: () => {
      intervalStarted = true;
      return 1;
    },
    clearInterval: () => {},
  };

  const canvas = {
    addEventListener: (type, handler) => canvasListeners.set(type, handler),
  };
  const state = {
    world: { width: 2, height: 2 },
    worldEditOverlay: true,
    camera: { x: 0, y: 0, zoom: 1 },
    mouse: { x: TILE_SIZE / 2, y: TILE_SIZE / 2 },
  };
  const controller = createInputController({
    state,
    screens: { game: { classList: { contains: () => true } } },
    canvas,
    constants: { CAMERA_ZOOM_STEP: 0.1, BUILD_BREAK_ACTION_INTERVAL_MS: 150 },
    actions: {
      pauseMenu: { isPauseMenuOpen: () => false },
      handleWorldTileClick: () => false,
      handleDoorTileClick: (x, y) => {
        openedDoor = { x, y };
        wrenchOpen = true;
        return true;
      },
      isDoorWrenchOpen: () => wrenchOpen,
      sendWs: (message) => sentMessages.push(message),
    },
  });
  controller.bindControls();

  canvasListeners.get("mousedown")({
    button: 0,
    preventDefault() {},
  });

  assert.deepEqual(openedDoor, { x: 0, y: 0 });
  assert.deepEqual(sentMessages, []);
  assert.equal(intervalStarted, false);

  delete globalThis.document;
  delete globalThis.window;
  assert.ok(documentListeners.has("keydown"));
  assert.ok(windowListeners.has("blur"));
});
