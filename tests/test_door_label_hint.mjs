import assert from "node:assert/strict";
import test from "node:test";

import {
  getDoorLabelAtPlayerTile,
  removeDoorConfigForNonDoorTile,
} from "../public/game/world_utils.js";

test("door labels show only on the occupied tile and only when configured", () => {
  const world = {
    width: 2,
    height: 1,
    foreground: [0, 68],
    doorConfigs: { 1: { label: "  Main Entry  " } },
  };
  const blockDefs = new Map([
    [68, { BLOCK_TYPE: "DOOR_ENTERABLE" }],
  ]);

  assert.equal(getDoorLabelAtPlayerTile(world, { x: 0.4, y: 0 }, blockDefs), null);
  assert.deepEqual(
    getDoorLabelAtPlayerTile(world, { x: 0.7, y: 0 }, blockDefs),
    { tileX: 1, tileY: 0, label: "Main Entry" },
  );

  world.doorConfigs[1].label = "  ";
  assert.equal(getDoorLabelAtPlayerTile(world, { x: 0.7, y: 0 }, blockDefs), null);
});

test("tile updates remove door configs when a door is replaced by a non-door", () => {
  const world = {
    width: 1,
    height: 1,
    foreground: [68],
    doorConfigs: { 0: { label: "Main Entry" } },
  };
  const blockDefs = new Map([
    [0, { BLOCK_TYPE: "AIR" }],
    [68, { BLOCK_TYPE: "DOOR_ENTERABLE" }],
    [69, { BLOCK_TYPE: "DOOR_WALKABLE" }],
  ]);

  removeDoorConfigForNonDoorTile(world, 0, 0, blockDefs);
  assert.equal(world.doorConfigs[0], undefined);

  world.doorConfigs[0] = { label: "Main Entry" };
  removeDoorConfigForNonDoorTile(world, 0, 69, blockDefs);
  assert.deepEqual(world.doorConfigs[0], { label: "Main Entry" });
});
