import assert from "node:assert/strict";
import test from "node:test";

import {
  BOUNCE_AIR_STEERING,
  HORIZONTAL_ACCELERATION,
  HORIZONTAL_DECELERATION,
  HORIZONTAL_SPEED,
} from "../public/game/constants.js";
import { advanceHorizontalVelocity } from "../public/game/physics.js";

test("reversing direction brakes momentum before changing direction", () => {
  const afterFirstStep = advanceHorizontalVelocity(
    HORIZONTAL_SPEED,
    -1,
    0.1,
    HORIZONTAL_SPEED,
    HORIZONTAL_ACCELERATION,
    HORIZONTAL_DECELERATION,
  );
  const afterSecondStep = advanceHorizontalVelocity(
    afterFirstStep,
    -1,
    0.1,
    HORIZONTAL_SPEED,
    HORIZONTAL_ACCELERATION,
    HORIZONTAL_DECELERATION,
  );

  assert.equal(afterFirstStep, 3.75);
  assert.equal(afterSecondStep, 0);
});

test("letting go gradually brakes horizontal movement", () => {
  assert.equal(
    advanceHorizontalVelocity(
      HORIZONTAL_SPEED,
      0,
      0.1,
      HORIZONTAL_SPEED,
      HORIZONTAL_ACCELERATION,
      HORIZONTAL_DECELERATION,
    ),
    3.75,
  );
});

test("round bounces retain momentum and allow limited steering while rising", () => {
  assert.equal(
    advanceHorizontalVelocity(
      10,
      0,
      0.1,
      HORIZONTAL_SPEED,
      HORIZONTAL_ACCELERATION,
      HORIZONTAL_DECELERATION,
      BOUNCE_AIR_STEERING,
      true,
    ),
    10,
  );
  assert.equal(
    advanceHorizontalVelocity(
      10,
      -1,
      0.1,
      HORIZONTAL_SPEED,
      HORIZONTAL_ACCELERATION,
      HORIZONTAL_DECELERATION,
      BOUNCE_AIR_STEERING,
      true,
    ),
    9.4375,
  );
});
