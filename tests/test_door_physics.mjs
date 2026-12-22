import assert from "node:assert/strict";
import test from "node:test";

import { createPhysicsController } from "../public/game/physics.js";

test("enterable doors do not collide and walkable doors respect access and their per-tile setting", () => {
  const state = {
    blockDefs: new Map([
      [68, { BLOCK_TYPE: "DOOR_ENTERABLE" }],
      [69, { BLOCK_TYPE: "DOOR_WALKABLE" }],
    ]),
    selfId: "local",
    players: new Map([["local", { id: "local", worldRole: "player" }]]),
  };
  const physics = createPhysicsController({
    state,
    settings: { EPSILON: 0.0001 },
  });
  const world = {
    width: 3,
    height: 1,
    foreground: [68, 69, 69],
    background: [0, 0, 0],
    worldLock: { publicAccess: false },
    doorConfigs: {
      1: { walkable: false },
      2: { walkable: true },
    },
  };

  assert.equal(physics.getCollisionKindAt(world, 0, 0), null);
  assert.equal(physics.getCollisionKindAt(world, 1, 0), "solid");
  assert.equal(physics.getCollisionKindAt(world, 2, 0), null);

  state.players.set("local", { id: "local", worldRole: "admin" });
  assert.equal(physics.getCollisionKindAt(world, 1, 0), null);

  state.players.set("local", { id: "local", worldRole: "player" });
  world.worldLock.publicAccess = true;
  assert.equal(physics.getCollisionKindAt(world, 1, 0), null);

  world.worldLock = null;
  assert.equal(physics.getCollisionKindAt(world, 1, 0), null);
});

test("walkable-door setting grants passage to players without world access", () => {
  const state = {
    blockDefs: new Map([[69, { BLOCK_TYPE: "DOOR_WALKABLE" }]]),
    selfId: "local",
    players: new Map([["local", { id: "local", worldRole: "player" }]]),
  };
  const physics = createPhysicsController({
    state,
    settings: { EPSILON: 0.0001 },
  });
  const world = {
    width: 1,
    height: 1,
    foreground: [69],
    background: [0],
    worldLock: { publicAccess: false },
    doorConfigs: { 0: { walkable: true } },
  };

  assert.equal(physics.getCollisionKindAt(world, 0, 0), null);
});

test("horizontal collision sweeps across every tile crossed by a bounce impulse", () => {
  const state = {
    collider: { width: 0.72, height: 0.92 },
    blockDefs: new Map([[1, { BLOCK_TYPE: "SOLID" }]]),
  };
  const physics = createPhysicsController({
    state,
    settings: { EPSILON: 0.0001 },
  });
  const world = {
    width: 6,
    height: 2,
    foreground: [0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    background: new Array(12).fill(0),
  };

  assert.equal(physics.resolveHorizontal(world, 0, 0, 3), 2 - state.collider.width);
  assert.equal(physics.resolveHorizontal(world, 4, 0, 0), 3);
});
