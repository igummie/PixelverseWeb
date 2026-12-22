import assert from "node:assert/strict";
import test from "node:test";

import { getTreeAtPlayerTile } from "../public/game/world_utils.js";

test("tree info resolves only while the player occupies the tree tile", () => {
  const tree = { id: "tree", x: 1, y: 0 };
  const plantedTrees = new Map([["1:0", tree]]);

  assert.equal(getTreeAtPlayerTile(plantedTrees, { x: 0.7, y: 0 }), tree);
  assert.equal(getTreeAtPlayerTile(plantedTrees, { x: 0.25, y: 0 }), null);
  assert.equal(getTreeAtPlayerTile(plantedTrees, { x: 0.7, y: 1 }), null);
});
