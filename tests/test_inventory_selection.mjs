import assert from "node:assert/strict";
import test from "node:test";

import { createInventoryController } from "../public/game/inventory.js";
import { state } from "../public/game/state.js";

test("depleted seeds and blocks clear selection without choosing another item", () => {
  const inventory = createInventoryController({
    getItemDropSprite: () => null,
  });

  state.selectedItemId = 12;
  state.selectedItemType = "seed";
  inventory.applyInventorySnapshot([
    { itemId: 12, itemType: "seed", count: 1 },
    { itemId: 68, itemType: "block", count: 2 },
  ]);
  assert.equal(state.selectedItemId, 12);

  inventory.applyInventorySnapshot([
    { itemId: 68, itemType: "block", count: 2 },
  ]);
  assert.equal(state.selectedItemId, -1);

  state.selectedItemId = 68;
  state.selectedItemType = "block";
  inventory.applyInventorySnapshot([
    { itemId: 68, itemType: "block", count: 1 },
  ]);
  assert.equal(state.selectedItemId, 68);

  inventory.applyInventorySnapshot([]);
  assert.equal(state.selectedItemId, -1);
});
