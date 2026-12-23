export function createGameSoundController() {
  let audioContext = null;
  let loadPromise = null;
  let sounds = {};
  let falloffs = {};
  const decodedBuffers = new Map();
  const fallbackPlayers = new Set();
  const AudioContextConstructor = window.AudioContext || window.webkitAudioContext;

  function getAudioContext() {
    if (!AudioContextConstructor) {
      return null;
    }
    if (!audioContext) {
      audioContext = new AudioContextConstructor();
    }
    return audioContext;
  }

  function unlock() {
    try {
      const context = getAudioContext();
      if (context?.state === "suspended") {
        void context.resume().catch((error) => {
          console.warn("[sound] Could not resume the audio context.", error);
        });
      }
    } catch (error) {
      console.warn("[sound] Could not initialize browser audio.", error);
    }
  }

  async function load() {
    if (!loadPromise) {
      loadPromise = fetch("/api/sounds/library", { cache: "no-store" })
        .then(async (response) => {
          if (!response.ok) {
            throw new Error(`Sound library request failed (${response.status}).`);
          }
          const payload = await response.json();
          sounds = payload?.sounds && typeof payload.sounds === "object"
            ? payload.sounds
            : {};
          falloffs = payload?.falloffs && typeof payload.falloffs === "object"
            ? payload.falloffs
            : {};
          return sounds;
        })
        .catch((error) => {
          loadPromise = null;
          throw error;
        });
    }
    return loadPromise;
  }

  function reload() {
    loadPromise = null;
    return load();
  }

  function loadBuffer(url, context) {
    if (!decodedBuffers.has(url)) {
      const pending = fetch(url, { cache: "force-cache" })
        .then(async (response) => {
          if (!response.ok) {
            throw new Error(`Sound asset request failed (${response.status}).`);
          }
          return response.arrayBuffer();
        })
        .then((data) => context.decodeAudioData(data))
        .catch((error) => {
          decodedBuffers.delete(url);
          throw error;
        });
      decodedBuffers.set(url, pending);
    }
    return decodedBuffers.get(url);
  }

  async function playFallback(url) {
    const audio = new Audio(url);
    fallbackPlayers.add(audio);
    audio.addEventListener("ended", () => fallbackPlayers.delete(audio), { once: true });
    try {
      await audio.play();
    } catch (error) {
      fallbackPlayers.delete(audio);
      throw error;
    }
  }

  async function play(slot, position = null, listenerPosition = position) {
    try {
      if (!loadPromise) {
        await load();
      } else {
        await loadPromise;
      }
      const url = sounds[slot];
      if (typeof url !== "string" || !url) {
        return;
      }

      const context = getAudioContext();
      if (!context) {
        await playFallback(url);
        return;
      }
      if (context.state === "suspended") {
        await context.resume();
      }

      const buffer = await loadBuffer(url, context);
      const source = context.createBufferSource();
      source.buffer = buffer;
      if (position === null) {
        source.connect(context.destination);
      } else {
        const panner = context.createPanner();
        const falloff = falloffs[slot] && typeof falloffs[slot] === "object"
          ? falloffs[slot]
          : {};
        const sourceX = Number(position?.x) || 0;
        const sourceY = Number(position?.y) || 0;
        const listenerX = Number(listenerPosition?.x) || 0;
        const listenerY = Number(listenerPosition?.y) || 0;
        const referenceDistance = Number(falloff.referenceDistanceTiles);
        const rolloffFactor = Number(falloff.rolloffFactor);
        const maxDistance = Number(falloff.maxDistanceTiles);
        panner.panningModel = "HRTF";
        panner.distanceModel = "inverse";
        panner.refDistance = Number.isFinite(referenceDistance) ? referenceDistance : 1;
        panner.maxDistance = Number.isFinite(maxDistance) ? maxDistance : 128;
        panner.rolloffFactor = Number.isFinite(rolloffFactor) ? rolloffFactor : 0.25;
        if (panner.positionX) {
          panner.positionX.value = sourceX - listenerX;
          panner.positionY.value = 0;
          panner.positionZ.value = sourceY - listenerY;
        } else {
          panner.setPosition(sourceX - listenerX, 0, sourceY - listenerY);
        }
        source.connect(panner);
        panner.connect(context.destination);
      }
      source.start();
    } catch (error) {
      console.warn(`[sound] Could not play ${slot}.`, error);
    }
  }

  return { load, reload, unlock, play };
}
