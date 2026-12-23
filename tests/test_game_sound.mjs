import assert from "node:assert/strict";
import test from "node:test";

const destination = { type: "destination" };
const sources = [];
const panners = [];

class FakeAudioContext {
  state = "running";
  destination;

  constructor() {
    this.destination = destination;
  }

  createBufferSource() {
    const source = {
      connections: [],
      connect(target) {
        this.connections.push(target);
      },
      start() {
        this.started = true;
      },
    };
    sources.push(source);
    return source;
  }

  createPanner() {
    const panner = {
      connections: [],
      positionX: { value: 0 },
      positionY: { value: 0 },
      positionZ: { value: 0 },
      connect(target) {
        this.connections.push(target);
      },
    };
    panners.push(panner);
    return panner;
  }

  decodeAudioData() {
    return Promise.resolve({ type: "buffer" });
  }
}

globalThis.window = { AudioContext: FakeAudioContext };
globalThis.fetch = async (url) => {
  if (url === "/api/sounds/library") {
    return {
      ok: true,
      json: async () => ({ sounds: { DeathSound: "/assets/sounds/death.wav" } }),
    };
  }

  return { ok: true, arrayBuffer: async () => new ArrayBuffer(0) };
};

const { createGameSoundController } = await import("../public/game/sound.js");
const gameSound = createGameSoundController();

test("local death sound connects directly to the audio output", async () => {
  await gameSound.play("DeathSound");

  assert.equal(panners.length, 0);
  assert.deepEqual(sources.at(-1).connections, [destination]);
});

test("remote death sound retains positional audio", async () => {
  await gameSound.play("DeathSound", { x: 8, y: 5 }, { x: 3, y: 1 });

  assert.equal(panners.length, 1);
  assert.deepEqual(sources.at(-1).connections, [panners[0]]);
  assert.deepEqual(panners[0].connections, [destination]);
  assert.equal(panners[0].positionX.value, 5);
  assert.equal(panners[0].positionZ.value, 4);
});
