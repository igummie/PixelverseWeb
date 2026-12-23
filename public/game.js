import {
  BUILD_BREAK_ACTION_INTERVAL_MS,
  BOUNCE_AIR_STEERING,
  CAMERA_EDGE_INSET,
  CAMERA_ZOOM_STEP,
  CHAT_BUBBLE_FADE_MS,
  CHAT_BUBBLE_LIFETIME_MS,
  CHAT_DRAWER_HANDLE_PEEK,
  CHAT_INPUT_PANEL_HEIGHT,
  CHAT_LOG_DRAWER_HEIGHT,
  INVENTORY_DRAWER_HEIGHT,
  INVENTORY_DRAWER_HANDLE_PEEK,
  CRACK_ATLAS_COLUMNS,
  CRACK_ATLAS_ROWS,
  CRACK_ATLAS_SRCS,
  DEBUG_INFO_REFRESH_MS,
  DEBUG_PING_INTERVAL_MS,
  DEFAULT_TEXTURE47_VALID_MASKS,
  EPSILON,
  GEM_ATLAS_ID,
  GEM_BOB_AMPLITUDE_VARIANCE_PX,
  GEM_BOB_BASE_AMPLITUDE_PX,
  GEM_BOB_BASE_SPEED,
  GEM_BOB_SPEED_VARIANCE,
  GEM_TILE_SIZE,
  GEM_VALUE_TO_FRAME,
  GRAVITY,
  HORIZONTAL_ACCELERATION,
  HORIZONTAL_DECELERATION,
  HORIZONTAL_SPEED,
  ITEM_DROP_MIN_SIZE_PX,
  ITEM_DROP_SCALE,
  JUMP_SPEED,
  MAX_CAMERA_ZOOM,
  MAX_CHAT_LOG_LINES,
  MAX_FALL_SPEED,
  LEAVE_TEXT_FADE_MS,
  MIN_CAMERA_ZOOM,
  REMOTE_PLAYER_INTERP_SPEED,
  REMOTE_PLAYER_SNAP_DISTANCE,
  REMOTE_PLAYER_EXTRAPOLATE_BASE_MS,
  REMOTE_PLAYER_EXTRAPOLATE_MAX_MS,
  REMOTE_PLAYER_MAX_EXTRAPOLATE_SPEED,
  SELF_TELEPORT_SNAP_DISTANCE,
  SELF_RECONCILE_SNAP_DISTANCE,
  TEXTURE47_COLS,
  TEXTURE47_ROWS,
  TILE_SIZE,
} from "./game/constants.js";
import {
  clearAuthSession,
  getGuestDeviceId,
  isGuestUser,
  loadAuthSession,
  saveAuthSession,
} from "./game/session.js";
import { getGemDrawSizeForValue, getGemFrameForValue } from "./game/gems.js";
import { createHudController } from "./game/hud.js";
import { createChatDebugController } from "./game/chat_debug.js";
import { createChatBubblesController } from "./game/chat_bubbles.js";
import { createPauseMenuController } from "./game/pause_menu.js";
import { createInputController } from "./game/input_controller.js";
import { createWorldDropsController } from "./game/world_drops.js";
import { createDamageOverlayController } from "./game/damage_overlay.js";
import { advanceHorizontalVelocity, createPhysicsController } from "./game/physics.js";
import { createWorldRenderController } from "./game/world_render.js";
import { state } from "./game/state.js";
import * as utils from "./game/utils.js";
import { createInventoryController } from "./game/inventory.js";
import * as worldUtils from "./game/world_utils.js";
import { createAssetsLoaderController } from "./game/assets_loader.js";
import { createNetworkClientController } from "./game/network_client.js";
import { createAuthWorldFlowController } from "./game/auth_world_flow.js";
import { createGameSoundController } from "./game/sound.js";

const screens = {
  main: document.getElementById("mainScreen"),
  login: document.getElementById("loginScreen"),
  loading: document.getElementById("loadingScreen"),
  world: document.getElementById("worldScreen"),
  game: document.getElementById("gameScreen"),
};
console.log("[game] screens mapping:", {
  main: screens.main && screens.main.id,
  login: screens.login && screens.login.id,
  loading: screens.loading && screens.loading.id,
  world: screens.world && screens.world.id,
  game: screens.game && screens.game.id,
});

const playBtn = document.getElementById("playBtn");
const backToMainBtn = document.getElementById("backToMainBtn");
const loginBtn = document.getElementById("loginBtn");
const registerBtn = document.getElementById("registerBtn");
const guestBtn = document.getElementById("guestBtn");
const usernameInput = document.getElementById("usernameInput");
const passwordInput = document.getElementById("passwordInput");
const loginError = document.getElementById("loginError");
const loadingStatus = document.getElementById("loadingStatus");

const welcomeText = document.getElementById("welcomeText");
const worldListEl = document.getElementById("worldList");
const worldCountEl = document.getElementById("worldCount");
const worldInput = document.getElementById("worldInput");
const joinWorldBtn = document.getElementById("joinWorldBtn");
const refreshWorldsBtn = document.getElementById("refreshWorldsBtn");
const logoutBtn = document.getElementById("logoutBtn");
const worldError = document.getElementById("worldError");
const mainError = document.getElementById("mainError");

const gameStatus = document.getElementById("gameStatus");
const gemCount = document.getElementById("gemCount");
const healthText = document.getElementById("healthText");
const healthFill = document.getElementById("healthFill");
const blockSelect = null;
const itemSelectHud = null;
const blockTypeInfo = null;
const zoomLevel = null;
const chatToggleBtn = document.getElementById("chatToggleBtn");
const chatDrawerHandle = document.getElementById("chatDrawerHandle");
const chatDrawer = document.getElementById("chatDrawer");
const chatLogPanel = document.getElementById("chatLogPanel");
const chatLog = document.getElementById("chatLog");
const worldChatLog = document.getElementById("worldChatLog");
const worldChatDrawerHandle = document.getElementById("worldChatDrawerHandle");
const worldChatDrawer = document.getElementById("worldChatDrawer");
const loadingChatLog = document.getElementById("loadingChatLog");
const loadingChatDrawerHandle = document.getElementById("loadingChatDrawerHandle");
const loadingChatDrawer = document.getElementById("loadingChatDrawer");
const chatInputPanel = document.getElementById("chatInputPanel");
const chatInput = document.getElementById("chatInput");
const inventoryDrawerHandle = document.getElementById("inventoryDrawerHandle");
const inventoryDrawer = document.getElementById("inventoryDrawer");
const inventoryGrid = document.getElementById("inventoryGrid");
const inventorySelectedInfo = document.getElementById("inventorySelectedInfo");
const debugOverlay = document.getElementById("debugOverlay");
const debugInfo = document.getElementById("debugInfo");
const debugGridToggle = document.getElementById("debugGridToggle");
const debugHitboxesToggle = document.getElementById("debugHitboxesToggle");
const debugCreativeToggle = document.getElementById("debugCreativeToggle");
const debugPingToolsToggle = document.getElementById("debugPingToolsToggle");
const debugNetSimPanel = document.getElementById("debugNetSimPanel");
const debugNetSimStats = document.getElementById("debugNetSimStats");
const debugSimPingInput = document.getElementById("debugSimPingInput");
const debugSimJitterInput = document.getElementById("debugSimJitterInput");
const debugSimLossInput = document.getElementById("debugSimLossInput");
const debugInventorySlotsInput = document.getElementById("debugInventorySlotsInput");
const creativeHud = document.getElementById("creativeHud");
const creativeSelectedLabel = document.getElementById("creativeSelectedLabel");
const creativeChooseItemBtn = document.getElementById("creativeChooseItemBtn");
const creativeItemModal = document.getElementById("creativeItemModal");
const creativeItemModalGrid = document.getElementById("creativeItemModalGrid");
const creativeItemSearchInput = document.getElementById("creativeItemSearchInput");
const creativeItemModalCloseBtn = document.getElementById("creativeItemModalCloseBtn");
const pauseOverlay = document.getElementById("pauseOverlay");
const pauseWorldName = document.getElementById("pauseWorldName");
const pausePlayerCount = document.getElementById("pausePlayerCount");
const pauseWorldCreated = document.getElementById("pauseWorldCreated");
const pauseWorldBio = document.getElementById("pauseWorldBio");
const pauseExitWorldBtn = document.getElementById("pauseExitWorldBtn");
const pauseRespawnBtn = document.getElementById("pauseRespawnBtn");
const pauseOptionsBtn = document.getElementById("pauseOptionsBtn");
const skinColorInput = document.getElementById("skinColorInput");
const pauseStoreBtn = document.getElementById("pauseStoreBtn");
const storeOverlay = document.getElementById("storeOverlay");
const storeCloseBtn = document.getElementById("storeCloseBtn");
const storeGemCount = document.getElementById("storeGemCount");
const storeStatus = document.getElementById("storeStatus");
const storeGrid = document.getElementById("storeGrid");
const storeEmpty = document.getElementById("storeEmpty");
const storeDetail = document.getElementById("storeDetail");
const storeDetailTitle = document.getElementById("storeDetailTitle");
const storeDetailThumbnail = document.getElementById("storeDetailThumbnail");
const storeShopDescription = document.getElementById("storeShopDescription");
const storeDetailDescription = document.getElementById("storeDetailDescription");
const storeDetailContents = document.getElementById("storeDetailContents");
const storeDetailPrice = document.getElementById("storeDetailPrice");
const storeDetailBuyBtn = document.getElementById("storeDetailBuyBtn");
const storeDetailBackBtn = document.getElementById("storeDetailBackBtn");
const storeDetailNevermindBtn = document.getElementById("storeDetailNevermindBtn");
const lootRewardDialog = document.getElementById("lootRewardDialog");
const lootRewardName = document.getElementById("lootRewardName");
const lootRewardContents = document.getElementById("lootRewardContents");
const lootRewardCloseBtn = document.getElementById("lootRewardCloseBtn");
const playerPlaceholderImage = new Image();
playerPlaceholderImage.src = "/assets/sprites/player_placeholder.png";
const tintedPlayerSpriteCache = new Map();
const pauseLogoutBtn = document.getElementById("pauseLogoutBtn");
const pauseBackBtn = document.getElementById("pauseBackBtn");
const gameHud = document.getElementById("gameHud");
const worldLockToolbar = document.getElementById("worldLockToolbar");
const worldLockStatus = document.getElementById("worldLockStatus");
const placeWorldLockBtn = document.getElementById("placeWorldLockBtn");
const worldLockSettingsOverlay = document.getElementById("worldLockSettingsOverlay");
const worldLockSettingsClose = document.getElementById("worldLockSettingsClose");
const worldLockPublicAccess = document.getElementById("worldLockPublicAccess");
const worldLockPlayerSelect = document.getElementById("worldLockPlayerSelect");
const worldLockGrantBtn = document.getElementById("worldLockGrantBtn");
const worldLockAdminList = document.getElementById("worldLockAdminList");
const worldLockSettingsError = document.getElementById("worldLockSettingsError");
const doorWrenchOverlay = document.getElementById("doorWrenchOverlay");
const doorWrenchClose = document.getElementById("doorWrenchClose");
const doorEnterableFields = document.getElementById("doorEnterableFields");
const doorWalkableFields = document.getElementById("doorWalkableFields");
const doorIdInput = document.getElementById("doorIdInput");
const doorLabelInput = document.getElementById("doorLabelInput");
const doorTargetWorldInput = document.getElementById("doorTargetWorldInput");
const doorTargetIdInput = document.getElementById("doorTargetIdInput");
const doorWalkableInput = document.getElementById("doorWalkableInput");
const doorWrenchPermission = document.getElementById("doorWrenchPermission");
const doorWrenchError = document.getElementById("doorWrenchError");
const doorWrenchSave = document.getElementById("doorWrenchSave");
const doorWrenchCancel = document.getElementById("doorWrenchCancel");
let activeDoorWrenchTile = null;
const newsOverlay = document.getElementById("newsOverlay");
const newsBody = document.getElementById("newsBody");
const newsActions = document.getElementById("newsActions");

function escapeNewsHtml(value) {
  return String(value ?? "").replace(/[&<>\"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  })[character]);
}

function renderNewsMarkdown(markdown) {
  let html = escapeNewsHtml(markdown);
  html = html.replace(/!\[([^\]]*)\]\((\/assets\/(?:news|atlases)\/[a-zA-Z0-9._/-]+)\)(?:\{width=(\d{1,3}%|\d+px|auto);align=(left|center|right)\})?/g, (_, alt, src, width = "100%", align = "center") => `<img alt="${alt}" src="${src}" class="newsMarkdownImage imageAlign-${align}" style="width:${width}">`);
  html = html.replace(/^### (.*)$/gm, "<h3>$1</h3>")
    .replace(/^## (.*)$/gm, "<h2>$1</h2>")
    .replace(/^# (.*)$/gm, "<h1>$1</h1>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>");
  return html.split(/\n{2,}/).map((block) => {
    const trimmed = block.trim();
    return /^<(h[1-3]|img)/.test(trimmed) ? trimmed : `<p>${trimmed.replace(/\n/g, "<br>")}</p>`;
  }).join("");
}

function showNewsWidget(news) {
  if (!newsOverlay || !news || !String(news.markdown || "").trim()) return;
  const colorPattern = /^#[0-9a-f]{6}(?:[0-9a-f]{2})?$/i;
  newsOverlay.querySelector(".newsCard").style.backgroundColor = colorPattern.test(news.background || "")
    ? news.background
    : "#f4eee2";
  newsOverlay.querySelector(".newsCard").style.borderColor = colorPattern.test(news.border || "")
    ? news.border
    : "#e6b35a";
  newsOverlay.querySelector(".newsCard").style.color = colorPattern.test(news.textColor || "")
    ? news.textColor
    : "#26353b";
  newsBody.innerHTML = renderNewsMarkdown(news.markdown || "");
  const label = escapeNewsHtml(news.buttonLabel || "Continue");
  newsActions.innerHTML = news.buttonAction === "link" && /^(?:https?:\/\/|\/)[^\s<>\"]+$/i.test(news.buttonUrl || "")
    ? `<a class="newsActionButton" href="${escapeNewsHtml(news.buttonUrl)}" target="_blank" rel="noopener">${label}</a>`
    : `<button class="newsActionButton" type="button">${label}</button>`;
  newsActions.querySelector("button")?.addEventListener("click", () => newsOverlay.classList.add("hidden"));
  newsOverlay.classList.remove("hidden");
}

const canvas = document.getElementById("game");
const ctx = canvas.getContext("2d");
ctx.imageSmoothingEnabled = false;

const RECONNECT_INTERVAL_MS = 3000; // try every 3 seconds per new requirement
const MAX_RECONNECT_ATTEMPTS = 5;

// state object and various helpers have been split into modules to keep
// the main bundle lightweight.  See game/state.js and game/utils.js for
// implementations.


// Remove any `bundleReload` query param after a forced reload to keep the URL clean.
(function cleanBundleReloadParam() {
  try {
    const url = new URL(window.location.href);
    if (url.searchParams.has("bundleReload")) {
      url.searchParams.delete("bundleReload");
      const newUrl = `${url.pathname}${url.search || ""}${url.hash || ""}`;
      window.history.replaceState(null, "", newUrl);
    }
  } catch (e) {
    // ignore
  }
})();

const worldDrops = createWorldDropsController({
  state,
  settings: {
    GEM_BOB_BASE_AMPLITUDE_PX,
    GEM_BOB_AMPLITUDE_VARIANCE_PX,
    GEM_BOB_BASE_SPEED,
    GEM_BOB_SPEED_VARIANCE,
  },
});

const damageOverlay = createDamageOverlayController({
  state,
  ctx,
  canvas,
  settings: {
    TILE_SIZE,
  },
});

const physics = createPhysicsController({
  state,
  settings: {
    EPSILON,
  },
});

const worldRender = createWorldRenderController({
  state,
  settings: {
    TILE_SIZE,
    TEXTURE47_COLS,
  },
  callbacks: {
    getAnimatedRegularTextureRect: utils.getAnimatedRegularTextureRect,
    getRegularTextureRect: utils.getRegularTextureRect, // handles variants + animation/base
  },
});
// expose the controller on state so helpers (world_utils) can reach its methods.
state.worldRender = worldRender;

const assetsLoader = createAssetsLoaderController({
  state,
  settings: {
    TILE_SIZE,
    CRACK_ATLAS_SRCS,
    CRACK_ATLAS_COLUMNS,
    CRACK_ATLAS_ROWS,
    TEXTURE47_COLS,
    TEXTURE47_ROWS,
    DEFAULT_TEXTURE47_VALID_MASKS,
  },
  elements: {
    itemSelectHud,
    blockSelect,
    blockTypeInfo,
  },
  callbacks: {
    requestJson,
    isTexture47Block: worldUtils.isTexture47Block,
    getTexture47IdFromBlock: worldUtils.getTexture47IdFromBlock,
    blockHasRegularAnimation: utils.blockHasRegularAnimation,
    rebuildWorldRenderCache: worldUtils.rebuildWorldRenderCache,
  },
});

// inventory controller needs to exist before various UI helpers are used
const inventory = createInventoryController({
  getItemDropSprite: assetsLoader.getItemDropSprite,
  // sendWs will be registered later once the function is available
  itemSelectHud,
  inventoryGrid,
  inventorySelectedInfo,
  blockSelect,
  blockTypeInfo,
});

let pendingSessionClaim = null;

const networkClient = createNetworkClientController({
  state,
  settings: {
    connectTimeoutMs: 5000,
  },
  callbacks: {
    onOpen: () => {
      state.connected = true;
      gameStatus.textContent = "Connected";
      clearReconnectTimer();
      startPingTimer();
    },
    onClose: (event) => {
      state.connected = false;
      gameStatus.textContent = "Disconnected";
      stopPingTimer();
      state.debugPingMs = null;
      if (pendingSessionClaim) {
        pendingSessionClaim.reject(new Error("Connection closed while claiming the login session."));
      }
      if (event?.code === 4005) {
        resetReconnectState();
        state.reloadOnReconnect = false;
        clearActiveWorldRuntimeState();
        state.token = null;
        state.user = null;
        try {
          sessionStorage.removeItem("lastWorld");
        } catch {}
        mainError.textContent = "You were signed out because this account logged in on another client.";
        showScreen("main");
        return;
      }
      if (state.reloadOnReconnect) {
        forceHardReloadForBundleUpdate();
        return;
      }
      if (state.world && state.token) {
        beginReconnectFlow();
      }
    },
    onMessage: (msg) => {
      if (msg.type === "session_claimed" && pendingSessionClaim) {
        pendingSessionClaim.resolve();
        return;
      }
      if (msg.type === "error" && pendingSessionClaim) {
        pendingSessionClaim.reject(new Error(String(msg.message || "Could not claim the login session.")));
        return;
      }
      handleSocketMessage(msg);
    },
    getNetworkSimulationDelayMs,
    shouldDropSimulatedPacket,
  },
});

const gameSound = createGameSoundController();
document.addEventListener("pointerdown", gameSound.unlock, { once: true });
void gameSound.load().catch((error) => {
  console.warn("[sound] Could not load the game sound library.", error);
});
window.addEventListener("focus", () => {
  void gameSound.reload().catch((error) => {
    console.warn("[sound] Could not refresh the game sound library.", error);
  });
});

async function claimSessionForWorldMenu() {
  await networkClient.connectSocket();
  if (!state.token) {
    throw new Error("Authentication required");
  }
  if (pendingSessionClaim) {
    throw new Error("A login session claim is already pending.");
  }

  const claimResponse = new Promise((resolve, reject) => {
    const timeoutId = setTimeout(() => {
      if (pendingSessionClaim?.timeoutId !== timeoutId) {
        return;
      }
      pendingSessionClaim = null;
      reject(new Error("Timed out claiming the login session."));
    }, 5000);
    pendingSessionClaim = {
      timeoutId,
      resolve: () => {
        clearTimeout(timeoutId);
        pendingSessionClaim = null;
        resolve();
      },
      reject: (error) => {
        clearTimeout(timeoutId);
        pendingSessionClaim = null;
        reject(error);
      },
    };
  });

  if (!networkClient.sendWs({ type: "claim_session", token: state.token })) {
    pendingSessionClaim?.reject(new Error("Socket not connected."));
  }
  await claimResponse;
}

const authWorldFlow = createAuthWorldFlowController({
  state,
  elements: {
    screens,
    loadingStatus,
    loginError,
    usernameInput,
    passwordInput,
    welcomeText,
    worldError,
    worldListEl,
    worldCountEl,
    worldInput,
  },
  callbacks: {
    appendChatLine,
    renderChatLog,
    showScreen,
    setLoadingChatLogOpen,
    repullGameBundle,
    loadBlockDefinitions: assetsLoader.loadBlockDefinitions,
    requestJson,
    saveAuthSession,
    getGuestDeviceId,
    isGuestUser,
    connectSocket: networkClient.connectSocket,
    claimSession: claimSessionForWorldMenu,
    sendWs: networkClient.sendWs,
    resetReconnectState,
    clearActiveWorldRuntimeState,
    clearAuthSession,
    setPauseMenuOpen: (open) => pauseMenu.setPauseMenuOpen(open),
    showNewsWidget,
  },
});

const hud = createHudController({
  state,
  screens,
  canvas,
  ctx,
  elements: {
    zoomLevel,
    gemCount,
    healthText,
    healthFill,
    debugOverlay,
    debugInfo,
    debugGridToggle,
    debugHitboxesToggle,
    debugCreativeToggle,
    creativeHud,
    creativeSelectedLabel,
    chatDrawer,
    chatInputPanel,
    chatInput,
    worldChatDrawer,
    loadingChatDrawer,
    inventoryDrawer,
  },
  settings: {
    TILE_SIZE,
    CHAT_DRAWER_HANDLE_PEEK,
    CHAT_INPUT_PANEL_HEIGHT,
    CHAT_LOG_DRAWER_HEIGHT,
    INVENTORY_DRAWER_HEIGHT,
    INVENTORY_DRAWER_HANDLE_PEEK,
    DEBUG_INFO_REFRESH_MS,
  },
});

const chatDebug = createChatDebugController({
  state,
  screens,
  canvas,
  ctx,
  elements: {
    chatToggleBtn,
    chatDrawerHandle,
    chatDrawer,
    chatLog,
    worldChatLog,
    worldChatDrawerHandle,
    worldChatDrawer,
    loadingChatLog,
    loadingChatDrawerHandle,
    loadingChatDrawer,
    chatInput,
    debugGridToggle,
    debugHitboxesToggle,
    debugCreativeToggle,
    debugPingToolsToggle,
    debugNetSimPanel,
    debugNetSimStats,
    debugSimPingInput,
    debugSimJitterInput,
    debugSimLossInput,
    debugInventorySlotsInput,
    creativeChooseItemBtn,
    creativeItemModal,
    creativeItemModalGrid,
    creativeItemSearchInput,
    creativeItemModalCloseBtn,
  },
  settings: {
    TILE_SIZE,
    MAX_CHAT_LOG_LINES,
    DEBUG_PING_INTERVAL_MS,
  },
  actions: {
    sendWs,
    setChatLogOpen,
    setChatInputOpen,
    applyChatDrawerPosition,
    getChatDrawerHiddenOffset,
    applyWorldChatDrawerPosition,
    getWorldChatDrawerHiddenOffset,
    applyLoadingChatDrawerPosition,
    getLoadingChatDrawerHiddenOffset,
    updateDebugUi,
    updateDebugInfo,
    updateCreativeHud: hud.updateCreativeHud,
    getItemDropSprite: assetsLoader.getItemDropSprite,
    renderInventory: inventory.renderInventoryDrawer,
  },
});

const chatBubbles = createChatBubblesController({
  state,
  ctx,
  canvas,
  settings: {
    TILE_SIZE,
    CHAT_BUBBLE_FADE_MS,
    CHAT_BUBBLE_LIFETIME_MS,
    LEAVE_TEXT_FADE_MS,
  },
});

const TREE_HINT_FADE_OUT_MS = 280;
const TREE_HINT_HOLD_MS = LEAVE_TEXT_FADE_MS + 180;

// camera zoom clamping is implemented in utils; use
// `utils.clampCameraZoom(value, MIN_CAMERA_ZOOM, MAX_CAMERA_ZOOM)`

function updateZoomUi() {
  hud.updateZoomUi();
}

function updateGemUi() {
  hud.updateGemUi();
}

function updateHealthUi() {
  hud.updateHealthUi();
}

function updateDebugUi() {
  hud.updateDebugUi();
}

function updateDebugInfo(force = false) {
  hud.updateDebugInfo(force);
}

function stopPingTimer() {
  chatDebug.stopPingTimer();
}

function sendDebugPing() {
  chatDebug.sendDebugPing();
}

function updateNetworkSimInputsFromState() {
  chatDebug.updateNetworkSimInputsFromState();
}

function refreshNetworkSimStateFromInputs() {
  chatDebug.refreshNetworkSimStateFromInputs();
}

function getNetworkSimulationDelayMs() {
  return chatDebug.getNetworkSimulationDelayMs();
}

function shouldDropSimulatedPacket(payloadType = "") {
  return chatDebug.shouldDropSimulatedPacket(payloadType);
}

function startPingTimer() {
  chatDebug.startPingTimer();
}

function drawDebugGrid() {
  chatDebug.drawDebugGrid();
}

function clearReconnectTimer() {
  if (state.reconnect.timerId) {
    clearTimeout(state.reconnect.timerId);
    state.reconnect.timerId = null;
  }
}

function resetReconnectState() {
  clearReconnectTimer();
  state.reconnect.active = false;
  state.reconnect.attempt = 0;
}

async function repullGameBundle() {
  // If the server explicitly asked clients to reload on reconnect, treat
  // that as a bundle update so the reconnect flow forces a page reload.
  if (state.reloadOnReconnect) {
    // persist log before we force a reload
    try {
      sessionStorage.setItem("chatLogLines", JSON.stringify(state.chatLogLines));
    } catch {}
    state.reloadOnReconnect = false;
    return true;
  }
  try {
    const response = await fetch(`/build/game.bundle.js?t=${Date.now()}`, {
      cache: "no-store",
      headers: {
        "Cache-Control": "no-cache",
        Pragma: "no-cache",
      },
    });

    const fingerprint = [
      response.headers.get("etag") || "",
      response.headers.get("last-modified") || "",
      response.headers.get("content-length") || "",
    ].join("|");

    const hadFingerprint = Boolean(state.bundleFingerprint);
    const changed = hadFingerprint && fingerprint && state.bundleFingerprint !== fingerprint;
    if (fingerprint) {
      state.bundleFingerprint = fingerprint;
    }

    return changed;
  } catch {
    // Ignore bundle prefetch failures during reconnect.
    return false;
  }
}

function forceHardReloadForBundleUpdate() {
  if (state.reloadInProgress) {
    return;
  }

  state.reloadInProgress = true;
  try {
    const url = new URL(window.location.href);
    url.searchParams.set("bundleReload", String(Date.now()));
    window.location.replace(url.toString());
  } catch (e) {
    const separator = window.location.search ? "&" : "?";
    window.location.replace(`${window.location.pathname}${window.location.search}${separator}bundleReload=${Date.now()}`);
  }
}

function clearActiveWorldRuntimeState() {
  console.log("[world] clearing active runtime state");
  setChatInputOpen(false);
  setChatLogOpen(false);
  setInventoryOpen(false);
  setWorldChatLogOpen(false);
  pauseMenu.setPauseMenuOpen(false);
  state.world = null;
  // keep the worldRender controller object intact; it will be reused when
  // the next world snapshot arrives. nulling it here prevented
  // worldUtils.rebuildWorldRenderCache() from doing anything, leaving the
  // canvas stale and resulting in a blank world on re-enter.
  // state.worldRender = null;
  state.gems = 0;
  state.health = 100;
  state.maxHealth = 100;
  updateGemUi();
  updateHealthUi();
  state.bounceSlippery = false;
  state.inventorySeeds.clear();
  state.selectedItemId = -1;
  state.selectedItemType = "seed";
  inventory.renderInventoryDrawer();
  state.gemDrops.clear();
  state.seedDrops.clear();
  state.plantedTrees.clear();
  state.treeHintAnchor = null;
  state.treeHintTreeId = "";
  state.doorLabelHintAnchor = null;
  state.doorLabelHintTile = "";
  state.tileDamage.clear();
  state.triggeredBlockTiles.clear();
  state.players.clear();
  state.velocity.x = 0;
  state.velocity.y = 0;
  state.bounceSlippery = false;
  state.onGround = false;
  state.jumpQueued = false;
  state.flyEnabled = false;
  state.noclipEnabled = false;
}

function returnToWorldSelectAfterReconnectFailure() {
  clearActiveWorldRuntimeState();
  worldError.textContent = "Reconnect timed out. Please join a world again.";
  showScreen("world");
  loadWorldList();
}

function returnToMainMenuAfterReconnectFailure() {
  clearActiveWorldRuntimeState();
  if (mainError) {
    mainError.textContent = "Reconnect timed out. Please click Play to try again.";
  }
  showScreen("main");
} 
async function performReconnectAttempt() {
  console.log("[reconnect] attempting reconnect, active=" + state.reconnect.active + ", token=" + Boolean(state.token));
  if (!state.reconnect.active || !state.token) {
    return false;
  }

  const bundleUpdated = await repullGameBundle();
  if (bundleUpdated) {
    appendChatLine("system", "New client update detected. Reloading...");
    forceHardReloadForBundleUpdate();
    return true;
  }

  try {
    await connectSocket();
  } catch {
    return false;
  }

  // Connection is back; if we were in a world prior to the disconnect, try
  // to re‑join it automatically using our last known coordinates. otherwise
  // fall back to the world selection screen.
  if (state.world && state.token) {
    appendChatLine("system", "Connection restored. Rejoining world...");
    let payload = { type: "join_world", world: state.world.name, token: state.token };
    if (Number.isFinite(state.me.x)) payload.reconnectX = state.me.x;
    if (Number.isFinite(state.me.y)) payload.reconnectY = state.me.y;
    sendWs(payload);
    // keep reconnect active until the server sends us a fresh snapshot
    return true;
  }

  clearActiveWorldRuntimeState();
  resetReconnectState();
  worldError.textContent = "Connection restored. Select a world to join.";
  appendChatLine("system", "Connection restored. Select a world to join.");
  showScreen("world");
  loadWorldList();
  return true;
}

function scheduleReconnectAttempt() {
  console.log("[reconnect] schedule attempt, attempt=" + state.reconnect.attempt);
  clearReconnectTimer();

  if (!state.reconnect.active) {
    return;
  }

  if (state.reconnect.attempt >= MAX_RECONNECT_ATTEMPTS) {
    appendChatLine("system", "Reconnect timed out. Returning to main menu.");
    resetReconnectState();
    returnToMainMenuAfterReconnectFailure();
    return;
  }

  state.reconnect.timerId = setTimeout(async () => {
    if (!state.reconnect.active) {
      return;
    }

    state.reconnect.attempt += 1;
    appendChatLine("system", `Attempting to reconnect (${state.reconnect.attempt}/${MAX_RECONNECT_ATTEMPTS})...`);
    worldError.textContent = `Lost connection. Reconnecting (${state.reconnect.attempt}/${MAX_RECONNECT_ATTEMPTS})...`;
    const connected = await performReconnectAttempt();
    if (!connected && state.reconnect.active) {
      scheduleReconnectAttempt();
    }
  }, RECONNECT_INTERVAL_MS);
}

function beginReconnectFlow() {
  console.log("[reconnect] beginReconnectFlow");
  if (state.reconnect.active || !state.world || !state.token) {
    return;
  }

  state.reconnect.active = true;
  state.reconnect.attempt = 0;
  setChatInputOpen(false);
  setWorldChatLogOpen(true);
  appendChatLine("system", "Lost connection. Attempting to reconnect...");
  scheduleReconnectAttempt();
}

const pauseMenu = createPauseMenuController({
  state,
  screens,
  elements: {
    pauseOverlay,
    pauseWorldName,
    pausePlayerCount,
    pauseWorldCreated,
    pauseWorldBio,
    pauseExitWorldBtn,
    pauseRespawnBtn,
    pauseOptionsBtn,
    skinColorInput,
    pauseLogoutBtn,
    pauseBackBtn,
  },
  actions: {
    setChatInputOpen,
    sendWs,
    updateDebugUi,
    updateDebugInfo,
    updatePauseInfo: () => pauseMenu.updatePauseInfo(),
    appendChatLine,
    leaveWorld,
    logout,
  },
});

function renderStore() {
  storeGemCount.textContent = `💎 ${Math.max(0, Number(state.gems) || 0)} gems`;
  storeGrid.replaceChildren();
  const items = Array.isArray(state.storeItems) ? state.storeItems : [];
  storeEmpty.classList.toggle("hidden", items.length > 0);
  const selected = items.find((item) => getStoreEntryKey(item) === state.selectedStoreId);
  storeGrid.classList.toggle("hidden", !!selected);
  storeDetail.classList.toggle("hidden", !selected);
  if (selected) {
    renderStoreDetail(selected);
    return;
  }
  state.selectedStoreId = "";
  storeStatus.classList.toggle("hidden", items.length > 0 || !storeStatus.textContent);
  for (const item of items) {
    const tile = document.createElement("button");
    tile.className = "storeTile";
    tile.type = "button";
    tile.setAttribute("aria-label", `${item.name || "Store item"}: ${item.price} gems. Open details.`);
    const thumbnail = createStoreThumbnail(item, 96);
    const priceBadge = document.createElement("span");
    priceBadge.className = "storePriceBadge";
    priceBadge.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1 14 6 8 15 2 6 8 1Zm0 2.2L4.4 6l3.6 6 3.6-6L8 3.2ZM2 6h12" /></svg>';
    const price = document.createElement("span");
    price.textContent = String(Math.max(0, Number(item.price) || 0));
    priceBadge.append(price);
    thumbnail.append(priceBadge);
    const name = document.createElement("span");
    name.className = "storeTileName";
    name.textContent = item.name || (item.kind === "bundle" ? "Bundle" : `${item.itemType} ${item.itemId}`);
    tile.append(thumbnail, name);
    tile.addEventListener("click", () => {
      state.selectedStoreId = getStoreEntryKey(item);
      storeStatus.textContent = "";
      renderStore();
    });
    storeGrid.append(tile);
  }
}

function createStoreThumbnail(item, size) {
  const thumbnail = document.createElement("div");
  thumbnail.className = "storeThumbnail";
  if (item.thumbnailUrl) {
    const image = document.createElement("img");
    image.className = "storeThumbnailImage";
    image.src = item.thumbnailUrl;
    image.alt = "";
    image.draggable = false;
    thumbnail.append(image);
    return thumbnail;
  }

  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  context.imageSmoothingEnabled = false;
  if (item.kind === "bundle") {
    drawStoreBundle(canvas, item.items || []);
  } else {
    const sprite = getItemDropSprite(item.itemId, item.itemType);
    if (sprite) {
      const inset = Math.round(canvas.width * 0.14);
      context.drawImage(sprite, inset, inset, canvas.width - inset * 2, canvas.height - inset * 2);
    } else {
      context.fillStyle = "#cbd5e1";
      context.font = "bold 13px sans-serif";
      context.textAlign = "center";
      context.fillText(`#${item.itemId}`, canvas.width / 2, canvas.height / 2);
    }
  }
  thumbnail.append(canvas);
  return thumbnail;
}

function showLootBundleRewards(name, contents) {
  lootRewardName.textContent = `You opened ${String(name || "a loot bundle")} and received:`;
  lootRewardContents.replaceChildren();
  for (const content of contents) {
    const tile = document.createElement("article");
    tile.className = "storeContentTile";
    const itemType = String(content.itemType || "");
    const itemId = Number(content.itemId);
    const thumbnail = createStoreThumbnail({ kind: "item", itemType, itemId }, 56);
    thumbnail.classList.add("storeContentIcon");
    const text = document.createElement("div");
    text.className = "storeContentText";
    const itemName = document.createElement("strong");
    itemName.className = "storeContentName";
    itemName.textContent = String(content.name || `${itemType} ${itemId}`).replace(/_/g, " ");
    const count = document.createElement("span");
    count.className = "storeContentCount";
    count.textContent = `× ${content.count}`;
    text.append(itemName, count);
    tile.append(thumbnail, text);
    lootRewardContents.append(tile);
  }
  if (typeof lootRewardDialog.showModal === "function") {
    lootRewardDialog.showModal();
  }
}

function renderStoreDetail(item) {
  storeStatus.classList.toggle("hidden", !storeStatus.textContent);
  const isBundle = item.kind === "bundle";
  const isLootBundle = isBundle && Number.isInteger(item.selectionCount);
  const name = item.name || (isBundle ? "Bundle" : `${item.itemType} ${item.itemId}`);
  storeDetailTitle.textContent = name;
  storeDetailThumbnail.replaceChildren(createStoreThumbnail(item, 180));
  storeShopDescription.textContent = item.description || "";
  storeShopDescription.classList.toggle("hidden", !storeShopDescription.textContent);
  storeDetailDescription.textContent = isLootBundle
    ? `Each opening awards exactly ${item.selectionCount} different item types and may need up to ${item.selectionCount} inventory slots. Owned item types stack; options do not repeat and higher relative weights are more likely.`
    : "Bundle contents";
  storeDetailDescription.classList.toggle("hidden", !isBundle);
  storeDetailContents.replaceChildren();
  const contents = isBundle ? item.items || [] : [];
  for (const content of contents) {
    const tile = document.createElement("article");
    tile.className = "storeContentTile";
    const thumbnail = createStoreThumbnail({
      kind: "item",
      itemType: content.itemType,
      itemId: content.itemId,
    }, 56);
    thumbnail.classList.add("storeContentIcon");
    const text = document.createElement("div");
    text.className = "storeContentText";
    const contentName = document.createElement("strong");
    contentName.className = "storeContentName";
    contentName.textContent = (content.name || `${content.itemType} ${content.itemId}`).replace(/_/g, " ");
    const count = document.createElement("span");
    count.className = "storeContentCount";
    count.textContent = isLootBundle
      ? `× ${content.count} · weight ${content.chanceWeight ?? 1}`
      : `× ${content.count}`;
    text.append(contentName, count);
    tile.append(thumbnail, text);
    storeDetailContents.append(tile);
  }
  storeDetailPrice.textContent = `💎 ${Math.max(0, Number(item.price) || 0)} gems`;
  const pending = state.storePurchasesPending.has(getStoreEntryKey(item));
  storeDetailBuyBtn.textContent = pending ? "Buying…" : "Buy";
  storeDetailBuyBtn.disabled = pending || state.storePurchasesPending.size > 0 || !state.connected;
  storeDetailNevermindBtn.disabled = pending;
}

function drawStoreBundle(canvas, contents) {
  const context = canvas.getContext("2d");
  const shown = contents.slice(0, 4);
  const positions = {
    1: [[0.2, 0.2, 0.6]],
    2: [[0.08, 0.24, 0.48], [0.44, 0.24, 0.48]],
    3: [[0.08, 0.08, 0.43], [0.49, 0.08, 0.43], [0.29, 0.49, 0.43]],
    4: [[0.08, 0.08, 0.4], [0.52, 0.08, 0.4], [0.08, 0.52, 0.4], [0.52, 0.52, 0.4]],
  };
  for (const [index, content] of shown.entries()) {
    const sprite = getItemDropSprite(content.itemId, content.itemType);
    if (!sprite) continue;
    const [left, top, size] = positions[shown.length][index];
    const x = left * canvas.width;
    const y = top * canvas.height;
    const dimension = size * canvas.width;
    context.drawImage(sprite, x, y, dimension, dimension);
    if (content.count > 1) {
      context.fillStyle = "rgba(10, 17, 26, .92)";
      context.fillRect(x + dimension - 27, y + dimension - 17, 27, 17);
      context.fillStyle = "#fff";
      context.font = "bold 11px sans-serif";
      context.textAlign = "center";
      context.fillText(`×${content.count}`, x + dimension - 13.5, y + dimension - 5);
    }
  }
  if (contents.length > 4) {
    context.fillStyle = "rgba(10, 17, 26, .94)";
    context.fillRect(3, canvas.height - 22, 37, 19);
    context.fillStyle = "#fff";
    context.font = "bold 12px sans-serif";
    context.textAlign = "center";
    context.fillText(`+${contents.length - 4}`, 21, canvas.height - 8);
  }
}

function getStoreEntryKey(item) {
  return item.storeId || `${item.itemType}:${item.itemId}`;
}

function openStore() {
  pauseMenu.setPauseMenuOpen(false);
  state.storeOpen = true;
  state.keys.clear();
  state.jumpQueued = false;
  state.selectedStoreId = "";
  storeOverlay.classList.remove("hidden");
  storeStatus.textContent = "Loading store…";
  renderStore();
  if (!sendWs({ type: "get_store_catalog" })) {
    storeStatus.textContent = state.storeItems.length
      ? "Could not refresh the store; showing the last loaded catalog."
      : "Could not connect to refresh the store.";
    renderStore();
  }
}

function closeStoreDetails() {
  state.selectedStoreId = "";
  storeStatus.textContent = "";
  renderStore();
}

function buySelectedStoreItem() {
  const item = state.storeItems.find((entry) => entry.storeId === state.selectedStoreId);
  if (!item || state.storePurchasesPending.size > 0) return;
  const key = getStoreEntryKey(item);
  state.storePurchasesPending.add(key);
  storeStatus.textContent = `Purchasing ${item.name || "item"}…`;
  renderStoreDetail(item);
  if (!sendWs({ type: "buy_store_item", storeId: key })) {
    state.storePurchasesPending.delete(key);
    storeStatus.textContent = "Could not send purchase: disconnected from the world server.";
    renderStoreDetail(item);
  }
}

storeDetailBuyBtn?.addEventListener("click", buySelectedStoreItem);
storeDetailBackBtn?.addEventListener("click", closeStoreDetails);
storeDetailNevermindBtn?.addEventListener("click", closeStoreDetails);
lootRewardCloseBtn?.addEventListener("click", () => lootRewardDialog.close());

function closeStore() {
  if (!state.storeOpen) return;
  state.storeOpen = false;
  state.selectedStoreId = "";
  storeOverlay.classList.add("hidden");
  pauseMenu.setPauseMenuOpen(true);
}

pauseStoreBtn?.addEventListener("click", openStore);
storeCloseBtn?.addEventListener("click", closeStore);
storeOverlay?.addEventListener("click", (event) => {
  if (event.target === storeOverlay) closeStore();
});

const inputController = createInputController({
  state,
  screens,
  canvas,
  constants: {
    CAMERA_ZOOM_STEP,
    TILE_SIZE,
    BUILD_BREAK_ACTION_INTERVAL_MS,
  },
  actions: {
    setChatInputOpen,
    setChatLogOpen,
    setInventoryOpen,
    adjustCameraZoom,
    setCameraZoom,
    sendWs,
    pauseMenu,
    isStoreOpen: () => state.storeOpen,
    closeStore,
    getChatInputValue: () => chatInput?.value || "",
    getSelectedInventoryItem: () => {
      const itemId = Number(state.selectedItemId);
      if (!Number.isFinite(itemId) || itemId < 0) {
        return null;
      }
      return {
        itemType: utils.normalizeItemType(state.selectedItemType || "seed", "seed"),
        itemId: Math.floor(itemId),
      };
    },
    getCreativePlacement: () => {
      if (!state.creativeEnabled) {
        return null;
      }

      const itemId = Number(state.creativeSelectedItemId);
      if (!Number.isFinite(itemId) || itemId < 0) {
        return null;
      }
      return {
        itemType: utils.normalizeItemType(state.creativeSelectedItemType || "block", "block"),
        itemId: Math.floor(itemId),
      };
    },
    isCreativeEnabled: () => !!state.creativeEnabled,
    dropSelectedInventorySeed: inventory.dropSelectedInventorySeed,
    toggleWorldEditOverlay,
    handleWorldTileClick,
    handleDoorTileClick,
    isWorldLockSettingsOpen: () => !worldLockSettingsOverlay.classList.contains("hidden"),
    closeWorldLockSettings,
    isDoorWrenchOpen: () => !doorWrenchOverlay.classList.contains("hidden"),
    closeDoorWrench,
  },
});

function getEffectiveMinCameraZoom() {
  if (!state.world) {
    return MIN_CAMERA_ZOOM;
  }
  const cssW = canvas.clientWidth || window.innerWidth;
  const cssH = canvas.clientHeight || Math.max(1, window.innerHeight);
  const fitZoom = utils.getMinFitCameraZoom(
    state.world.width * TILE_SIZE,
    state.world.height * TILE_SIZE,
    cssW,
    cssH,
  );
  return Math.min(MAX_CAMERA_ZOOM, Math.max(MIN_CAMERA_ZOOM, fitZoom));
}

function setCameraZoom(nextZoom) {
  const clamped = utils.clampCameraZoom(nextZoom, getEffectiveMinCameraZoom(), MAX_CAMERA_ZOOM);
  if (Math.abs(clamped - state.camera.zoom) < 0.0001) {
    return;
  }

  state.camera.zoom = clamped;
  updateZoomUi();
}

function adjustCameraZoom(delta) {
  const target = Math.round((state.camera.zoom + delta) * 100) / 100;
  setCameraZoom(target);
}


function initializeRemotePlayerTracking(player) {
  player.targetX = player.x;
  player.targetY = player.y;
  player.renderX = player.x;
  player.renderY = player.y;
  player.netVx = 0;
  player.netVy = 0;
  player.lastNetUpdateAt = performance.now();
  chatBubbles.ensurePlayerBubbleQueue(player);
}

function appendChatLine(kind, text, username = "") {
  chatDebug.appendChatLine(kind, text, username);
}

function renderChatLog() {
  chatDebug.renderChatLog(true);
}

function getChatDrawerMaxHeight() {
  return hud.getChatDrawerMaxHeight();
}

function getChatDrawerHiddenOffset() {
  return hud.getChatDrawerHiddenOffset();
}

function updateDebugOverlayPosition() {
  hud.updateDebugOverlayPosition();
}

function applyChatDrawerPosition(nextOffsetY, immediate = false) {
  const wasOpen = state.chatDrawerOffsetY > getChatDrawerHiddenOffset() + 0.5;
  hud.applyChatDrawerPosition(nextOffsetY, immediate);
  const hidden = getChatDrawerHiddenOffset();
  const nowOpen = state.chatDrawerOffsetY > hidden + 0.5;
  // only force when transitioning from closed to open
  if (!wasOpen && nowOpen) {
    requestAnimationFrame(() => renderChatLog(true));
  }
}

function setChatLogOpen(open) {
  hud.setChatLogOpen(open);
  if (open) {
    requestAnimationFrame(() => renderChatLog(true));
  }
}

function setChatInputOpen(open) {
  hud.setChatInputOpen(open);
}

function getWorldChatDrawerHiddenOffset() {
  return hud.getWorldChatDrawerHiddenOffset();
}

function applyWorldChatDrawerPosition(nextOffsetY, immediate = false) {
  hud.applyWorldChatDrawerPosition(nextOffsetY, immediate);
}

function setWorldChatLogOpen(open) {
  hud.setWorldChatLogOpen(open);
  if (open) requestAnimationFrame(() => renderChatLog(true));
}

function getLoadingChatDrawerHiddenOffset() {
  return hud.getLoadingChatDrawerHiddenOffset();
}

function applyLoadingChatDrawerPosition(nextOffsetY, immediate = false) {
  hud.applyLoadingChatDrawerPosition(nextOffsetY, immediate);
}

function setLoadingChatLogOpen(open) {
  hud.setLoadingChatLogOpen(open);
  if (open) requestAnimationFrame(() => renderChatLog(true));
}

function getInventoryDrawerHiddenOffset() {
  return hud.getInventoryDrawerHiddenOffset();
}

function applyInventoryDrawerPosition(nextOffsetY, immediate = false) {
  hud.applyInventoryDrawerPosition(nextOffsetY, immediate);
}

function setInventoryOpen(open) {
  hud.setInventoryOpen(open);
}

function setPlayerChatBubble(playerId, messageText) {
  chatBubbles.setPlayerChatBubble(playerId, messageText);
}

function addTransientSystemBubble(x, y, text, durationMs = CHAT_BUBBLE_LIFETIME_MS) {
  chatBubbles.addTransientSystemBubble(x, y, text, durationMs);
}

function applyGemDropSnapshot(drops) {
  worldDrops.applyGemDropSnapshot(drops);
}

function upsertGemDrop(entry) {
  worldDrops.upsertGemDrop(entry);
}

function removeGemDropById(dropId) {
  worldDrops.removeGemDropById(dropId);
}

function applySeedDropSnapshot(drops) {
  worldDrops.applySeedDropSnapshot(drops);
}

function upsertSeedDrop(entry) {
  worldDrops.upsertSeedDrop(entry);
}

function removeSeedDropById(dropId) {
  worldDrops.removeSeedDropById(dropId);
}

function applyPinataSnapshot(pinatas) {
  worldDrops.applyPinataSnapshot(pinatas);
}

function upsertPinata(entry) {
  worldDrops.upsertPinata(entry);
}

function removePinataById(id) {
  worldDrops.removePinataById(id);
}

function applyPlantedTreeSnapshot(trees) {
  worldDrops.applyPlantedTreeSnapshot(trees);
}

function upsertPlantedTree(entry) {
  worldDrops.upsertPlantedTree(entry);
}

function removePlantedTree(entry) {
  worldDrops.removePlantedTree(entry);
}

// server time helper moved to utils: utils.getServerNowMs(state)

function updateRemotePlayersInterpolation(deltaSeconds) {
  if (!state.selfId) {
    return;
  }

  const alpha = 1 - Math.exp(-REMOTE_PLAYER_INTERP_SPEED * deltaSeconds);
  const now = performance.now();
  const pingMs = Number.isFinite(state.debugPingMs) ? Math.max(0, state.debugPingMs) : 0;
  const pingLeadMs = Math.min(120, pingMs * 0.5);

  for (const [playerId, player] of state.players) {
    if (playerId === state.selfId) {
      continue;
    }

    if (!Number.isFinite(player.renderX) || !Number.isFinite(player.renderY)) {
      initializeRemotePlayerTracking(player);
    }

    const targetX = Number.isFinite(player.targetX) ? player.targetX : player.x;
    const targetY = Number.isFinite(player.targetY) ? player.targetY : player.y;
    const maxSpeed = Math.max(0, Number(REMOTE_PLAYER_MAX_EXTRAPOLATE_SPEED) || 0);
    const rawNetVx = Number.isFinite(player.netVx) ? player.netVx : 0;
    const rawNetVy = Number.isFinite(player.netVy) ? player.netVy : 0;
    const netVx = Math.max(-maxSpeed, Math.min(maxSpeed, rawNetVx));
    const netVy = Math.max(-maxSpeed, Math.min(maxSpeed, rawNetVy));
    const sinceUpdateMs = Number.isFinite(player.lastNetUpdateAt)
      ? Math.max(0, now - player.lastNetUpdateAt)
      : 0;
    const staleLeadMs = Math.min(40, sinceUpdateMs * 0.15);
    const leadMs = Math.min(
      REMOTE_PLAYER_EXTRAPOLATE_MAX_MS,
      REMOTE_PLAYER_EXTRAPOLATE_BASE_MS + staleLeadMs + pingLeadMs * 0.35,
    );
    const predictedX = targetX + netVx * (leadMs / 1000);
    const predictedY = targetY + netVy * (leadMs / 1000);
    const dx = predictedX - player.renderX;
    const dy = predictedY - player.renderY;

    // Teleports or very stale jumps should snap to avoid rubber-band trails.
    if (Math.abs(dx) > REMOTE_PLAYER_SNAP_DISTANCE || Math.abs(dy) > REMOTE_PLAYER_SNAP_DISTANCE) {
      player.renderX = targetX;
      player.renderY = targetY;
      continue;
    }

    player.renderX += dx * alpha;
    player.renderY += dy * alpha;
  }
}

// texture/animation helpers have been migrated to game/utils.js and
// low-level world rendering helpers are available via game/world_utils.js.

function updateWorldRenderTile(tileX, tileY) {
  worldRender.updateWorldRenderTile(tileX, tileY);
}

function updateWorldRenderTileArea(centerX, centerY) {
  worldRender.updateWorldRenderTileArea(centerX, centerY);
}

function getForegroundTileId(world, tileX, tileY) {
  return physics.getForegroundTileId(world, tileX, tileY);
}

function getBackgroundTileId(world, tileX, tileY) {
  return physics.getBackgroundTileId(world, tileX, tileY);
}

function getCollisionKind(tileId) {
  return physics.getCollisionKind(tileId);
}

function getCollisionKindAt(world, tileX, tileY) {
  return physics.getCollisionKindAt(world, tileX, tileY);
}

function resolveHorizontal(world, oldX, oldY, proposedX) {
  return physics.resolveHorizontal(world, oldX, oldY, proposedX);
}

function resolveVertical(world, currentX, oldY, proposedY, currentVelocityY) {
  return physics.resolveVertical(world, currentX, oldY, proposedY, currentVelocityY);
}

function showScreen(name) {
  console.log(`[ui] switching to screen ${name}`);
  for (const [screenName, screenEl] of Object.entries(screens)) {
    if (!screenEl) {
      console.warn("[ui] missing element for screen", screenName);
      continue;
    }
    const willBeActive = screenName === name;
    console.log(`  -> ${screenName}: setting active=${willBeActive}`);
    screenEl.classList.toggle("active", willBeActive);
  }

  // hide the page‑level scrollbar when we're in one of the full‑screen
  // interactive modes; ancestors (chat drawers, canvases) handle their own
  // scrolling. editors and menus are allowed to scroll normally. we apply
  // styles to *both* <html> and <body> because some browsers only honour one
  // of them at high zoom levels, leading to a stray scrollbar.
  if (name === "game" || name === "world" || name === "loading") {
    document.documentElement.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
  } else {
    document.documentElement.style.overflow = "auto";
    document.body.style.overflow = "auto";
  }

  // force a scroll when we switch into a screen that can show chat; this
  // ensures the main log (hidden while on world/loading screens) is pinned
  // once the element has its proper size.
  if (name === "game" || name === "world") {
    // World screen uses worldChatLog, game screen uses chatLog.  Either way
    // force pinning so that the moment the drawer opens the bottom is shown.
    renderChatLog(true);
  }

  if (name === "game") {
    resizeCanvas();
  }
}

function resizeCanvas() {
  hud.resizeCanvas();
}

window.addEventListener("resize", resizeCanvas);
// when the browser goes into or out of fullscreen mode the layout can
// shift without triggering a normal resize event on some platforms; watch
// for the fullscreenchange event and update our canvas state accordingly.
window.addEventListener("fullscreenchange", resizeCanvas);
window.addEventListener("webkitfullscreenchange", resizeCanvas); // Safari/old WebKit

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || payload.detail || "Request failed");
  }

  return payload;
}

async function loadBlockDefinitions(onAssetProgress = null) {
  await assetsLoader.loadBlockDefinitions(onAssetProgress);
}

let definitionsReloadPromise = null;
let lastDefinitionsReloadAtMs = 0;

function maybeRefreshDefinitionsForItem(itemId, itemType) {
  const normalizedItemId = Math.floor(Number(itemId));
  if (!Number.isFinite(normalizedItemId) || normalizedItemId < 0) {
    return;
  }

  const normalizedItemType = utils.normalizeItemType(itemType, "seed");
  if (normalizedItemType === "seed") {
    if (state.seedDefs.has(normalizedItemId)) {
      return;
    }
  } else if (normalizedItemType === "block") {
    if (state.blockDefs.has(normalizedItemId)) {
      return;
    }
  } else {
    return;
  }

  // Throttle reloads so repeated drops with unknown IDs do not spam bootstrap requests.
  const now = Date.now();
  if (definitionsReloadPromise || now - lastDefinitionsReloadAtMs < 1200) {
    return;
  }

  lastDefinitionsReloadAtMs = now;
  definitionsReloadPromise = loadBlockDefinitions().catch(() => {
    // Keep gameplay flowing; next drop/update can retry if this refresh fails.
  }).finally(() => {
    definitionsReloadPromise = null;
  });
}

function getSeedDropSprite(seedId) {
  return assetsLoader.getSeedDropSprite(seedId);
}

function getItemDropSprite(itemId, itemType = "") {
  return assetsLoader.getItemDropSprite(itemId, itemType);
}

// inventory and item helpers have been relocated to game/inventory.js and
// game/utils.js.  instantiate the controller below and use its methods
// `setSelectedItem`, `renderInventoryDrawer`, etc.


// smallest scale a freshly planted tree is drawn at (grows to 1.0 when mature)
const TREE_MIN_SCALE = 0.35;

function getTreeGrowthScale(seed, serverNowMs, plantedAtMs) {
  if (!seed || typeof seed !== "object") {
    return null;
  }

  const growSeconds = Math.max(1, Number(seed.GROWTIME) || 1);
  const elapsedMs = Math.max(0, Number(serverNowMs) - Number(plantedAtMs || 0));
  const progress = Math.max(0, Math.min(1, elapsedMs / (growSeconds * 1000)));

  return TREE_MIN_SCALE + (1 - TREE_MIN_SCALE) * progress;
}

function formatGrowthTimeRemaining(msRemaining) {
  const totalSeconds = Math.max(0, Math.ceil(msRemaining / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

function getTreeOnPlayerTile() {
  if (!state.world || !state.selfId || state.plantedTrees.size === 0) {
    return null;
  }

  const me = state.players.get(state.selfId);
  if (!me) {
    return null;
  }

  return worldUtils.getTreeAtPlayerTile(state.plantedTrees, me);
}

function maybeShowTreeGrowthHint(nowMs) {
  const tree = getTreeOnPlayerTile();
  if (!tree) {
    if (state.treeHintAnchor && Array.isArray(state.treeHintAnchor.bubbles) && state.treeHintAnchor.bubbles.length > 0) {
      const bubble = state.treeHintAnchor.bubbles[0];
      bubble.until = Math.min(Number(bubble.until) || nowMs, nowMs + TREE_HINT_FADE_OUT_MS);
    }
    state.treeHintAnchor = null;
    state.treeHintTreeId = "";
    return;
  }

  const seed = state.seedDefs.get(tree.seedId);
  if (!seed) {
    return;
  }

  const growSeconds = Math.max(1, Number(seed.GROWTIME) || 1);
  const totalMs = growSeconds * 1000;
  const elapsedMs = Math.max(0, utils.getServerNowMs(state) - Number(tree.plantedAtMs || 0));
  const remainingMs = Math.max(0, totalMs - elapsedMs);
  // We no longer use the individual stage number; the hint shows the
  // tree's display name instead.

  // derive a display name for the planted tree by taking the seed's
  // name and swapping out "Seed" for "Tree". This gives us something
  // like "Apple Tree" instead of "Apple Seed".
  const seedName = utils.getItemDisplayName(tree.seedId, "seed", state);
  const treeName = seedName.replace(/Seed/gi, "Tree");

  // the bubble used to show the current stage number; now we show the
  // tree name and keep the readiness / time remaining information.
  const label = remainingMs <= 0
    ? `${treeName} | Tree ready`
    : `${treeName} | ${formatGrowthTimeRemaining(remainingMs)}`;

  const anchorX = Number(tree.x) + 0.5;
  const anchorY = Number(tree.y) - 0.1;
  const holdMs = TREE_HINT_HOLD_MS;
  const nextTreeId = String(tree.id || "");

  let anchor = state.treeHintAnchor;

  if (anchor && state.treeHintTreeId && state.treeHintTreeId !== nextTreeId) {
    if (Array.isArray(anchor.bubbles) && anchor.bubbles.length > 0) {
      const oldBubble = anchor.bubbles[0];
      oldBubble.until = Math.min(Number(oldBubble.until) || nowMs, nowMs + TREE_HINT_FADE_OUT_MS);
    }
    anchor = null;
    state.treeHintAnchor = null;
  }

  if (!anchor || !Array.isArray(anchor.bubbles)) {
    anchor = {
      x: anchorX,
      y: anchorY,
      bubbles: [
        {
          text: label,
          startedAt: nowMs,
          until: nowMs + holdMs,
          fadeWindowMs: TREE_HINT_FADE_OUT_MS,
        },
      ],
    };
    state.treeHintAnchor = anchor;
    state.treeHintTreeId = nextTreeId;
    state.transientSystemBubbles.push(anchor);
    return;
  }

  anchor.x = anchorX;
  anchor.y = anchorY;

  if (!anchor.bubbles[0]) {
    anchor.bubbles[0] = {
      text: label,
      startedAt: nowMs,
      until: nowMs + holdMs,
    };
    return;
  }

  anchor.bubbles[0].text = label;
  anchor.bubbles[0].until = nowMs + holdMs;
  anchor.bubbles[0].fadeWindowMs = TREE_HINT_FADE_OUT_MS;
  state.treeHintTreeId = nextTreeId;
}

function maybeShowDoorLabelHint(nowMs) {
  const world = state.world;
  const me = world && state.selfId ? state.players.get(state.selfId) : null;
  const nearestDoor = worldUtils.getDoorLabelAtPlayerTile(world, me, state.blockDefs);
  let anchor = state.doorLabelHintAnchor;
  if (!nearestDoor) {
    if (anchor?.bubbles?.length) {
      const bubble = anchor.bubbles[0];
      bubble.until = Math.min(Number(bubble.until) || nowMs, nowMs + TREE_HINT_FADE_OUT_MS);
    }
    state.doorLabelHintAnchor = null;
    state.doorLabelHintTile = "";
    return;
  }

  const nextTile = `${nearestDoor.tileX},${nearestDoor.tileY}`;
  if (anchor && state.doorLabelHintTile !== nextTile) {
    if (anchor.bubbles?.length) {
      const oldBubble = anchor.bubbles[0];
      oldBubble.until = Math.min(Number(oldBubble.until) || nowMs, nowMs + TREE_HINT_FADE_OUT_MS);
    }
    anchor = null;
    state.doorLabelHintAnchor = null;
  }

  const anchorX = nearestDoor.tileX + 0.5;
  const anchorY = nearestDoor.tileY - 0.1;
  if (!anchor || !Array.isArray(anchor.bubbles)) {
    anchor = {
      x: anchorX,
      y: anchorY,
      bubbles: [
        {
          text: nearestDoor.label,
          startedAt: nowMs,
          until: nowMs + TREE_HINT_HOLD_MS,
          fadeWindowMs: TREE_HINT_FADE_OUT_MS,
        },
      ],
    };
    state.doorLabelHintAnchor = anchor;
    state.doorLabelHintTile = nextTile;
    state.transientSystemBubbles.push(anchor);
    return;
  }

  anchor.x = anchorX;
  anchor.y = anchorY;
  if (!anchor.bubbles[0]) {
    anchor.bubbles[0] = {
      text: nearestDoor.label,
      startedAt: nowMs,
      until: nowMs + TREE_HINT_HOLD_MS,
      fadeWindowMs: TREE_HINT_FADE_OUT_MS,
    };
  } else {
    anchor.bubbles[0].text = nearestDoor.label;
    anchor.bubbles[0].until = nowMs + TREE_HINT_HOLD_MS;
    anchor.bubbles[0].fadeWindowMs = TREE_HINT_FADE_OUT_MS;
  }
  state.doorLabelHintTile = nextTile;
}

function getTreeSprite(seed, part) {
  return assetsLoader.getTreeSprite(seed, part);
}

function isTreeReadyToHarvest(seed, serverNowMs, plantedAtMs) {
  if (!seed || typeof seed !== "object") {
    return false;
  }
  const growSeconds = Math.max(1, Number(seed.GROWTIME) || 1);
  const elapsedMs = Math.max(0, Number(serverNowMs) - Number(plantedAtMs || 0));
  return elapsedMs >= growSeconds * 1000;
}

// how many fruits can be shown perched on a tree's leaves at once, Growtopia-style
const MAX_TREE_FRUITS = 4;

// fixed spots (fractions of the leaves' drawn box) where fruit sprites sit
const TREE_FRUIT_OFFSETS = [
  { x: 0.30, y: 0.32 },
  { x: 0.70, y: 0.26 },
  { x: 0.24, y: 0.64 },
  { x: 0.74, y: 0.58 },
];

// most FRUIT_DROPS entries in seeds.json have no ITEM_TYPE saved, so infer it
// from the actual catalogs (mirrors backend world_utils.infer_item_type)
// instead of defaulting to "seed", which would hide every untyped drop.
function inferFruitDropItemType(drop) {
  const itemId = Math.floor(Number(drop?.ITEM_ID ?? drop?.ID ?? -1));
  const explicitType = String(drop?.ITEM_TYPE ?? drop?.TYPE ?? "").trim().toLowerCase();
  if (explicitType === "seed" && !state.seedDefs.has(itemId) && state.blockDefs.has(itemId)) {
    return "block";
  }
  if (explicitType === "block" && !state.blockDefs.has(itemId) && state.seedDefs.has(itemId)) {
    return "seed";
  }
  if (explicitType) {
    return explicitType;
  }
  if (state.seedDefs.has(itemId)) {
    return "seed";
  }
  if (state.blockDefs.has(itemId)) {
    return "block";
  }
  return "seed";
}

function getSeedFruitDropDefs(seed) {
  if (!seed || typeof seed !== "object") {
    return [];
  }
  if (Array.isArray(seed.FRUIT_DROPS) && seed.FRUIT_DROPS.length > 0) {
    return seed.FRUIT_DROPS;
  }
  if (seed.TREE && Array.isArray(seed.TREE.FRUIT_DROPS) && seed.TREE.FRUIT_DROPS.length > 0) {
    return seed.TREE.FRUIT_DROPS;
  }
  return [];
}

// picks which/how many fruit icons to show on a fully grown tree's leaves.
// prefers the tree's server-rolled readyDrops (decided once at plant time)
// so the display always matches exactly what harvesting will actually spawn,
// instead of an average/max estimate that could differ from the real roll.
// count is the total rolled item quantity, clamped to [1, MAX_TREE_FRUITS].
function getTreeFruitDisplayEntries(tree, seed) {
  const readyDrops = Array.isArray(tree?.readyDrops) ? tree.readyDrops : [];
  const tangibleDrops = readyDrops.filter((drop) => drop && drop.itemType !== "seed" && drop.count > 0);

  if (tangibleDrops.length > 0) {
    const weightedEntries = [];
    let totalCount = 0;
    for (const drop of tangibleDrops) {
      totalCount += drop.count;
      for (let i = 0; i < drop.count; i += 1) {
        weightedEntries.push({ ITEM_ID: drop.itemId, ITEM_TYPE: drop.itemType });
      }
    }
    const count = Math.max(1, Math.min(MAX_TREE_FRUITS, totalCount));
    const entries = [];
    for (let i = 0; i < count; i += 1) {
      entries.push(weightedEntries[i % weightedEntries.length]);
    }
    return entries;
  }

  // fallback for legacy trees created before readyDrops existed: approximate
  // from the seed's configured drop definitions.
  const fruitDrops = getSeedFruitDropDefs(seed);
  if (!fruitDrops.length) {
    return [];
  }

  const weightedEntries = [];
  let totalExpected = 0;
  for (const drop of fruitDrops) {
    if (!drop || typeof drop !== "object") {
      continue;
    }
    // seeds themselves aren't shown as fruit on the leaves, only tangible drops
    const dropItemType = inferFruitDropItemType(drop);
    if (dropItemType === "seed") {
      continue;
    }
    const chance = Math.max(0, Math.min(1, Number(drop.CHANCE ?? 1)));
    if (chance <= 0) {
      continue;
    }
    const min = Math.max(0, Number(drop.MIN ?? drop.COUNT ?? 1));
    const max = Math.max(min, Number(drop.MAX ?? min));
    const expected = chance * ((min + max) / 2);
    if (expected <= 0) {
      continue;
    }
    totalExpected += expected;
    const weight = Math.max(1, Math.round(expected));
    for (let i = 0; i < weight; i += 1) {
      weightedEntries.push(drop);
    }
  }

  if (!weightedEntries.length) {
    return [];
  }

  const count = Math.max(1, Math.min(MAX_TREE_FRUITS, Math.round(totalExpected) || 1));
  const entries = [];
  for (let i = 0; i < count; i += 1) {
    entries.push(weightedEntries[i % weightedEntries.length]);
  }
  return entries;
}

function drawTreeFruits(tree, seed, screenX, screenY, drawSize) {
  const entries = getTreeFruitDisplayEntries(tree, seed);
  if (!entries.length) {
    return;
  }

  const fruitSize = drawSize * 0.3;
  for (let i = 0; i < entries.length; i += 1) {
    const drop = entries[i];
    const itemId = Number(drop.ITEM_ID ?? drop.ID ?? -1);
    if (!Number.isFinite(itemId) || itemId < 0) {
      continue;
    }
    const itemType = inferFruitDropItemType(drop);
    const sprite = getItemDropSprite(itemId, itemType);
    if (!sprite) {
      continue;
    }
    const offset = TREE_FRUIT_OFFSETS[i % TREE_FRUIT_OFFSETS.length];
    const fruitX = screenX + drawSize * offset.x - fruitSize / 2;
    const fruitY = screenY + drawSize * offset.y - fruitSize / 2;
    ctx.drawImage(sprite, fruitX, fruitY, fruitSize, fruitSize);
  }
}

function drawPlantedTrees() {
  if (!state.world || state.plantedTrees.size === 0) {
    return;
  }

  const serverNowMs = utils.getServerNowMs(state);
  // compute the logical dimensions once per frame so browser zoom / DPR
  // doesn’t make our visibility clipping values inconsistent.
  const cssW = canvas.clientWidth || canvas.width;
  const cssH = canvas.clientHeight || canvas.height;

  for (const tree of state.plantedTrees.values()) {
    const seed = state.seedDefs.get(tree.seedId);
    if (!seed) {
      continue;
    }

    const scale = getTreeGrowthScale(seed, serverNowMs, tree.plantedAtMs);
    if (!scale) {
      continue;
    }

    const stalkSprite = getTreeSprite(seed, seed.TREE?.STALK);
    const leavesSprite = getTreeSprite(seed, seed.TREE?.LEAVES);
    if (!stalkSprite && !leavesSprite) {
      continue;
    }

    // trees grow from the ground up, so scale around the tile's bottom
    // center instead of stretching from the top-left corner.
    const drawSize = TILE_SIZE * scale * state.camera.zoom;
    const centerX = (tree.x * TILE_SIZE + TILE_SIZE / 2 - state.camera.x) * state.camera.zoom;
    const bottomY = (tree.y * TILE_SIZE + TILE_SIZE - state.camera.y) * state.camera.zoom;
    const screenX = centerX - drawSize / 2;
    const screenY = bottomY - drawSize;

    if (
      screenX + drawSize < -8 ||
      screenY + drawSize < -8 ||
      screenX > cssW + 8 ||
      screenY > cssH + 8
    ) {
      continue;
    }

    if (stalkSprite) {
      ctx.drawImage(stalkSprite, screenX, screenY, drawSize, drawSize);
    }
    if (leavesSprite) {
      ctx.drawImage(leavesSprite, screenX, screenY, drawSize, drawSize);
    }
    if (isTreeReadyToHarvest(seed, serverNowMs, tree.plantedAtMs)) {
      drawTreeFruits(tree, seed, screenX, screenY, drawSize);
    }
  }
}

function beginLoadingForUser(username) {
  authWorldFlow.beginLoadingForUser(username);
}

async function runPostLoginLoadingFlow() {
  await authWorldFlow.runPostLoginLoadingFlow();
}

async function auth(action) {
  await authWorldFlow.auth(action);
}

async function authGuest() {
  await authWorldFlow.authGuest();
}

async function refreshGuestSessionIfNeeded() {
  await authWorldFlow.refreshGuestSessionIfNeeded();
}

async function loadWorldList() {
  await authWorldFlow.loadWorldList();
}

function canManageWorldLock() {
  const player = state.players.get(state.selfId);
  return String(player?.worldRole || "") === "owner";
}

function canEditDoorSettings() {
  if (!state.worldLock) return false;
  if (state.worldLock.publicAccess === true) {
    return true;
  }
  const role = String(state.players.get(state.selfId)?.worldRole || "");
  return role === "owner" || role === "admin";
}

function renderWorldLockToolbar() {
  if (!worldLockToolbar) {
    return;
  }
  worldLockToolbar.classList.toggle("hidden", !state.worldEditOverlay);
  const lock = state.worldLock;
  if (!lock) {
    worldLockStatus.textContent = state.placingWorldLock
      ? "Click a tile to place your World Lock."
      : "No World Lock yet. Place one to claim this world.";
    placeWorldLockBtn.classList.toggle("hidden", !!state.placingWorldLock);
    placeWorldLockBtn.disabled = false;
    return;
  }

  const publicAccess = lock.publicAccess ? "Public building is on" : "Private world";
  worldLockStatus.textContent = `Owner: ${lock.ownerName || "Player"} · ${publicAccess}`;
  placeWorldLockBtn.classList.add("hidden");
}

function renderWorldLockPlayerOptions() {
  if (!worldLockPlayerSelect) {
    return;
  }
  const availablePlayers = [...state.players.values()].filter((player) =>
    player.id !== state.selfId &&
    !["owner", "admin"].includes(String(player.worldRole || "")),
  );
  worldLockPlayerSelect.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = availablePlayers.length ? "Choose a player" : "No other players in this world";
  worldLockPlayerSelect.append(placeholder);
  for (const player of availablePlayers) {
    const option = document.createElement("option");
    option.value = String(player.id);
    option.textContent = String(player.username || "Player");
    worldLockPlayerSelect.append(option);
  }
  worldLockGrantBtn.disabled = availablePlayers.length === 0;
}

function renderWorldLockAdminList() {
  if (!worldLockAdminList) {
    return;
  }
  worldLockAdminList.replaceChildren();
  const lock = state.worldLock;
  const admins = Array.isArray(lock?.adminProfiles)
    ? lock.adminProfiles
    : (Array.isArray(lock?.admins) ? lock.admins.map((username) => ({ username })) : []);
  if (admins.length === 0) {
    const emptyState = document.createElement("p");
    emptyState.textContent = "No world admins yet.";
    worldLockAdminList.append(emptyState);
    return;
  }

  for (const admin of admins) {
    const row = document.createElement("div");
    row.className = "worldLockAdmin";
    const name = document.createElement("span");
    name.textContent = String(admin?.username || "Player");
    row.append(name);

    if (admin?.profileKey) {
      const removeButton = document.createElement("button");
      removeButton.type = "button";
      removeButton.textContent = "Remove";
      removeButton.addEventListener("click", () => {
        worldLockSettingsError.textContent = "";
        if (!sendWs({ type: "world_lock_update", removeAdminKey: String(admin.profileKey) })) {
          worldLockSettingsError.textContent = "The world connection is unavailable.";
        }
      });
      row.append(removeButton);
    }
    worldLockAdminList.append(row);
  }
}

function openWorldLockSettings() {
  if (!canManageWorldLock() || !state.worldLock) {
    return;
  }
  worldLockSettingsError.textContent = "";
  worldLockPublicAccess.checked = !!state.worldLock.publicAccess;
  renderWorldLockPlayerOptions();
  renderWorldLockAdminList();
  worldLockSettingsOverlay.classList.remove("hidden");
}

function closeWorldLockSettings() {
  worldLockSettingsOverlay.classList.add("hidden");
}

function toggleWorldEditOverlay() {
  state.worldEditOverlay = !state.worldEditOverlay;
  if (!state.worldEditOverlay) {
    state.placingWorldLock = false;
  }
  renderWorldLockToolbar();
}

function handleWorldTileClick(tileX, tileY) {
  if (state.placingWorldLock) {
    sendWs({ type: "world_lock_place", x: tileX, y: tileY });
    state.placingWorldLock = false;
    renderWorldLockToolbar();
    return true;
  }

  const lock = state.worldLock;
  if (state.worldEditOverlay && lock && lock.x === tileX && lock.y === tileY) {
    if (canManageWorldLock()) {
      openWorldLockSettings();
      return true;
    }
  }
  return false;
}

function handleDoorTileClick(tileX, tileY) {
  if (!state.world) {
    return false;
  }
  const index = tileY * state.world.width + tileX;
  const tileId = Number(state.world.foreground?.[index] || 0);
  const blockType = String(state.blockDefs.get(tileId)?.BLOCK_TYPE || "").toUpperCase();
  if (blockType !== "DOOR_ENTERABLE" && blockType !== "DOOR_WALKABLE") {
    return false;
  }

  if (!canEditDoorSettings()) {
    return true;
  }

  const config = state.world.doorConfigs?.[index] || {};
  activeDoorWrenchTile = { x: tileX, y: tileY, blockType };
  doorEnterableFields.classList.toggle("hidden", blockType !== "DOOR_ENTERABLE");
  doorWalkableFields.classList.toggle("hidden", blockType !== "DOOR_WALKABLE");
  doorIdInput.value = String(config.doorId || "");
  doorLabelInput.value = String(config.label || "");
  doorTargetWorldInput.value = String(config.targetWorld || "");
  doorTargetIdInput.value = String(config.targetDoorId || "");
  doorWalkableInput.checked = config.walkable === true;
  for (const input of [doorIdInput, doorLabelInput, doorTargetWorldInput, doorTargetIdInput, doorWalkableInput]) {
    input.disabled = false;
  }
  doorWrenchSave.disabled = false;
  if (blockType === "DOOR_WALKABLE") {
    const accessHint = "Players with world access can always pass through. This setting only grants passage to everyone else.";
    doorWrenchPermission.textContent = accessHint;
  } else {
    doorWrenchPermission.textContent = "Door IDs are case-insensitive. Leave the destination door ID blank to use the world's main door.";
  }
  doorWrenchError.textContent = "";
  doorWrenchOverlay.classList.remove("hidden");
  return true;
}

function closeDoorWrench() {
  doorWrenchOverlay.classList.add("hidden");
  activeDoorWrenchTile = null;
}

function saveDoorWrenchSettings() {
  if (!activeDoorWrenchTile) {
    return;
  }
  doorWrenchError.textContent = "";
  const payload = {
    type: "door_config_update",
    x: activeDoorWrenchTile.x,
    y: activeDoorWrenchTile.y,
  };
  if (activeDoorWrenchTile.blockType === "DOOR_ENTERABLE") {
    payload.doorId = doorIdInput.value.trim();
    payload.label = doorLabelInput.value.trim();
    payload.targetWorld = doorTargetWorldInput.value.trim();
    payload.targetDoorId = doorTargetIdInput.value.trim();
  } else {
    payload.walkable = doorWalkableInput.checked;
  }
  if (!sendWs(payload)) {
    doorWrenchError.textContent = "The world connection is unavailable.";
    return;
  }
  doorWrenchError.textContent = "Saving door settings...";
}

function handleSocketMessage(msg) {
  if (msg.type === "connected") {
    state.selfId = msg.id;
    return;
  }

  if (msg.type === "pong") {
    const sentAt = Number(msg.clientSentAt);
    if (Number.isFinite(sentAt)) {
      state.debugPingMs = Math.max(0, performance.now() - sentAt);
    }
    return;
  }

  if (msg.type === "error") {
    worldError.textContent = msg.message;
    gameStatus.textContent = msg.message;
    return;
  }

  if (msg.type === "gems_update") {
    state.gems = Math.max(0, Number(msg.gems) || 0);
    updateGemUi();
    if (state.storeOpen) renderStore();
    return;
  }

  if (msg.type === "store_catalog_update") {
    state.storeItems = Array.isArray(msg.store) ? msg.store : [];
    if (state.storeOpen) {
      storeStatus.textContent = state.storeItems.length ? "" : "The store is empty right now.";
      renderStore();
    }
    return;
  }

  if (msg.type === "store_purchase_result") {
    state.storePurchasesPending.clear();
    const receivedCount = Array.isArray(msg.contents) ? msg.contents.length : 0;
    storeStatus.textContent = msg.ok
      ? `Purchased ${String(msg.name || "item")}.${receivedCount ? ` Received ${receivedCount} different item type${receivedCount === 1 ? "" : "s"}.` : ""}`
      : String(msg.message || "The purchase could not be completed.");
    if (msg.ok && msg.isLootBundle && Array.isArray(msg.contents)) {
      showLootBundleRewards(msg.name, msg.contents);
    }
    renderStore();
    return;
  }

  if (msg.type === "player_health") {
    const health = Number(msg.health);
    const maxHealth = Number(msg.maxHealth);
    if (Number.isFinite(health) && Number.isFinite(maxHealth) && maxHealth > 0) {
      state.health = Math.max(0, Math.min(maxHealth, health));
      state.maxHealth = maxHealth;
      updateHealthUi();
    }
    return;
  }

  if (msg.type === "player_died") {
    if (msg.id === state.selfId) {
      void gameSound.play("DeathSound");
    } else {
      playGameSound("DeathSound", msg.x, msg.y);
    }
    return;
  }

  if (msg.type === "block_triggered") {
    const blockType = String(msg.blockType || "").trim().toUpperCase();
    const tileX = Number(msg.x);
    const tileY = Number(msg.y);
    if ((blockType === "BOUNCE" || blockType === "BOUNCE_ROUND") &&
        state.world &&
        Number.isInteger(tileX) &&
        Number.isInteger(tileY) &&
        tileX >= 0 && tileX < state.world.width &&
        tileY >= 0 && tileY < state.world.height) {
      state.triggeredBlockTiles.set(
        tileY * state.world.width + tileX,
        performance.now() + 300,
      );
      updateWorldRenderTile(tileX, tileY);
    }
    const soundType = String(msg.soundType || "").trim().toLowerCase();
    const soundTypesByBlock = {
      HURT: ["burn", "magic"],
      BURN: ["burn", "magic"],
      DEATH: ["sting", "explosion"],
      BOUNCE: ["boing", "spring"],
      BOUNCE_ROUND: ["boing", "spring"],
    };
    const soundTypes = soundTypesByBlock[blockType];
    if (!soundTypes?.includes(soundType)) {
      return;
    }

    const soundGroup = blockType === "HURT" || blockType === "BURN"
      ? "Hurt"
      : blockType === "DEATH"
        ? "Death"
        : "Bounce";
    playGameSound(`${soundGroup}${soundTypeSuffix(soundType)}Sound`, msg.x, msg.y);
    return;
  }

  if (msg.type === "player_bounce") {
    const blockType = String(msg.blockType || "").trim().toUpperCase();
    const velocityX = Number(msg.velocityX);
    const velocityY = Number(msg.velocityY);
    if (Number.isFinite(velocityX) && blockType !== "BOUNCE") {
      state.velocity.x = velocityX;
    }
    if (Number.isFinite(velocityY)) {
      state.velocity.y = velocityY;
    }
    state.bounceSlippery = blockType === "BOUNCE_ROUND";
    state.onGround = false;
    state.jumpQueued = false;
    return;
  }

  if (msg.type === "door_travel") {
    const world = String(msg.world || "").trim();
    if (!world || !state.token) {
      return;
    }
    sendWs({
      type: "join_world",
      world,
      token: state.token,
      arrivalDoorId: String(msg.arrivalDoorId || ""),
    });
    return;
  }

  if (msg.type === "world_exit") {
    leaveWorld();
    return;
  }

  if (msg.type === "world_snapshot") {
    resetReconnectState();
    closeDoorWrench();
    state.world = msg.world;
    state.storeItems = Array.isArray(msg.store) ? msg.store : [];
    state.storePurchasesPending.clear();
    state.selectedStoreId = "";
    state.world.doorConfigs = state.world.doorConfigs || {};
    state.worldLock = msg.world.worldLock || null;
    state.worldEditOverlay = false;
    state.placingWorldLock = false;
    // initialize weather offsets for layer animation
    state.weatherOffsets = [];
    state.weatherCameraPosition = null;
    state.serverTimeOffsetMs = Number(msg.serverTimeMs || Date.now()) - Date.now();
    if (!Array.isArray(state.world.foreground)) {
      state.world.foreground = Array.isArray(state.world.tiles) ? state.world.tiles : [];
    }
    if (!Array.isArray(state.world.background)) {
      state.world.background = new Array(state.world.foreground.length).fill(0);
    }
    state.selfId = msg.selfId;
    state.gems = Number(msg.gems || 0);
    state.health = Math.max(0, Number(msg.health ?? 100) || 0);
    state.maxHealth = Math.max(1, Number(msg.maxHealth ?? 100) || 100);
    state.bounceSlippery = false;
    // inventory slot limit from server (persisted per-user)
    state.inventorySlotLimit = Number(msg.inventorySlots || state.inventorySlotLimit || 20);
    // ensure debug input reflects new value
    updateNetworkSimInputsFromState();
    updateGemUi();
    updateHealthUi();
    inventory.applyInventorySnapshot(msg.inventory || []);
    state.players.clear();
    applyGemDropSnapshot(msg.world.gemDrops || []);
    applySeedDropSnapshot(msg.world.seedDrops || []);
    applyPlantedTreeSnapshot(msg.world.plantedTrees || []);
    applyPinataSnapshot(msg.world.pinatas || []);
    state.tileDamage.clear();
    state.triggeredBlockTiles.clear();
    for (const damageState of msg.world.tileDamage || []) {
      setTileDamage(damageState);
    }
    worldUtils.rebuildWorldRenderCache();

    for (const player of msg.world.players) {
      initializeRemotePlayerTracking(player);
      state.players.set(player.id, player);
      if (player.id === state.selfId) {
        state.me.x = player.x;
        state.me.y = player.y;
        state.velocity.x = 0;
        state.velocity.y = 0;
        state.bounceSlippery = false;
        state.onGround = false;
        state.jumpQueued = false;
        state.lastUpdateAt = performance.now();
      }
    }
    playGameSound("JoinWorldSound", state.me.x, state.me.y);
    renderWorldLockToolbar();
    renderWorldLockPlayerOptions();

    appendChatLine("system", `Joined world ${msg.world.name}`);
    state.flyEnabled = false;
    state.noclipEnabled = false;
    pauseMenu.updatePauseInfo();

    gameStatus.textContent = `World: ${msg.world.name} | Players: ${state.players.size}`;
    showNewsWidget(msg.news);
    showScreen("game");
    return;
  }

  if (msg.type === "weather_changed") {
    if (state.world) {
      state.world.weather = Number(msg.weather || 0);
      state.weatherOffsets = [];
      state.weatherCameraPosition = null;
    }
    return;
  }

  if (msg.type === "news") {
    showNewsWidget(msg.news);
    return;
  }

  if (msg.type === "world_editor_updated" && state.world) {
    state.world.width = Number(msg.width);
    state.world.height = Number(msg.height);
    state.world.foreground = Array.isArray(msg.foreground) ? msg.foreground : [];
    state.world.background = Array.isArray(msg.background) ? msg.background : [];
    state.world.tiles = state.world.foreground;
    state.world.door = msg.door || state.world.door;
    state.world.doorConfigs = msg.doorConfigs || {};
    if (Object.prototype.hasOwnProperty.call(msg, "worldLock")) {
      state.worldLock = msg.worldLock || null;
      renderWorldLockToolbar();
    }
    state.players.clear();
    for (const player of msg.players || []) {
      initializeRemotePlayerTracking(player);
      state.players.set(player.id, player);
      if (player.id === state.selfId) {
        state.me.x = player.x;
        state.me.y = player.y;
        state.velocity.x = 0;
        state.velocity.y = 0;
        state.bounceSlippery = false;
      }
    }
    state.tileDamage.clear();
    state.triggeredBlockTiles.clear();
    worldUtils.rebuildWorldRenderCache();
    gameStatus.textContent = `World: ${state.world.name} | Players: ${state.players.size}`;
    pauseMenu.updatePauseInfo();
    return;
  }

  if (!state.world) {
    return;
  }

  if (msg.type === "door_used" || msg.type === "door_walked") {
    playDoorSound(msg.x, msg.y);
    return;
  }

  if (msg.type === "door_config_updated") {
    const index = Number(msg.y) * state.world.width + Number(msg.x);
    if (Number.isInteger(index) && index >= 0 && index < state.world.foreground.length) {
      state.world.doorConfigs = state.world.doorConfigs || {};
      if (msg.config && typeof msg.config === "object") {
        state.world.doorConfigs[index] = msg.config;
      } else {
        delete state.world.doorConfigs[index];
      }
    }
    if (
      activeDoorWrenchTile &&
      activeDoorWrenchTile.x === Number(msg.x) &&
      activeDoorWrenchTile.y === Number(msg.y) &&
      msg.playerId === state.selfId
    ) {
      doorWrenchError.textContent = "Door settings saved.";
    }
    return;
  }

  if (msg.type === "player_profile_updated") {
    const player = state.players.get(msg.id);
    if (player) {
      player.username = String(msg.username || player.username || "player");
      player.nameColor = String(msg.nameColor || "#FFFFFF");
      player.skinColor = String(msg.skinColor || player.skinColor || "#F3C151");
      player.permissionLevel = String(msg.permissionLevel || "Player");
      player.worldRole = String(msg.worldRole || player.worldRole || "player");
      if (player.id === state.selfId) {
        pauseMenu.updateSkinColor();
        if (!canEditDoorSettings()) {
          closeDoorWrench();
        }
      }
      renderWorldLockToolbar();
      renderWorldLockPlayerOptions();
    }
    return;
  }

  if (msg.type === "world_lock_updated") {
    state.worldLock = msg.worldLock || null;
    if (!canEditDoorSettings()) {
      closeDoorWrench();
    }
    renderWorldLockToolbar();
    renderWorldLockPlayerOptions();
    renderWorldLockAdminList();
    if (!worldLockSettingsOverlay.classList.contains("hidden")) {
      worldLockPublicAccess.checked = !!state.worldLock?.publicAccess;
    }
    return;
  }

  if (msg.type === "player_joined") {
    initializeRemotePlayerTracking(msg.player);
    state.players.set(msg.player.id, msg.player);
    if (msg.player.id !== state.selfId) {
      playGameSound("JoinWorldSound", msg.player.x, msg.player.y);
    }
    renderWorldLockPlayerOptions();
    pauseMenu.updatePauseInfo();
    gameStatus.textContent = `World: ${state.world.name} | Players: ${state.players.size}`;
    const joinedName = msg.player.username || "player";
    appendChatLine("system", `${joinedName} joined`);
    addTransientSystemBubble(msg.player.x, msg.player.y, `${joinedName} joined`);
    return;
  }

  if (msg.type === "player_left") {
    const leaving = state.players.get(msg.id);
    if (!leaving) {
      gameStatus.textContent = `World: ${state.world.name} | Players: ${state.players.size}`;
      return;
    }

    const username = leaving.username || "player";
    playGameSound("LeaveWorldSound", leaving.x, leaving.y);
    appendChatLine("system", `${username} has left.`);

    const anchorX = Number.isFinite(leaving.renderX) ? leaving.renderX : leaving.x;
    const anchorY = Number.isFinite(leaving.renderY) ? leaving.renderY : leaving.y;
    addTransientSystemBubble(anchorX, anchorY, `${username} has left.`);

    state.players.delete(msg.id);
    renderWorldLockPlayerOptions();
    pauseMenu.updatePauseInfo();
    gameStatus.textContent = `World: ${state.world.name} | Players: ${state.players.size}`;
    return;
  }

  if (msg.type === "inventory_slots") {
    // server told us our slot limit changed
    state.inventorySlotLimit = Number(msg.inventorySlots || state.inventorySlotLimit || 20);
    updateNetworkSimInputsFromState();
    inventory.renderInventoryDrawer();
    return;
  }

  if (msg.type === "player_moved") {
    if (msg.id === state.selfId) {
      // Ignore routine self echoes, but allow authoritative teleport snaps.
      if (msg.teleport) {
        state.me.x = Number(msg.x) || state.me.x;
        state.me.y = Number(msg.y) || state.me.y;
        state.velocity.x = 0;
        state.velocity.y = 0;
        state.bounceSlippery = false;
        state.onGround = false;
        state.jumpQueued = false;

        const selfPlayer = state.players.get(state.selfId);
        if (selfPlayer) {
          selfPlayer.x = state.me.x;
          selfPlayer.y = state.me.y;
          selfPlayer.targetX = state.me.x;
          selfPlayer.targetY = state.me.y;
          selfPlayer.renderX = state.me.x;
          selfPlayer.renderY = state.me.y;
          selfPlayer.netVx = 0;
          selfPlayer.netVy = 0;
          selfPlayer.lastNetUpdateAt = performance.now();
        }
      }
      return;
    }

    const existing = state.players.get(msg.id);
    if (existing) {
      const now = performance.now();
      const prevX = existing.x;
      const prevY = existing.y;
      if (!Number.isFinite(existing.renderX) || !Number.isFinite(existing.renderY)) {
        initializeRemotePlayerTracking(existing);
      }

      const previousTargetX = Number.isFinite(existing.targetX) ? existing.targetX : existing.x;
      const previousTargetY = Number.isFinite(existing.targetY) ? existing.targetY : existing.y;
      const previousUpdateAt = Number.isFinite(existing.lastNetUpdateAt)
        ? existing.lastNetUpdateAt
        : now;
      const dtSeconds = Math.max(0.016, (now - previousUpdateAt) / 1000);

      existing.x = msg.x;
      existing.y = msg.y;
      existing.targetX = msg.x;
      existing.targetY = msg.y;
      existing.netVx = (msg.x - previousTargetX) / dtSeconds;
      existing.netVy = (msg.y - previousTargetY) / dtSeconds;
      existing.lastNetUpdateAt = now;

      const deltaX = msg.x - prevX;
      const deltaY = msg.y - prevY;
      const movedDistance = Math.hypot(deltaX, deltaY);
      if (movedDistance >= SELF_TELEPORT_SNAP_DISTANCE + SELF_RECONCILE_SNAP_DISTANCE) {
        existing.renderX = msg.x;
        existing.renderY = msg.y;
      }
    }
    return;
  }

  if (msg.type === "chat_message") {
    const username = String(msg.username || "player");
    const messageText = String(msg.message || "").trim();
    if (!messageText) {
      return;
    }

    appendChatLine("player", messageText, username, msg.nameColor);
    setPlayerChatBubble(String(msg.id || ""), messageText);
    return;
  }

  if (msg.type === "system_message") {
    const messageText = String(msg.message || "").trim();
    if (messageText) {
      appendChatLine("system", messageText);
    }
    return;
  }

  if (msg.type === "splice_result") {
    const messageText = String(msg.message || "").trim();
    if (!messageText) {
      return;
    }

    appendChatLine("system", messageText);
    setPlayerChatBubble(String(msg.playerId || state.selfId || ""), messageText);
    return;
  }

  if (msg.type === "server_update") {
    const messageText = String(msg.message || "Game is updating. You will be disconnected");
    const countdown = Number(msg.countdown);

    // show in chat drawer if in-game / loading / world
    appendChatLine("system", messageText);
    state.reloadOnReconnect = true;
    if (!Number.isFinite(countdown) || countdown <= 0) {
      try {
        if (state.ws) {
          state.ws.close();
        }
      } catch (e) {
        // ignore
      }
    }

    // ensure chat drawer is visible if available
    try {
      if (screens.loading && screens.loading.classList.contains("active")) {
        setLoadingChatLogOpen(true);
      } else if (screens.world && screens.world.classList.contains("active")) {
        setWorldChatLogOpen(true);
      } else if (screens.game && screens.game.classList.contains("active")) {
        setChatLogOpen(true);
      }
    } catch (e) {
      // ignore
    }

    // also show a banner on main/login screens so users waiting at menu see it
    if (mainError && (screens.main.classList.contains("active") || screens.login.classList.contains("active"))) {
      mainError.textContent = messageText;
    }

    return;
  }

  if (msg.type === "command_state") {
    state.flyEnabled = !!msg.flyEnabled;
    state.noclipEnabled = !!msg.noclipEnabled;
    return;
  }

  if (msg.type === "tile_updated" && state.world) {
    const tileX = Number(msg.x);
    const tileY = Number(msg.y);
    const index = tileY * state.world.width + tileX;
    if (
      Number.isInteger(tileX) &&
      Number.isInteger(tileY) &&
      index >= 0 &&
      index < state.world.foreground.length
    ) {
      const oldForeground = Number(state.world.foreground[index]) || 0;
      const oldBackground = Number(state.world.background[index]) || 0;
      const nextForeground = Number(msg.foreground ?? msg.tile ?? 0);
      const nextBackground = Number(msg.background ?? 0);
      playTileChangeSounds(oldForeground, nextForeground, tileX, tileY);
      playTileChangeSounds(oldBackground, nextBackground, tileX, tileY);
      state.world.foreground[index] = nextForeground;
      state.world.background[index] = nextBackground;
      worldUtils.removeDoorConfigForNonDoorTile(state.world, index, nextForeground, state.blockDefs);
    }
    clearTileDamageAt(msg.x, msg.y);
    updateWorldRenderTileArea(msg.x, msg.y);
    return;
  }

  if (msg.type === "tile_damage_update") {
    const tileX = Number(msg.x);
    const tileY = Number(msg.y);
    const index = tileY * (state.world?.width || 0) + tileX;
    const tileId = msg.layer === "background"
      ? Number(state.world?.background?.[index] || 0)
      : Number(state.world?.foreground?.[index] || 0);
    playBlockSound("punch", tileId, tileX, tileY);
    setTileDamage(msg);
    return;
  }

  if (msg.type === "tree_damage_update") {
    setTileDamage({ x: msg.x, y: msg.y, hits: msg.hits, maxHits: msg.maxHits, layer: "tree" });
    return;
  }

  if (msg.type === "tree_punched") {
    playGameSound("TreePunchSound", msg.x, msg.y);
    return;
  }

  if (msg.type === "tile_damage_clear") {
    clearTileDamageAt(Number(msg.x), Number(msg.y), msg.layer ? String(msg.layer) : null);
    return;
  }

  if (msg.type === "gem_drop_spawn") {
    upsertGemDrop(msg.drop);
    return;
  }

  if (msg.type === "gem_drop_remove") {
    removeGemDropById(msg.id);
    return;
  }

  if (msg.type === "gem_drop_remove_batch") {
    const ids = Array.isArray(msg.ids) ? msg.ids : [];
    for (const id of ids) {
      removeGemDropById(id);
    }
    return;
  }

  if (msg.type === "gem_count") {
    state.gems = Number(msg.gems || 0);
    updateGemUi();
    if (state.storeOpen) renderStore();
    return;
  }

  if (msg.type === "gem_collected") {
    playGameSound("GemCollectSound", msg.x, msg.y);
    return;
  }

  if (msg.type === "item_collected") {
    playGameSound("ItemPickupSound", msg.x, msg.y);
    return;
  }

  if (msg.type === "seed_drop_spawn") {
    const rawDrop = msg.drop || {};
    const dropItemId = Number(rawDrop.itemId ?? rawDrop.item_id ?? rawDrop.seedId ?? rawDrop.seed_id);
    const dropItemType = rawDrop.itemType ?? rawDrop.item_type ?? "seed";
    maybeRefreshDefinitionsForItem(dropItemId, dropItemType);
    upsertSeedDrop(msg.drop);
    return;
  }

  if (msg.type === "seed_drop_remove") {
    removeSeedDropById(msg.id);
    return;
  }

  if (msg.type === "seed_drop_remove_batch") {
    const ids = Array.isArray(msg.ids) ? msg.ids : [];
    for (const id of ids) {
      removeSeedDropById(id);
    }
    return;
  }

  // pinata messages
  if (msg.type === "pinata_spawn") {
    console.log("[client] pinata_spawn received", msg.pinata);
    upsertPinata(msg.pinata);
    // place a transient bubble so player can see where it appeared
    addTransientSystemBubble(Number(msg.pinata.x || 0), Number(msg.pinata.y || 0), "Pinata spawned!");
    return;
  }

  if (msg.type === "pinata_update") {
    const id = String(msg.id || "").trim();
    const strength = msg.strength;
    if (id && Number.isFinite(strength)) {
      const existing = state.pinatas.get(id);
      if (existing) {
        existing.strength = Math.max(0, Math.floor(strength));
      }
    }
    return;
  }

  if (msg.type === "pinata_remove") {
    removePinataById(msg.id);
    return;
  }

  if (msg.type === "seed_collected") {
    const drops = Array.isArray(msg.drops) ? msg.drops : [];
    if (drops.length > 0) {
      const label = drops
        .map((entry) => {
          const itemId = Math.floor(Number(entry.itemId ?? entry.item_id ?? entry.seedId ?? entry.seed_id) || 0);
          const itemType = utils.normalizeItemType(entry.itemType ?? entry.item_type ?? "seed", "seed");
          const count = Math.max(1, Math.floor(Number(entry.count) || 1));
          const itemName = utils.getItemDisplayName(itemId, itemType, state);
          return `${itemName} x${count}`;
        })
        .join(", ");
      appendChatLine("system", `Picked up ${label}`);
    }
    return;
  }

  if (msg.type === "inventory_update") {
    const incomingItems = Array.isArray(msg.inventory) ? msg.inventory : [];
    for (const entry of incomingItems) {
      if (!entry || typeof entry !== "object") {
        continue;
      }

      const itemId = Number(entry.itemId ?? entry.item_id ?? entry.seedId ?? entry.seed_id);
      const itemType = entry.itemType ?? entry.item_type ?? "seed";
      maybeRefreshDefinitionsForItem(itemId, itemType);
    }
    inventory.applyInventorySnapshot(msg.inventory || []);
    return;
  }

  if (msg.type === "tree_planted") {
    state.serverTimeOffsetMs = Number(msg.serverTimeMs || Date.now()) - Date.now();
    clearTileDamageAt(Number(msg.tree?.x), Number(msg.tree?.y), "tree");
    upsertPlantedTree(msg.tree);
    if (msg.playPlantSound === true) {
      playGameSound("TreePlantSound", msg.tree?.x, msg.tree?.y);
    }
    return;
  }

  if (msg.type === "tree_removed") {
    clearTileDamageAt(Number(msg.x), Number(msg.y), "tree");
    if (msg.harvested === true) {
      playGameSound("TreeHarvestSound", msg.x, msg.y);
    }
    removePlantedTree(msg);
  }
}

function connectSocket() {
  console.log("[network] attempting websocket connection");
  return networkClient.connectSocket().then(() => {
    console.log("[network] websocket open");
  }).catch((err) => {
    console.warn("[network] websocket failed", err);
    throw err;
  });
}

function sendWs(payload) {
  return networkClient.sendWs(payload);
}

// wire the inventory helper so it can send drop requests
inventory.setSendWs(sendWs);

function playGameSound(slot, x, y) {
  const soundX = Number(x);
  const soundY = Number(y);
  if (!Number.isFinite(soundX) || !Number.isFinite(soundY)) {
    return;
  }
  void gameSound.play(slot, { x: soundX, y: soundY }, state.me);
}

function soundTypeSuffix(value) {
  return String(value || "generic")
    .trim()
    .toLowerCase()
    .replace(/[-\s]+/g, "_")
    .split("_")
    .filter(Boolean)
    .map((part) => part[0].toUpperCase() + part.slice(1))
    .join("");
}

function playBlockSound(action, blockId, x, y) {
  const block = state.blockDefs.get(Math.floor(Number(blockId)));
  if (!block) {
    return;
  }

  const blockType = String(block.BLOCK_TYPE || "").toUpperCase();
  if (blockType === "WORLD_LOCK") {
    const soundType = String(block.WORLD_LOCK_SOUND_TYPE || "generic").toLowerCase();
    if (["generic", "heavy", "crystal"].includes(soundType)) {
      playGameSound(`WorldLock${soundTypeSuffix(soundType)}`, x, y);
    }
    return;
  }

  const typeField = action === "place" ? "PLACE_SOUND_TYPE" : "BREAK_SOUND_TYPE";
  const soundType = String(block[typeField] || "generic").toLowerCase();
  if (!["generic", "sandy", "hard", "super_hard", "metal"].includes(soundType)) {
    return;
  }
  const actionName = action === "place" ? "Place" : action === "punch" ? "Punch" : "Break";
  playGameSound(`Block${actionName}${soundTypeSuffix(soundType)}`, x, y);
}

function playTileChangeSounds(oldBlockId, newBlockId, x, y) {
  const previous = Number(oldBlockId) || 0;
  const next = Number(newBlockId) || 0;
  if (previous === next) {
    return;
  }
  if (previous > 0) {
    playBlockSound("break", previous, x, y);
  }
  if (next > 0) {
    playBlockSound("place", next, x, y);
  }
}

function playDoorSound(x, y) {
  if (!state.world) {
    return;
  }
  const tileX = Number(x);
  const tileY = Number(y);
  const index = tileY * state.world.width + tileX;
  if (
    !Number.isInteger(tileX) ||
    !Number.isInteger(tileY) ||
    tileX < 0 ||
    tileX >= state.world.width ||
    tileY < 0 ||
    tileY >= state.world.height
  ) {
    return;
  }
  const blockId = Number(state.world.foreground[index]) || 0;
  const block = state.blockDefs.get(blockId);
  if (!block || !["DOOR_ENTERABLE", "DOOR_WALKABLE"].includes(String(block.BLOCK_TYPE || "").toUpperCase())) {
    return;
  }
  const soundType = String(block.DOOR_SOUND_TYPE || "generic").toLowerCase();
  if (["generic", "portal", "spring"].includes(soundType)) {
    playGameSound(`Door${soundTypeSuffix(soundType)}`, tileX, tileY);
  }
}

async function enterWorld(targetWorldName = null) {
  await authWorldFlow.enterWorld(targetWorldName);
}

function leaveWorld() {
  if (state.world) {
    playGameSound("LeaveWorldSound", state.me.x, state.me.y);
  }
  state.worldEditOverlay = false;
  state.placingWorldLock = false;
  closeWorldLockSettings();
  renderWorldLockToolbar();
  authWorldFlow.leaveWorld();
}

function logout() {
  state.worldEditOverlay = false;
  state.placingWorldLock = false;
  closeWorldLockSettings();
  renderWorldLockToolbar();
  authWorldFlow.logout();
}

playBtn.addEventListener("click", async () => {
  if (mainError) mainError.textContent = "";
  // resume any remembered session *after* the user presses Play; this
  // guarantees that the first thing a fresh visitor sees is the main menu
  // and no HTTP/WS activity begins until then.
  await resumeSession();
  showScreen("login");
});
backToMainBtn.addEventListener("click", () => showScreen("main"));
loginBtn.addEventListener("click", () => auth("login"));
registerBtn.addEventListener("click", () => auth("register"));
guestBtn.addEventListener("click", authGuest);
joinWorldBtn.addEventListener("click", () => enterWorld());
refreshWorldsBtn.addEventListener("click", loadWorldList);
logoutBtn.addEventListener("click", logout);
itemSelectHud?.addEventListener("change", () => {
  const nextId = Number(itemSelectHud.value);
  if (state.creativeEnabled) {
    state.creativePlaceType = "seed";
  }
  inventory.setSelectedItem(Number.isFinite(nextId) ? Math.floor(nextId) : -1, "seed");
});

passwordInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    auth("login");
  }
});

worldInput.addEventListener("keydown", (event) => {
  // only trigger when the world selection screen is actually showing. this
  // avoids stray key events (e.g. the Enter used to submit the login form) that
  // happen to bubble to the hidden input and immediately kick off a join.
  if (event.key === "Enter" && screens.world.classList.contains("active")) {
    enterWorld();
  }
});

chatDebug.bindControls();
pauseMenu.bindControls();
inputController.bindControls();

placeWorldLockBtn.addEventListener("click", () => {
  if (state.worldLock) {
    return;
  }
  state.placingWorldLock = true;
  renderWorldLockToolbar();
});
worldLockSettingsClose.addEventListener("click", closeWorldLockSettings);
worldLockSettingsOverlay.addEventListener("click", (event) => {
  if (event.target === worldLockSettingsOverlay) {
    closeWorldLockSettings();
  }
});
doorWrenchClose.addEventListener("click", closeDoorWrench);
doorWrenchCancel.addEventListener("click", closeDoorWrench);
doorWrenchSave.addEventListener("click", saveDoorWrenchSettings);
doorWrenchOverlay.addEventListener("click", (event) => {
  if (event.target === doorWrenchOverlay) {
    closeDoorWrench();
  }
});
worldLockPublicAccess.addEventListener("change", () => {
  worldLockSettingsError.textContent = "";
  if (!sendWs({ type: "world_lock_update", publicAccess: worldLockPublicAccess.checked })) {
    worldLockSettingsError.textContent = "The world connection is unavailable.";
    worldLockPublicAccess.checked = !!state.worldLock?.publicAccess;
  }
});
worldLockGrantBtn.addEventListener("click", () => {
  const grantPlayerId = String(worldLockPlayerSelect.value || "");
  if (!grantPlayerId) {
    worldLockSettingsError.textContent = "Choose a player first.";
    return;
  }
  worldLockSettingsError.textContent = "";
  if (!sendWs({ type: "world_lock_update", grantPlayerId })) {
    worldLockSettingsError.textContent = "The world connection is unavailable.";
  }
});

inventoryDrawerHandle?.addEventListener("pointerdown", (event) => {
  if (!screens.game.classList.contains("active")) {
    return;
  }

  event.preventDefault();
  state.inventoryDrawerDragging = true;
  state.inventoryDrawerDragStartY = event.clientY;
  state.inventoryDrawerDragStartOffsetY = state.inventoryDrawerOffsetY;
  inventoryDrawerHandle.setPointerCapture?.(event.pointerId);
  inventoryDrawer?.classList.add("dragging");
});

inventoryDrawerHandle?.addEventListener("pointermove", (event) => {
  if (!state.inventoryDrawerDragging) {
    return;
  }

  event.preventDefault();
  const deltaY = event.clientY - state.inventoryDrawerDragStartY;
  applyInventoryDrawerPosition(state.inventoryDrawerDragStartOffsetY + deltaY, true);
});

const endInventoryDrawerDrag = (event) => {
  if (!state.inventoryDrawerDragging) {
    return;
  }

  state.inventoryDrawerDragging = false;
  inventoryDrawer?.classList.remove("dragging");
  inventoryDrawerHandle?.releasePointerCapture?.(event?.pointerId);
  applyInventoryDrawerPosition(state.inventoryDrawerOffsetY);
  const hiddenOffset = getInventoryDrawerHiddenOffset();
  state.inventoryOpen = state.inventoryDrawerOffsetY < hiddenOffset - 0.5;
};

inventoryDrawerHandle?.addEventListener("pointerup", endInventoryDrawerDrag);
inventoryDrawerHandle?.addEventListener("pointercancel", endInventoryDrawerDrag);
applyInventoryDrawerPosition(state.inventoryDrawerOffsetY);
inventory.renderInventoryDrawer();


function advanceWeatherLayers(deltaSeconds, cameraX, cameraY) {
  const weatherId = Number(state.world?.weather || 0);
  const definition = state.weatherDefs.get(weatherId);
  const previousCamera = state.weatherCameraPosition;
  state.weatherCameraPosition = { x: cameraX, y: cameraY };

  if (!definition || !Array.isArray(definition.LAYERS)) {
    return;
  }

  state.weatherOffsets = state.weatherOffsets || [];
  definition.LAYERS.forEach((layer, idx) => {
    const offsets = state.weatherOffsets[idx] || {
      x: Number(layer.offsetX) || 0,
      y: Number(layer.offsetY) || 0,
    };
    const parallaxX = Number(layer.PARALLAX_X ?? 1);
    const parallaxY = Number(layer.PARALLAX_Y ?? 1);
    const scrollX = Number(layer.SCROLL_X) || 0;
    const scrollY = Number(layer.SCROLL_Y) || 0;
    const cameraDeltaX = previousCamera ? cameraX - previousCamera.x : 0;
    const cameraDeltaY = previousCamera ? cameraY - previousCamera.y : 0;

    offsets.x += scrollX * deltaSeconds - cameraDeltaX / TILE_SIZE * (1 - parallaxX) * 0.5;
    offsets.y += scrollY * deltaSeconds - cameraDeltaY / TILE_SIZE * (1 - parallaxY) * 0.5;

    if (layer.LOOP_X) {
      if (layer.TILE) {
        const baseWidth = layer.TYPE === "atlas"
          ? Number(layer.ATLAS_TEXTURE?.w || 0)
          : Number(layer.RECT?.w || 0);
        const scale = layer.TYPE === "atlas" ? Number(layer.SCALE || 1) : 1;
        const width = Math.max(1, baseWidth * (Number.isFinite(scale) ? scale : 1));
        offsets.x = ((offsets.x % width) + width) % width;
      } else {
        const buffer = Number(layer.WRAP_BUFFER || 0);
        const viewWidth = (canvas.width || 0) + buffer * 2;
        if (viewWidth) offsets.x = ((offsets.x + buffer) % viewWidth + viewWidth) % viewWidth - buffer;
      }
    }

    if (layer.LOOP_Y) {
      if (layer.TILE) {
        const baseHeight = layer.TYPE === "atlas"
          ? Number(layer.ATLAS_TEXTURE?.h || 0)
          : Number(layer.RECT?.h || 0);
        const scale = layer.TYPE === "atlas" ? Number(layer.SCALE || 1) : 1;
        const height = Math.max(1, baseHeight * (Number.isFinite(scale) ? scale : 1));
        offsets.y = ((offsets.y % height) + height) % height;
      } else {
        const buffer = Number(layer.WRAP_BUFFER || 0);
        const viewHeight = (canvas.height || 0) + buffer * 2;
        if (viewHeight) offsets.y = ((offsets.y + buffer) % viewHeight + viewHeight) % viewHeight - buffer;
      }
    }

    state.weatherOffsets[idx] = offsets;
  });
}

function update() {
  if (!state.world || !state.selfId) {
    return;
  }

  if (state.storeOpen) {
    state.keys.clear();
    state.jumpQueued = false;
    state.lastUpdateAt = performance.now();
    return;
  }

  const now = performance.now();
  const deltaSeconds = Math.min(0.05, Math.max(0.001, (now - (state.lastUpdateAt || now)) / 1000));
  state.lastUpdateAt = now;

  // movement vector
  let moveX = 0;
  if (state.keys.has("a") || state.keys.has("arrowleft")) moveX -= 1;
  if (state.keys.has("d") || state.keys.has("arrowright")) moveX += 1;
  if (state.flyEnabled) {
    let moveY = 0;
    if (state.keys.has("w") || state.keys.has("arrowup") || state.keys.has(" ")) moveY -= 1;
    if (state.keys.has("s") || state.keys.has("arrowdown")) moveY += 1;

    state.velocity.x = moveX * HORIZONTAL_SPEED;
    state.velocity.y = moveY * HORIZONTAL_SPEED;
    state.onGround = false;
    state.jumpQueued = false;

    const oldX = state.me.x;
    const oldY = state.me.y;
    const proposedX = oldX + state.velocity.x * deltaSeconds;
    const proposedY = oldY + state.velocity.y * deltaSeconds;

    if (state.noclipEnabled) {
      const maxX = Math.max(0, state.world.width - state.collider.width);
      const maxY = Math.max(0, state.world.height - state.collider.height);
      state.me.x = Math.max(0, Math.min(maxX, proposedX));
      state.me.y = Math.max(0, Math.min(maxY, proposedY));
    } else {
      state.me.x = resolveHorizontal(state.world, oldX, oldY, proposedX);
      const vertical = resolveVertical(state.world, state.me.x, oldY, proposedY, state.velocity.y);
      state.me.y = vertical.y;
      state.velocity.y = vertical.vy;
    }
    // update actual horizontal velocity based on resolved movement so parallax
    // reacts to true player movement (zero when blocked by collisions)
    state.velocity.x = (state.me.x - oldX) / Math.max(1e-6, deltaSeconds);
  } else {
    const bounceSlippery = state.bounceSlippery;
    const steeringScale =
      bounceSlippery && state.velocity.y <= 0 ? BOUNCE_AIR_STEERING : 1;
    state.velocity.x = advanceHorizontalVelocity(
      state.velocity.x,
      moveX,
      deltaSeconds,
      HORIZONTAL_SPEED,
      HORIZONTAL_ACCELERATION,
      HORIZONTAL_DECELERATION,
      steeringScale,
      bounceSlippery,
    );

    if (state.jumpQueued && state.onGround) {
      state.velocity.y = -JUMP_SPEED;
      state.onGround = false;
    }
    state.jumpQueued = false;

    state.velocity.y = Math.min(MAX_FALL_SPEED, state.velocity.y + GRAVITY * deltaSeconds);

    const oldX = state.me.x;
    const oldY = state.me.y;
    const proposedX = oldX + state.velocity.x * deltaSeconds;
    state.me.x = resolveHorizontal(state.world, oldX, oldY, proposedX);

    const proposedY = oldY + state.velocity.y * deltaSeconds;
    const vertical = resolveVertical(state.world, state.me.x, oldY, proposedY, state.velocity.y);
    state.me.y = vertical.y;
    state.velocity.y = vertical.vy;
    state.onGround = vertical.onGround;
    if (state.onGround) {
      state.bounceSlippery = false;
    }
    // update actual horizontal velocity based on resolved movement so parallax
    // reacts to true player movement (zero when blocked by collisions)
    state.velocity.x = (state.me.x - oldX) / Math.max(1e-6, deltaSeconds);
  }

  const me = state.players.get(state.selfId);
  if (me) {
    me.x = state.me.x;
    me.y = state.me.y;
    me.targetX = state.me.x;
    me.targetY = state.me.y;
    me.renderX = state.me.x;
    me.renderY = state.me.y;
  }

  updateRemotePlayersInterpolation(deltaSeconds);
  maybeShowTreeGrowthHint(now);
  maybeShowDoorLabelHint(now);

  if (now - state.lastMoveSentAt > 33) {
    sendWs({ type: "player_move", x: state.me.x, y: state.me.y });
    state.lastMoveSentAt = now;
  }

  // use logical (CSS) canvas size rather than the scaled width/height
  const cssW = canvas.clientWidth || window.innerWidth;
  const cssH = canvas.clientHeight || Math.max(1, window.innerHeight);

  // re-clamp zoom every frame: the viewport (and therefore the fit zoom) can
  // change on resize/fullscreen toggles without going through setCameraZoom.
  const minFitZoom = getEffectiveMinCameraZoom();
  if (state.camera.zoom < minFitZoom) {
    state.camera.zoom = minFitZoom;
    updateZoomUi();
  }

  const viewportWorldW = cssW / state.camera.zoom;
  const viewportWorldH = cssH / state.camera.zoom;
  state.camera.x = state.me.x * TILE_SIZE - viewportWorldW / 2;
  state.camera.y = state.me.y * TILE_SIZE - viewportWorldH / 2;

  const maxCameraX = Math.max(0, state.world.width * TILE_SIZE - viewportWorldW - CAMERA_EDGE_INSET);
  const maxCameraY = Math.max(0, state.world.height * TILE_SIZE - viewportWorldH - CAMERA_EDGE_INSET);
  const minCameraX = Math.min(CAMERA_EDGE_INSET, maxCameraX);
  const minCameraY = Math.min(CAMERA_EDGE_INSET, maxCameraY);
  state.camera.x = Math.max(minCameraX, Math.min(state.camera.x, maxCameraX));
  state.camera.y = Math.max(minCameraY, Math.min(state.camera.y, maxCameraY));
  advanceWeatherLayers(
    deltaSeconds,
    state.camera.x + viewportWorldW / 2,
    state.camera.y + viewportWorldH / 2,
  );
}

function drawWorld() {
  if (!state.world) {
    return;
  }

  if (!state.worldRender) {
    worldUtils.rebuildWorldRenderCache();
  }

  if (!state.worldRender) {
    return;
  }

  // logical canvas size for clipping / viewport (handles browser zoom)
  const cssW = canvas.clientWidth || canvas.width;
  const cssH = canvas.clientHeight || canvas.height;
  worldUtils.drawWorldViewport(
    ctx,
    Math.max(0, state.camera.x),
    Math.max(0, state.camera.y),
    cssW,
    cssH,
    state.camera.zoom,
  );

  drawAnimatedTilesOverlay();
}

function drawAnimatedTilesOverlay() {
  if (!state.world || state.animatedBlockIds.size === 0) {
    return;
  }

  const zoom = Math.max(0.0001, state.camera.zoom);
  const startTileX = Math.max(0, Math.floor(state.camera.x / TILE_SIZE));
  const startTileY = Math.max(0, Math.floor(state.camera.y / TILE_SIZE));
  const cssW = canvas.clientWidth || canvas.width;
  const cssH = canvas.clientHeight || canvas.height;
  const endTileX = Math.min(state.world.width - 1, Math.ceil((state.camera.x + cssW / zoom) / TILE_SIZE));
  const endTileY = Math.min(state.world.height - 1, Math.ceil((state.camera.y + cssH / zoom) / TILE_SIZE));
  const nowMs = performance.now();

  const drawLayer = (layer) => {
    for (let tileY = startTileY; tileY <= endTileY; tileY += 1) {
      for (let tileX = startTileX; tileX <= endTileX; tileX += 1) {
        const tileId = getTileIdAtLayer(tileX, tileY, layer);
        if (!state.animatedBlockIds.has(tileId)) {
          continue;
        }

        const block = state.blockDefs.get(tileId);
        const atlas = state.atlases.get(block?.ATLAS_ID);
        const image = atlas?.image;
        if (!image) {
          continue;
        }

        // use helper from utils, which handles variants and animation
        let tex = utils.getRegularTextureRect(block, tileX, tileY, nowMs);
        if (!tex) {
          continue;
        }

        const screenX = (tileX * TILE_SIZE - state.camera.x) * zoom;
        const screenY = (tileY * TILE_SIZE - state.camera.y) * zoom;
        ctx.drawImage(
          image,
          tex.x,
          tex.y,
          tex.w,
          tex.h,
          screenX,
          screenY,
          TILE_SIZE * zoom,
          TILE_SIZE * zoom,
        );
      }
    }
  };

  drawLayer("background");
  drawLayer("foreground");
}

function setTileDamage(entry) {
  damageOverlay.setTileDamage(entry);
}

function clearTileDamageAt(x, y, layer = null) {
  damageOverlay.clearTileDamageAt(x, y, layer);
}

function drawDamageOverlays() {
  damageOverlay.drawDamageOverlays();
}

function drawGemDrops() {
  if (!state.world || state.gemDrops.size === 0) {
    return;
  }

  const gemAtlas = state.atlases.get(GEM_ATLAS_ID);
  const image = gemAtlas?.image;
  if (!image) {
    return;
  }

  const now = performance.now();
  for (const drop of state.gemDrops.values()) {
    const frame = getGemFrameForValue(drop.value, GEM_VALUE_TO_FRAME);
    const screenX = (drop.x * TILE_SIZE - state.camera.x) * state.camera.zoom;
    const screenY = (drop.y * TILE_SIZE - state.camera.y) * state.camera.zoom;
    const bobOffset = Math.sin(now * (drop.bobSpeed || GEM_BOB_BASE_SPEED) + (drop.bobPhase || 0))
      * (drop.bobAmplitude || GEM_BOB_BASE_AMPLITUDE_PX)
      * state.camera.zoom;
    const drawSize = getGemDrawSizeForValue(drop.value, state.camera.zoom, TILE_SIZE);
    const drawX = screenX - drawSize / 2;
    const drawY = screenY - drawSize / 2 + bobOffset;

    // use CSS dims for clipping
    const cssW = canvas.clientWidth || canvas.width;
    const cssH = canvas.clientHeight || canvas.height;
    if (
      drawX + drawSize < -8 ||
      drawY + drawSize < -8 ||
      drawX > cssW + 8 ||
      drawY > cssH + 8
    ) {
      continue;
    }

    ctx.drawImage(
      image,
      frame * GEM_TILE_SIZE,
      0,
      GEM_TILE_SIZE,
      GEM_TILE_SIZE,
      drawX,
      drawY,
      drawSize,
      drawSize,
    );
  }
}

function drawSeedDrops() {
  if (!state.world || state.seedDrops.size === 0) {
    return;
  }

  const now = performance.now();
  for (const drop of state.seedDrops.values()) {
    const sprite = getItemDropSprite(drop.itemId, drop.itemType);
    if (!sprite) {
      continue;
    }

    const screenX = (drop.x * TILE_SIZE - state.camera.x) * state.camera.zoom;
    const screenY = (drop.y * TILE_SIZE - state.camera.y) * state.camera.zoom;
    const bobOffset = Math.sin(now * (drop.bobSpeed || GEM_BOB_BASE_SPEED) + (drop.bobPhase || 0))
      * (drop.bobAmplitude || GEM_BOB_BASE_AMPLITUDE_PX)
      * state.camera.zoom;
    const baseSize = Math.max(sprite.width, sprite.height, 1);
    const drawSize = Math.max(ITEM_DROP_MIN_SIZE_PX, TILE_SIZE * 0.375 * ITEM_DROP_SCALE * state.camera.zoom);
    const scale = drawSize / baseSize;
    const drawWidth = sprite.width * scale;
    const drawHeight = sprite.height * scale;
    const drawX = screenX - drawWidth / 2;
    const drawY = screenY - drawHeight / 2 + bobOffset;

    const cssW = canvas.clientWidth || canvas.width;
    const cssH = canvas.clientHeight || canvas.height;
    if (
      drawX + drawWidth < -8 ||
      drawY + drawHeight < -8 ||
      drawX > cssW + 8 ||
      drawY > cssH + 8
    ) {
      continue;
    }

    ctx.drawImage(sprite, drawX, drawY, drawWidth, drawHeight);
  }
}

function drawPinatas() {
  if (!state.world || state.pinatas.size === 0) {
    return;
  }
  console.log("[client] drawing pinatas, count=", state.pinatas.size);
  for (const p of state.pinatas.values()) {
    const atlasKey = String(p.atlas || "").trim().toLowerCase();
    const atlas = state.atlases.get(atlasKey);
    if (!atlas) {
      console.log("[client] pinata skipped, missing atlas", atlasKey, p);
      continue;
    }
    if (!atlas.image) {
      console.log("[client] pinata atlas image not loaded yet", atlasKey);
      continue;
    }
    const tex = (() => {
      try {
        const [x, y, w, h] = String(p.rect || "").split(',').map(Number);
        if (Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
          return { x, y, w, h };
        }
      } catch {}
      return null;
    })();
    if (!tex) continue;

    const tileX = Math.floor(Number(p.x) || 0);
    const tileY = Math.floor(Number(p.y) || 0);
    const screenX = (tileX * TILE_SIZE - state.camera.x) * state.camera.zoom;
    const screenY = (tileY * TILE_SIZE - state.camera.y) * state.camera.zoom;
    const drawW = TILE_SIZE * state.camera.zoom;
    const drawH = TILE_SIZE * state.camera.zoom;
    ctx.drawImage(atlas.image, tex.x, tex.y, tex.w, tex.h, screenX, screenY, drawW, drawH);

    // optionally render strength as text
    if (typeof p.strength === "number") {
      ctx.fillStyle = "#fff";
      ctx.font = `${Math.max(8, 10 * state.camera.zoom)}px sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText(String(p.strength), screenX + drawW / 2, screenY - 2);
    }
}
}

function getTintedPlayerSprite(skinColor) {
  const color = /^#[0-9a-f]{6}$/i.test(skinColor) ? skinColor.toUpperCase() : "#F3C151";
  const cached = tintedPlayerSpriteCache.get(color);
  if (cached) {
    return cached;
  }
  if (!playerPlaceholderImage.complete || playerPlaceholderImage.naturalWidth <= 0) {
    return null;
  }

  const sprite = document.createElement("canvas");
  sprite.width = playerPlaceholderImage.naturalWidth;
  sprite.height = playerPlaceholderImage.naturalHeight;
  const spriteCtx = sprite.getContext("2d");
  if (!spriteCtx) {
    return null;
  }

  spriteCtx.imageSmoothingEnabled = false;
  spriteCtx.drawImage(playerPlaceholderImage, 0, 0);
  spriteCtx.globalCompositeOperation = "multiply";
  spriteCtx.fillStyle = color;
  spriteCtx.fillRect(0, 0, sprite.width, sprite.height);
  spriteCtx.globalCompositeOperation = "destination-in";
  spriteCtx.drawImage(playerPlaceholderImage, 0, 0);
  spriteCtx.globalCompositeOperation = "source-over";

  if (tintedPlayerSpriteCache.size >= 64) {
    const oldestColor = tintedPlayerSpriteCache.keys().next().value;
    if (oldestColor) {
      tintedPlayerSpriteCache.delete(oldestColor);
    }
  }
  tintedPlayerSpriteCache.set(color, sprite);
  return sprite;
}

function drawPlayers() {
  const now = performance.now();
  const playerBoxW = Math.max(0.2, Number(state.collider?.width) || 0.72);
  const playerBoxH = Math.max(0.2, Number(state.collider?.height) || 0.92);
  const previousTextAlign = ctx.textAlign;
  ctx.textAlign = "center";
  for (const [, player] of state.players) {
    const drawX = Number.isFinite(player.renderX) ? player.renderX : player.x;
    const drawY = Number.isFinite(player.renderY) ? player.renderY : player.y;
    const screenX = (drawX * TILE_SIZE - state.camera.x) * state.camera.zoom;
    const screenY = (drawY * TILE_SIZE - state.camera.y) * state.camera.zoom;
    const playerDrawW = playerBoxW * TILE_SIZE * state.camera.zoom;
    const playerDrawH = playerBoxH * TILE_SIZE * state.camera.zoom;

    const skinColor = String(player.skinColor || "");
    const playerSprite = getTintedPlayerSprite(skinColor);
    if (playerSprite) {
      ctx.save();
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(playerSprite, screenX, screenY, playerDrawW, playerDrawH);
      ctx.restore();
    } else {
      ctx.fillStyle = /^#[0-9a-f]{6}$/i.test(skinColor) ? skinColor : "#F3C151";
      ctx.fillRect(screenX, screenY, playerDrawW, playerDrawH);
    }

    const nameColor = String(player.nameColor || "");
    ctx.fillStyle = /^#[0-9a-f]{6}$/i.test(nameColor) ? nameColor : "#f9fafb";
    ctx.font = `${Math.max(10, Math.floor(12 * state.camera.zoom))}px "Segoe UI", Tahoma, sans-serif`;
    ctx.fillText(player.username ?? "player", screenX + playerDrawW * 0.5, screenY - 6 * state.camera.zoom);
    chatBubbles.drawPlayerBubbles(
      {
        x: screenX,
        y: screenY,
        width: playerDrawW,
      },
      player,
      now,
    );
  }
  ctx.textAlign = previousTextAlign;
}

function drawWorldLock() {
  const lock = state.worldLock;
  if (!lock) {
    return;
  }
  ctx.save();
  if (state.worldEditOverlay && canManageWorldLock() && state.utilityAtlas?.complete) {
    drawWrenchOverlayAtTile(Number(lock.x), Number(lock.y), Math.max(0.0001, state.camera.zoom));
  }
  ctx.restore();
}

function drawWrenchOverlayAtTile(tileX, tileY, zoom) {
  const centerX = (tileX * TILE_SIZE - state.camera.x + TILE_SIZE * 0.5) * zoom;
  const centerY = (tileY * TILE_SIZE - state.camera.y + TILE_SIZE * 0.5) * zoom;
  const tileSize = Math.max(14, TILE_SIZE * zoom * 0.55);
  const iconSize = Math.max(14, tileSize * 0.78);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(
    state.utilityAtlas,
    0,
    0,
    32,
    32,
    centerX + tileSize * 0.55 - iconSize / 2,
    centerY - tileSize * 0.75 - iconSize / 2,
    iconSize,
    iconSize,
  );
}

function drawDoorWrenchOverlays() {
  if (!state.world || !state.worldEditOverlay || !canEditDoorSettings() || !state.utilityAtlas?.complete) {
    return;
  }

  const zoom = Math.max(0.0001, state.camera.zoom);
  const cssW = canvas.clientWidth || canvas.width;
  const cssH = canvas.clientHeight || canvas.height;
  const startTileX = Math.max(0, Math.floor(state.camera.x / TILE_SIZE));
  const startTileY = Math.max(0, Math.floor(state.camera.y / TILE_SIZE));
  const endTileX = Math.min(state.world.width - 1, Math.ceil((state.camera.x + cssW / zoom) / TILE_SIZE));
  const endTileY = Math.min(state.world.height - 1, Math.ceil((state.camera.y + cssH / zoom) / TILE_SIZE));

  ctx.save();
  for (let tileY = startTileY; tileY <= endTileY; tileY += 1) {
    for (let tileX = startTileX; tileX <= endTileX; tileX += 1) {
      const tileId = Number(state.world.foreground?.[tileY * state.world.width + tileX] || 0);
      const blockType = String(state.blockDefs.get(tileId)?.BLOCK_TYPE || "").toUpperCase();
      if (blockType === "DOOR_ENTERABLE" || blockType === "DOOR_WALKABLE") {
        drawWrenchOverlayAtTile(tileX, tileY, zoom);
      }
    }
  }
  ctx.restore();
}

function drawDebugHitboxes() {
  if (!state.world || !state.debugEnabled || !state.debugHitboxesEnabled) {
    return;
  }

  const zoom = Math.max(0.0001, state.camera.zoom);
  const cameraX = state.camera.x;
  const cameraY = state.camera.y;

  const toScreen = (worldX, worldY) => ({
    x: (worldX * TILE_SIZE - cameraX) * zoom,
    y: (worldY * TILE_SIZE - cameraY) * zoom,
  });

  const viewLeft = Math.max(0, Math.floor(cameraX / TILE_SIZE));
  const viewTop = Math.max(0, Math.floor(cameraY / TILE_SIZE));
  const cssW = canvas.clientWidth || canvas.width;
  const cssH = canvas.clientHeight || canvas.height;
  const viewRight = Math.min(state.world.width - 1, Math.ceil((cameraX + cssW / zoom) / TILE_SIZE));
  const viewBottom = Math.min(state.world.height - 1, Math.ceil((cameraY + cssH / zoom) / TILE_SIZE));

  ctx.save();
  ctx.lineWidth = Math.max(1, Math.round(zoom));

  // Tile bounds in view, color-coded by collision/type.
  for (let tileY = viewTop; tileY <= viewBottom; tileY += 1) {
    for (let tileX = viewLeft; tileX <= viewRight; tileX += 1) {
      const foregroundId = getTileIdAtLayer(tileX, tileY, "foreground");
      const backgroundId = getTileIdAtLayer(tileX, tileY, "background");
      if (foregroundId <= 0 && backgroundId <= 0) {
        continue;
      }

      const collisionKind = getCollisionKindAt(state.world, tileX, tileY);
      const block = foregroundId > 0 ? state.blockDefs.get(foregroundId) : null;
      const blockName = String(block?.NAME || "").toLowerCase();

      if (blockName.includes("door")) {
        ctx.strokeStyle = "rgba(16, 185, 129, 0.95)";
      } else if (collisionKind === "platform") {
        ctx.strokeStyle = "rgba(245, 158, 11, 0.95)";
      } else if (collisionKind === "solid") {
        ctx.strokeStyle = "rgba(248, 113, 113, 0.75)";
      } else if (foregroundId > 0) {
        ctx.strokeStyle = "rgba(168, 85, 247, 0.7)";
      } else {
        ctx.strokeStyle = "rgba(56, 189, 248, 0.55)";
      }

      const pos = toScreen(tileX, tileY);
      const size = TILE_SIZE * zoom;
      ctx.strokeRect(pos.x, pos.y, size, size);
    }
  }

  // Player bounds.
  for (const [, player] of state.players) {
    const playerX = Number.isFinite(player.renderX) ? player.renderX : player.x;
    const playerY = Number.isFinite(player.renderY) ? player.renderY : player.y;
    const isSelf = player.id === state.selfId;
    const boxW = state.collider.width;
    const boxH = state.collider.height;
    const pos = toScreen(playerX, playerY);
    ctx.strokeStyle = isSelf ? "rgba(34, 197, 94, 0.95)" : "rgba(96, 165, 250, 0.9)";
    ctx.strokeRect(pos.x, pos.y, boxW * TILE_SIZE * zoom, boxH * TILE_SIZE * zoom);
  }

  // Gem pickup boxes centered on drop point.
  ctx.strokeStyle = "rgba(250, 204, 21, 0.95)";
  for (const drop of state.gemDrops.values()) {
    const half = 0.16;
    const pos = toScreen(drop.x - half, drop.y - half);
    const size = half * 2 * TILE_SIZE * zoom;
    ctx.strokeRect(pos.x, pos.y, size, size);
  }

  // Seed/item pickup boxes centered on drop point.
  for (const drop of state.seedDrops.values()) {
    const itemType = String(drop.itemType || "seed").toLowerCase();
    if (itemType === "seed") {
      ctx.strokeStyle = "rgba(34, 197, 94, 0.95)";
    } else {
      ctx.strokeStyle = "rgba(99, 102, 241, 0.95)";
    }
    const half = 0.16;
    const pos = toScreen(drop.x - half, drop.y - half);
    const size = half * 2 * TILE_SIZE * zoom;
    ctx.strokeRect(pos.x, pos.y, size, size);
  }

  ctx.restore();
}

function drawTransientWorldTexts() {
  const now = performance.now();
  chatBubbles.drawTransientSystemBubbles(now);
}

function loop() {
  const now = performance.now();
  if (state.debugLastFrameAt > 0) {
    const deltaMs = Math.max(1, now - state.debugLastFrameAt);
    const instantFps = 1000 / deltaMs;
    state.debugFps = state.debugFps <= 0 ? instantFps : (state.debugFps * 0.9 + instantFps * 0.1);
  }
  state.debugLastFrameAt = now;

  update();
  updateDebugInfo();

  if (screens.game.classList.contains("active")) {
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (!state.world) {
      ctx.fillStyle = "#e5e7eb";
      ctx.font = "20px \"Segoe UI\", Tahoma, sans-serif";
      ctx.fillText("Loading world...", 30, 50);
    } else {
      // render weather background layers before world
      drawWeather(false);
      drawWorld();
      drawDebugGrid();
      drawPlantedTrees();
      drawGemDrops();
      drawSeedDrops();
      drawPinatas();
      drawDamageOverlays();
      drawPlayers();
      drawWorldLock();
      drawDoorWrenchOverlays();
      // render any weather layers marked IN_FRONT on top of everything
      drawWeather(true);
      drawDebugHitboxes();
      drawTransientWorldTexts();
    }
  }

  requestAnimationFrame(loop);
}

// render active weather definition on top of world
function drawWeather(frontOnly = false) {
  if (!state.world) return;
  const id = Number(state.world.weather || 0);
  const def = state.weatherDefs.get(id);
  if (!def) return;

  // calculate a consistent logical size in CSS pixels for the weather drawing.
  // the rendering context is already scaled by devicePixelRatio, so using the
  // clientWidth/Height matches the coordinate space used for camera/world
  // drawing and avoids off‑by‑one gaps when the canvas backing store and the
  // visible box differ by a pixel or two.
  const cw = canvas.clientWidth || canvas.width || 0;
  const ch = canvas.clientHeight || canvas.height || 0;

  // base fill color is only drawn on the background pass
  if (!frontOnly) {
    const base = utils.normalizeTint(def.WEATHER_COLOR);
    if (base) {
      ctx.fillStyle = base;
      ctx.fillRect(0, 0, cw, ch);
    }
  }

  const layers = Array.isArray(def.LAYERS) ? def.LAYERS : [];
  layers.forEach((layer, idx) => {
    if (layer.VISIBLE === false || !!layer.IN_FRONT !== !!frontOnly) return;
    let offs = (state.weatherOffsets && state.weatherOffsets[idx]) || { x: 0, y: 0 };
    const type = layer.TYPE || "atlas";
    if (type === "color") {
      const col = utils.normalizeTint(layer.COLOR);
      if (col) {
        ctx.fillStyle = col;
        ctx.fillRect(0, 0, cw, ch);
      }
    } else if (type === "shape") {
      const col = utils.normalizeTint(layer.COLOR) || "#000";
      const rect = layer.RECT || { x: 0, y: 0, w: 0, h: 0 };
      if (rect.w > 0 && rect.h > 0) {
        // convert offset to pixel space, include shape origin
        let px = rect.x + offs.x;
        let py = rect.y + offs.y;
        const w = rect.w;
        const h = rect.h;
        const angle = (parseFloat(layer.ROTATION) || 0) * (Math.PI / 180);

        const drawShape = (dx, dy) => {
          ctx.save();
          ctx.translate(dx + w / 2, dy + h / 2);
          ctx.rotate(angle);
          ctx.fillStyle = col;
          if (layer.SHAPE === "circle") {
            ctx.beginPath();
            ctx.ellipse(0, 0, w / 2, h / 2, 0, 0, 2 * Math.PI);
            ctx.fill();
          } else {
            ctx.fillRect(-w / 2, -h / 2, w, h);
          }
          ctx.restore();
        };

        if (layer.LOOP_X || layer.LOOP_Y) {
          const buf = Number(layer.WRAP_BUFFER || 0);
          if (layer.TILE) {
            // tile version: repeat shape across canvas
            const tx = ((px % w) + w) % w;
            const ty = ((py % h) + h) % h;
            for (let xx = -tx; xx < cw; xx += w) {
              for (let yy = -ty; yy < ch; yy += h) {
                drawShape(xx, yy);
              }
            }
          } else {
            // wrap mode: single object teleports after buffer
            let x = px;
            let y = py;
            if (layer.LOOP_X) {
              if (x > cw + buf) x = -buf + (x - (cw + buf));
              else if (x < -buf) x = cw + buf + (x + buf);
            }
            if (layer.LOOP_Y) {
              if (y > ch + buf) y = -buf + (y - (ch + buf));
              else if (y < -buf) y = ch + buf + (y + buf);
            }
            drawShape(x, y);
          }
        } else {
          drawShape(px, py);
        }
      }
    } else if (type === "atlas") {
      const atlasId = layer.ATLAS_ID;
      const atlas = state.atlases.get(atlasId);
      if (!atlas || !atlas.image) return;
      const tex = layer.ATLAS_TEXTURE || { x: 0, y: 0, w: 0, h: 0 };
      if (tex.w <= 0 || tex.h <= 0) return;
      const patternCanvas = document.createElement("canvas");
      patternCanvas.width = tex.w;
      patternCanvas.height = tex.h;
      const pctx = patternCanvas.getContext("2d");
      if (!pctx) return;
      pctx.imageSmoothingEnabled = false;
      pctx.drawImage(atlas.image, tex.x, tex.y, tex.w, tex.h, 0, 0, tex.w, tex.h);

      const baseW = tex.w || 1;
      const baseH = tex.h || 1;
      const scale = Number(layer.SCALE || 1) || 1;
      const w = Math.max(1, Math.floor(baseW * scale));
      const h = Math.max(1, Math.floor(baseH * scale));
      // normalize offsets only when looping; otherwise draw single copy
      const tx = ((offs.x % w) + w) % w;
      const ty = ((offs.y % h) + h) % h;

      if (layer.LOOP_X || layer.LOOP_Y) {
        const buf = Number(layer.WRAP_BUFFER || 0);
        if (layer.TILE) {
          const pattern = ctx.createPattern(patternCanvas, "repeat");
          if (pattern) {
            const opacity = Number(layer.OPACITY ?? 1);
            const scale = Number(layer.SCALE ?? 1) || 1;
            const angle = ((parseFloat(layer.ROTATION) || 0) * Math.PI) / 180;
            const flipX = !!layer.FLIP_X;
            const flipY = !!layer.FLIP_Y;
            ctx.save();
            ctx.globalAlpha = opacity;
            // apply translate for normalized tile offset, then apply rotation/scale/flip
            ctx.translate(tx, ty);
            if (angle !== 0) ctx.rotate(angle);
            ctx.scale(flipX ? -scale : scale, flipY ? -scale : scale);
            ctx.fillStyle = pattern;
            ctx.fillRect(-tx, -ty, cw + w, ch + h);
            ctx.restore();
          }
        } else {
          // wrap mode: draw single copy and teleport when offset crosses bounds
          let x = offs.x;
          let y = offs.y;
          if (layer.LOOP_X) {
            if (x > cw + buf) x = -buf + (x - (cw + buf));
            else if (x < -buf) x = cw + buf + (x + buf);
          }
          if (layer.LOOP_Y) {
            if (y > ch + buf) y = -buf + (y - (ch + buf));
            else if (y < -buf) y = ch + buf + (y + buf);
          }
          // draw single atlas copy with transforms (opacity/scale/rotation/flip) applied
          (function(){
            const opacity = Number(layer.OPACITY ?? 1);
            const scale = Number(layer.SCALE ?? 1) || 1;
            const angle = ((parseFloat(layer.ROTATION) || 0) * Math.PI) / 180;
            const flipX = !!layer.FLIP_X;
            const flipY = !!layer.FLIP_Y;
            const drawW = Math.max(1, Math.floor(tex.w * scale));
            const drawH = Math.max(1, Math.floor(tex.h * scale));
            const cx = x + drawW / 2;
            const cy = y + drawH / 2;
            ctx.save();
            ctx.globalAlpha = opacity;
            ctx.translate(cx, cy);
            ctx.rotate(angle);
            ctx.scale(flipX ? -1 : 1, flipY ? -1 : 1);
            ctx.drawImage(atlas.image, tex.x, tex.y, tex.w, tex.h, -drawW / 2, -drawH / 2, drawW, drawH);
            ctx.restore();
          })();
        }
      } else {
        // draw single tile at computed offset (no wrapping)
        (function(){
          const opacity = Number(layer.OPACITY ?? 1);
          const scale = Number(layer.SCALE ?? 1) || 1;
          const angle = ((parseFloat(layer.ROTATION) || 0) * Math.PI) / 180;
          const flipX = !!layer.FLIP_X;
          const flipY = !!layer.FLIP_Y;
          const drawW = Math.max(1, Math.floor(tex.w * scale));
          const drawH = Math.max(1, Math.floor(tex.h * scale));
          const cx = offs.x + drawW / 2;
          const cy = offs.y + drawH / 2;
          ctx.save();
          ctx.globalAlpha = opacity;
          ctx.translate(cx, cy);
          ctx.rotate(angle);
          ctx.scale(flipX ? -1 : 1, flipY ? -1 : 1);
          ctx.drawImage(atlas.image, tex.x, tex.y, tex.w, tex.h, -drawW / 2, -drawH / 2, drawW, drawH);
          ctx.restore();
        })();
      }
    }
  });
}

// helper that resumes any existing auth token. deliberately *not*
// executed on page load; it's called from the Play button handler below so
// no network traffic happens until the user interacts with the main menu.

// load atlas definitions from server (blocks.json via editor-data endpoint)
async function loadAtlases() {
  try {
    const r = await fetch("/api/tools/events/editor-data");
    const data = await r.json();
    const arr = Array.isArray(data.atlases) ? data.atlases : [];
    state.atlases.clear();
    for (const atlas of arr) {
      const key = String(atlas?.ATLAS_ID ?? "").trim().toLowerCase();
      if (key) state.atlases.set(key, atlas);
    }
    // prefetch images so they are available when first drawn
    for (const atlas of state.atlases.values()) {
      getAtlasImage(atlas.ATLAS_ID);
    }
  } catch (e) {
    console.warn("[game] failed to load atlases", e);
  }
}
  // Helper to load and cache atlas images by ID
  function getAtlasImage(atlasId) {
    const key = String(atlasId || "").trim().toLowerCase();
    const atlas = state.atlases.get(key);
    if (!atlas || !atlas.SRC) return Promise.resolve(null);
    if (!state.atlasImageCache) state.atlasImageCache = {};
    if (state.atlasImageCache[key]) return state.atlasImageCache[key];
    state.atlasImageCache[key] = new Promise((resolve) => {
      const img = new Image();
      img.decoding = "async";
      img.onload = () => {
        atlas.image = img;
        resolve(img);
      };
      img.onerror = () => resolve(null);
      img.src = String(atlas.SRC);
    });
    return state.atlasImageCache[key];
  }
async function resumeSession() {
  const existingSession = loadAuthSession();
  if (!existingSession) {
    console.log("[game] no existing session to resume");
    return;
  }

  console.log("[game] resuming session for", existingSession.user.username);
  state.token = existingSession.token;
  state.user = existingSession.user;
  welcomeText.textContent = `Logged in as ${state.user.username}`;
  beginLoadingForUser(String(state.user?.username || "player"));
  try {
    await refreshGuestSessionIfNeeded();
    await runPostLoginLoadingFlow();
  } catch {
    console.log("[game] session resume failed, clearing session");
    clearAuthSession();
    state.token = null;
    state.user = null;
    showScreen("main");
  }
}

(async () => {
  console.log("[game] startup");
  resetReconnectState();
  await loadAtlases();

  // if we don't have a saved auth token, forget any leftover world name so a
  // completely fresh visitor can't accidentally be re‑joined later.
  const existingSession = loadAuthSession();
  if (!existingSession) {
    try {
      sessionStorage.removeItem("lastWorld");
    } catch {}
  }

  showScreen("main");

  // resume stored session for returning users without waiting for Play. this
  // is the convenience behaviour asked for by the user.
  if (existingSession) {
    await resumeSession();
  }

  requestAnimationFrame(loop);

  // give the browser one tick to apply styles and then dump computed display
  // values so we can see if any of the sections/overlays are unexpectedly
  // visible even though they shouldn't be.
  setTimeout(() => {
    try {
      console.log("[ui] computed styles", {
        main: getComputedStyle(screens.main).display,
        login: getComputedStyle(screens.login).display,
        loading: getComputedStyle(screens.loading).display,
        world: getComputedStyle(screens.world).display,
        game: getComputedStyle(screens.game).display,
        inventory: getComputedStyle(document.getElementById("inventoryOverlayRegion")).display,
        chat: getComputedStyle(document.getElementById("chatOverlayRegion")).display,
      });
    } catch (e) {
      console.warn("[ui] computed styles error", e);
    }
  }, 0);
})();

updateZoomUi();
updateGemUi();
updateDebugUi();
updateNetworkSimInputsFromState();
