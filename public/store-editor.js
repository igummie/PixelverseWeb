const searchInput = document.getElementById("searchInput");
const itemSelect = document.getElementById("itemSelect");
const entryTypeSelect = document.getElementById("entryTypeSelect");
const entryEditorHeading = document.getElementById("entryEditorHeading");
const selectedPreview = document.getElementById("selectedPreview");
const thumbnailInput = document.getElementById("thumbnailInput");
const selectedPricePreview = document.getElementById("selectedPricePreview");
const selectedName = document.getElementById("selectedName");
const selectedKind = document.getElementById("selectedKind");
const nameInput = document.getElementById("nameInput");
const descriptionInput = document.getElementById("descriptionInput");
const priceInput = document.getElementById("priceInput");
const addBtn = document.getElementById("addBtn");
const createBundleBtn = document.getElementById("createBundleBtn");
const cancelBundleEditBtn = document.getElementById("cancelBundleEditBtn");
const bundleCountField = document.getElementById("bundleCountField");
const bundleCountInput = document.getElementById("bundleCountInput");
const bundleModeField = document.getElementById("bundleModeField");
const bundleModeSelect = document.getElementById("bundleModeSelect");
const bundleSelectionCountField = document.getElementById("bundleSelectionCountField");
const bundleSelectionCountInput = document.getElementById("bundleSelectionCountInput");
const bundleDraftPanel = document.getElementById("bundleDraftPanel");
const bundleDraftHeading = document.getElementById("bundleDraftHeading");
const bundleChanceHelp = document.getElementById("bundleChanceHelp");
const bundleDraftList = document.getElementById("bundleDraftList");
const bundleDraftEmpty = document.getElementById("bundleDraftEmpty");
const entriesGrid = document.getElementById("entriesGrid");
const entryCount = document.getElementById("entryCount");
const emptyMessage = document.getElementById("emptyMessage");
const saveBtn = document.getElementById("saveBtn");
const reloadBtn = document.getElementById("reloadBtn");
const status = document.getElementById("status");

const state = {
  items: [],
  catalog: [],
  atlasImages: new Map(),
  texture47Images: new Map(),
  texture47Configs: new Map(),
  customImages: new Map(),
  bundleDraft: [],
  draftThumbnailUrl: "",
  editingBundleId: "",
  dirty: false,
};

function setStatus(message, isError = false) {
  status.textContent = String(message || "");
  status.classList.toggle("error", isError);
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data;
}

function itemKey(item) {
  return `${item.itemType}:${item.itemId}`;
}

function itemByKey(key) {
  return state.catalog.find((item) => itemKey(item) === key) || null;
}

function selectedItem() {
  return itemByKey(itemSelect.value);
}

function markDirty() {
  state.dirty = true;
  saveBtn.disabled = false;
  setStatus("Unsaved store changes");
}

function makeImage(src, cache) {
  if (!cache.has(src)) {
    const image = new Image();
    image.src = src;
    const promise = image.decode().then(() => image).catch(() => null);
    cache.set(src, promise);
  }
  return cache.get(src);
}

async function drawCustomThumbnail(canvas, thumbnailUrl) {
  const image = await makeImage(thumbnailUrl, state.customImages);
  if (!image) return false;
  const context = canvas.getContext("2d");
  context.imageSmoothingEnabled = false;
  context.clearRect(0, 0, canvas.width, canvas.height);
  const scale = Math.max(canvas.width / image.width, canvas.height / image.height);
  const width = image.width * scale;
  const height = image.height * scale;
  context.drawImage(image, (canvas.width - width) / 2, (canvas.height - height) / 2, width, height);
  return true;
}

async function getAtlasImage(atlasId) {
  const atlas = state.atlases.get(String(atlasId).toLowerCase());
  if (!atlas?.SRC) return null;
  return makeImage(atlas.SRC, state.atlasImages);
}

async function drawLayer(context, atlasId, texture, tint = "", tintAlpha = 0.35, dx = 0, dy = 0, width = 0, height = 0) {
  if (!texture || !Number(texture.w) || !Number(texture.h)) return false;
  const image = await getAtlasImage(atlasId);
  if (!image) return false;
  const sourceWidth = Math.max(1, Number(texture.w));
  const sourceHeight = Math.max(1, Number(texture.h));
  const layer = document.createElement("canvas");
  layer.width = sourceWidth;
  layer.height = sourceHeight;
  const layerContext = layer.getContext("2d");
  layerContext.imageSmoothingEnabled = false;
  layerContext.drawImage(image, Number(texture.x) || 0, Number(texture.y) || 0, sourceWidth, sourceHeight, 0, 0, sourceWidth, sourceHeight);
  if (/^#[0-9a-f]{6}$/i.test(String(tint || ""))) {
    layerContext.globalCompositeOperation = "source-atop";
    layerContext.globalAlpha = Math.max(0, Math.min(1, Number(tintAlpha) || 0));
    layerContext.fillStyle = tint;
    layerContext.fillRect(0, 0, sourceWidth, sourceHeight);
    layerContext.globalAlpha = 1;
    layerContext.globalCompositeOperation = "source-over";
  }
  context.drawImage(layer, dx, dy, width || sourceWidth, height || sourceHeight);
  return true;
}

async function texture47Info(block) {
  const id = String(block?.TEXTURE47_ID || block?.ATLAS_ID || "").trim().toLowerCase();
  if (!id) return null;
  const imageUrl = `/assets/texture47/${encodeURIComponent(id)}.png`;
  const image = await makeImage(imageUrl, state.texture47Images);
  if (!image) return null;
  if (!state.texture47Configs.has(id)) {
    let config = {};
    for (const url of [
      `/assets/texture47/configs/${encodeURIComponent(id)}.json`,
      `/assets/texture47/${encodeURIComponent(id)}.json`,
    ]) {
      try {
        const response = await fetch(url);
        if (response.ok) {
          config = await response.json();
          break;
        }
      } catch {
        continue;
      }
    }
    state.texture47Configs.set(id, config);
  }
  const config = state.texture47Configs.get(id) || {};
  const columns = Math.max(1, Number(config.columns) || 8);
  const rows = Math.max(1, Number(config.rows) || 6);
  const variants = config.maskVariants || {};
  const previewIndex = Number(variants["0"]?.[0] ?? variants["255"]?.[0] ?? 0);
  const index = Number.isInteger(previewIndex) && previewIndex >= 0 ? previewIndex : 0;
  const width = image.width / columns;
  const height = image.height / rows;
  return {
    image,
    x: (index % columns) * width,
    y: Math.floor(index / columns) * height,
    width,
    height,
  };
}

async function drawItem(canvas, item) {
  const context = canvas.getContext("2d");
  context.imageSmoothingEnabled = false;
  context.clearRect(0, 0, canvas.width, canvas.height);
  if (!item) return;
  const inset = Math.round(canvas.width * 0.14);
  const size = canvas.width - inset * 2;

  if (item.itemType === "seed") {
    const layers = Array.isArray(item.source.SEED_LAYERS) && item.source.SEED_LAYERS.length
      ? item.source.SEED_LAYERS
      : [{
        ATLAS_ID: item.source.SEED_ATLAS_ID,
        ATLAS_TEXTURE: item.source.SEED_ATLAS_TEXTURE,
        TINT: item.source.SEED_TINT || item.source.TINT,
      }];
    for (const layer of layers) {
      await drawLayer(context, layer.ATLAS_ID, layer.ATLAS_TEXTURE, layer.TINT, layer.TINT_ALPHA, inset, inset, size, size);
    }
    return;
  }

  const texture = item.source.ATLAS_TEXTURE || item.source.ATLAS_TEXTURE_VARIANTS?.[0];
  if (texture && await drawLayer(context, item.source.ATLAS_ID, texture, "", 0, inset, inset, size, size)) return;
  const info = await texture47Info(item.source);
  if (info) {
    context.drawImage(info.image, info.x, info.y, info.width, info.height, inset, inset, size, size);
  }
}

async function drawBundle(canvas, contents) {
  const context = canvas.getContext("2d");
  context.imageSmoothingEnabled = false;
  context.clearRect(0, 0, canvas.width, canvas.height);
  const shown = contents.slice(0, 4);
  const layouts = {
    1: [[0.2, 0.2, 0.6]],
    2: [[0.08, 0.24, 0.48], [0.44, 0.24, 0.48]],
    3: [[0.08, 0.08, 0.43], [0.49, 0.08, 0.43], [0.29, 0.49, 0.43]],
    4: [[0.08, 0.08, 0.4], [0.52, 0.08, 0.4], [0.08, 0.52, 0.4], [0.52, 0.52, 0.4]],
  };
  for (const [index, content] of shown.entries()) {
    const item = itemByKey(itemKey(content));
    if (!item) continue;
    const thumbnail = document.createElement("canvas");
    thumbnail.width = 64;
    thumbnail.height = 64;
    await drawItem(thumbnail, item);
    const [left, top, size] = layouts[shown.length][index];
    const x = left * canvas.width;
    const y = top * canvas.height;
    const dimension = size * canvas.width;
    context.drawImage(thumbnail, x, y, dimension, dimension);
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

async function drawEntryThumbnail(canvas, entry) {
  if (entry.thumbnailUrl && await drawCustomThumbnail(canvas, entry.thumbnailUrl)) return;
  if (entry.kind === "bundle") {
    await drawBundle(canvas, entry.items || []);
    return;
  }
  await drawItem(canvas, itemByKey(itemKey(entry)));
}

function renderCatalog() {
  const query = searchInput.value.trim().toLowerCase();
  const previousKey = itemSelect.value;
  const filtered = state.catalog.filter((item) =>
    !query || `${item.name} ${item.itemId} ${item.itemType}`.toLowerCase().includes(query),
  );
  itemSelect.replaceChildren();
  for (const item of filtered) {
    const option = document.createElement("option");
    option.value = itemKey(item);
    option.textContent = `${item.name} · ${item.itemType} #${item.itemId}`;
    itemSelect.append(option);
  }
  if (filtered.some((item) => itemKey(item) === previousKey)) {
    itemSelect.value = previousKey;
  } else if (filtered.length) {
    itemSelect.selectedIndex = 0;
  }
  updateSelectedPreview();
}

function updateSelectedPreview() {
  const item = selectedItem();
  const isBundle = entryTypeSelect.value === "bundle";
  const isLootBundle = isBundle && bundleModeSelect.value === "loot";
  entryTypeSelect.disabled = Boolean(state.editingBundleId);
  entryEditorHeading.textContent = state.editingBundleId ? "Edit bundle" : "Add a store entry";
  bundleCountField.hidden = !isBundle;
  bundleModeField.hidden = !isBundle;
  bundleSelectionCountField.hidden = !isLootBundle;
  bundleDraftPanel.hidden = !isBundle;
  bundleChanceHelp.hidden = !isLootBundle;
  bundleDraftHeading.textContent = isLootBundle ? "Loot bundle options" : "Bundle contents";
  addBtn.textContent = isBundle ? "Add item to bundle" : "Add to store";
  createBundleBtn.hidden = !isBundle;
  createBundleBtn.textContent = state.editingBundleId ? "Apply bundle changes" : "Create bundle";
  createBundleBtn.disabled = !state.bundleDraft.length;
  cancelBundleEditBtn.hidden = !state.editingBundleId;
  addBtn.disabled = !item || (isBundle && (
    state.bundleDraft.length >= 100 || !isValidBundleQuantity()
  ));
  selectedPricePreview.textContent = String(Math.max(0, Number(priceInput.value) || 0));
  if (!isBundle && !item) {
    const context = selectedPreview.getContext("2d");
    context.clearRect(0, 0, selectedPreview.width, selectedPreview.height);
  } else if (isBundle) {
    selectedName.textContent = nameInput.value.trim() || "New bundle";
    selectedKind.textContent = isLootBundle
      ? `Pick ${Number(bundleSelectionCountInput.value) || 0} different types from ${state.bundleDraft.length} options`
      : `${state.bundleDraft.length} distinct contents`;
    nameInput.placeholder = "Bundle name";
    if (state.draftThumbnailUrl) void drawCustomThumbnail(selectedPreview, state.draftThumbnailUrl);
    else void drawBundle(selectedPreview, state.bundleDraft);
  } else {
    selectedName.textContent = item.name;
    selectedKind.textContent = `${item.itemType} #${item.itemId}`;
    if (!nameInput.value) nameInput.placeholder = item.name;
    if (state.draftThumbnailUrl) void drawCustomThumbnail(selectedPreview, state.draftThumbnailUrl);
    else void drawItem(selectedPreview, item);
  }
}

function renderBundleDraft() {
  bundleDraftList.replaceChildren();
  bundleDraftEmpty.hidden = state.bundleDraft.length > 0;
  state.bundleDraft.forEach((content, index) => {
    const item = itemByKey(itemKey(content));
    const row = document.createElement("li");
    row.className = `bundleDraftRow${bundleModeSelect.value === "loot" ? " lootBundleDraftRow" : ""}`;
    const preview = document.createElement("canvas");
    preview.className = "bundleDraftPreview";
    preview.width = 48;
    preview.height = 48;
    if (item) void drawItem(preview, item);
    const label = document.createElement("span");
    label.textContent = `${item?.name || content.name || `${content.itemType} ${content.itemId}`}`;
    const quantityLabel = document.createElement("label");
    quantityLabel.className = "bundleDraftField";
    quantityLabel.textContent = "Quantity";
    const quantity = document.createElement("input");
    quantity.className = "bundleDraftQuantity";
    quantity.type = "number";
    quantity.min = "1";
    quantity.max = "999";
    quantity.step = "1";
    quantity.required = true;
    quantity.value = String(content.count);
    quantity.setAttribute("aria-label", `Quantity of ${label.textContent}`);
    quantityLabel.append(quantity);
    quantity.addEventListener("input", () => {
      const nextCount = Number(quantity.value);
      if (Number.isInteger(nextCount) && nextCount >= 1 && nextCount <= 999) {
        content.count = nextCount;
        updateSelectedPreview();
        if (status.textContent === "Bundle quantities must be whole numbers from 1 to 999.") {
          setStatus("");
        }
      } else {
        setStatus("Bundle quantities must be whole numbers from 1 to 999.", true);
      }
    });
    const chanceLabel = document.createElement("label");
    chanceLabel.className = "bundleDraftField";
    chanceLabel.textContent = "Chance weight";
    chanceLabel.hidden = bundleModeSelect.value !== "loot";
    const chanceWeight = document.createElement("input");
    chanceWeight.className = "bundleDraftChanceWeight";
    chanceWeight.type = "number";
    chanceWeight.min = "0";
    chanceWeight.max = "1000000";
    chanceWeight.step = "1";
    chanceWeight.required = true;
    chanceWeight.value = String(content.chanceWeight ?? 1);
    chanceWeight.setAttribute("aria-label", `Chance weight for ${label.textContent}`);
    chanceLabel.append(chanceWeight);
    chanceWeight.addEventListener("input", () => {
      const nextWeight = Number(chanceWeight.value);
      if (Number.isInteger(nextWeight) && nextWeight >= 0 && nextWeight <= 1000000) {
        content.chanceWeight = nextWeight;
        updateSelectedPreview();
      } else {
        setStatus("Chance weights must be whole numbers from 0 to 1,000,000.", true);
      }
    });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      state.bundleDraft.splice(index, 1);
      updateSelectedPreview();
      renderBundleDraft();
    });
    row.append(preview, label, quantityLabel, chanceLabel, remove);
    bundleDraftList.append(row);
  });
}

function renderEntries() {
  entriesGrid.replaceChildren();
  emptyMessage.hidden = state.items.length > 0;
  entryCount.textContent = `${state.items.length} entr${state.items.length === 1 ? "y" : "ies"}`;
  state.items.forEach((entry, index) => {
    const item = itemByKey(itemKey(entry));
    const card = document.createElement("article");
    card.className = "entryCard";

    const preview = document.createElement("div");
    preview.className = "entryPreview";
    const canvas = document.createElement("canvas");
    canvas.width = 128;
    canvas.height = 128;
    const badge = document.createElement("div");
    badge.className = "priceBadge";
    badge.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1 14 6 8 15 2 6 8 1Zm0 2.2L4.4 6l3.6 6 3.6-6L8 3.2ZM2 6h12" /></svg>';
    const price = document.createElement("span");
    price.textContent = String(entry.price);
    badge.append(price);
    preview.append(canvas, badge);
    void drawEntryThumbnail(canvas, entry);

    const name = document.createElement("input");
    name.className = "entryName";
    name.type = "text";
    name.maxLength = 64;
    name.value = entry.name || item?.name || (entry.kind === "bundle" ? "Bundle" : `${entry.itemType} ${entry.itemId}`);
    name.setAttribute("aria-label", entry.kind === "bundle" ? "Store bundle name" : "Store item name");
    name.addEventListener("input", () => {
      entry.name = name.value;
      markDirty();
    });

    const description = document.createElement("textarea");
    description.className = "entryDescription";
    description.maxLength = 500;
    description.rows = 3;
    description.value = entry.description || "";
    description.setAttribute("aria-label", `Shop description for ${name.value}`);
    description.addEventListener("input", () => {
      entry.description = description.value;
      markDirty();
    });

    const meta = document.createElement("div");
    meta.className = "entryMeta";
    meta.textContent = entry.kind === "bundle"
      ? Number.isInteger(entry.selectionCount)
        ? `Loot bundle · pick ${entry.selectionCount} of ${(entry.items || []).length} types`
        : `Bundle · ${(entry.items || []).reduce((total, content) => total + content.count, 0)} items`
      : `${entry.itemType} #${entry.itemId}`;

    let contentsDetails = null;
    if (entry.kind === "bundle") {
      contentsDetails = document.createElement("details");
      contentsDetails.className = "bundleContents";
      const summary = document.createElement("summary");
      summary.textContent = Number.isInteger(entry.selectionCount) ? "Loot bundle options" : "Bundle contents";
      const list = document.createElement("ul");
      for (const content of entry.items || []) {
        const row = document.createElement("li");
        const contentItem = itemByKey(itemKey(content));
        row.textContent = `${contentItem?.name || content.name || `${content.itemType} ${content.itemId}`} × ${content.count}` +
          (Number.isInteger(entry.selectionCount) ? ` · weight ${content.chanceWeight ?? 1}` : "");
        list.append(row);
      }
      contentsDetails.append(summary, list);
    }

    const controls = document.createElement("div");
    controls.className = "entryControls";
    if (entry.kind === "bundle") {
      const edit = document.createElement("button");
      edit.className = "editBundleBtn secondary";
      edit.type = "button";
      edit.textContent = state.editingBundleId === entry.bundleId ? "Editing bundle" : "Edit bundle";
      edit.disabled = Boolean(state.editingBundleId);
      edit.addEventListener("click", () => editBundle(entry));
      controls.append(edit);
    }
    const priceLabel = document.createElement("label");
    priceLabel.textContent = "Price in gems";
    const priceInput = document.createElement("input");
    priceInput.className = "entryPrice";
    priceInput.type = "number";
    priceInput.min = "0";
    priceInput.max = "999999999";
    priceInput.step = "1";
    priceInput.value = String(entry.price);
    priceInput.addEventListener("input", () => {
      const nextPrice = Number(priceInput.value);
      if (Number.isInteger(nextPrice) && nextPrice >= 0 && nextPrice <= 999999999) {
        entry.price = nextPrice;
        price.textContent = String(nextPrice);
        markDirty();
      }
    });
    priceLabel.append(priceInput);
    const thumbnailInput = document.createElement("input");
    thumbnailInput.className = "entryThumbnailInput";
    thumbnailInput.type = "file";
    thumbnailInput.accept = "image/png,image/jpeg,image/webp";
    thumbnailInput.setAttribute("aria-label", `Upload custom thumbnail for ${name.value}`);
    thumbnailInput.addEventListener("change", async () => {
      const file = thumbnailInput.files?.[0];
      if (!file) return;
      try {
        entry.thumbnailUrl = await uploadThumbnail(file);
        markDirty();
        renderEntries();
        setStatus(`Custom thumbnail updated for ${entry.name || "store entry"}.`);
      } catch (error) {
        setStatus(`Could not upload thumbnail: ${error.message}`, true);
      }
    });
    const remove = document.createElement("button");
    remove.className = "removeBtn";
    remove.type = "button";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      state.items.splice(index, 1);
      markDirty();
      renderEntries();
    });
    controls.append(priceLabel, thumbnailInput, remove);
    card.append(preview, name, description, meta);
    if (contentsDetails) card.append(contentsDetails);
    card.append(controls);
    entriesGrid.append(card);
  });
}

function addSelectedItem() {
  const item = selectedItem();
  if (entryTypeSelect.value === "bundle") {
    if (!item) return;
    const count = Number(bundleCountInput.value);
    if (!isValidBundleQuantity()) {
      setStatus("Bundle quantities must be whole numbers from 1 to 999.", true);
      return;
    }
    const existing = state.bundleDraft.find((content) => itemKey(content) === itemKey(item));
    if (existing) {
      if (existing.count + count > 999) {
        setStatus("A bundle cannot contain more than 999 copies of one item.", true);
        return;
      }
      existing.count += count;
    } else {
      state.bundleDraft.push({
        itemType: item.itemType,
        itemId: item.itemId,
        count,
        chanceWeight: 1,
      });
    }
    updateSelectedPreview();
    renderBundleDraft();
    setStatus("Added to bundle draft.");
    return;
  }

  const price = Number(priceInput.value);
  if (!item) return;
  if (!Number.isInteger(price) || price < 0 || price > 999999999) {
    setStatus("Enter a whole-number price from 0 to 999,999,999.", true);
    return;
  }
  if (state.items.some((entry) => itemKey(entry) === itemKey(item))) {
    setStatus("That item is already listed. Edit its price below.", true);
    return;
  }
  state.items.push({
    kind: "item",
    storeId: itemKey(item),
    itemType: item.itemType,
    itemId: item.itemId,
    name: nameInput.value.trim() || item.name,
    description: descriptionInput.value.trim(),
    price,
    thumbnailUrl: state.draftThumbnailUrl || null,
  });
  state.draftThumbnailUrl = "";
  thumbnailInput.value = "";
  nameInput.value = "";
  descriptionInput.value = "";
  markDirty();
  renderEntries();
}

function createBundle() {
  if (state.editingBundleId) {
    saveBundleEdits();
    return;
  }

  const price = Number(priceInput.value);
  if (!state.bundleDraft.length) {
    setStatus("Add at least one item to the bundle.", true);
    return;
  }
  if (!Number.isInteger(price) || price < 0 || price > 999999999) {
    setStatus("Enter a whole-number price from 0 to 999,999,999.", true);
    return;
  }
  if (hasInvalidBundleQuantities()) {
    setStatus("Bundle quantities must be whole numbers from 1 to 999.", true);
    return;
  }
  const selectionCount = validateBundleSelectionCount();
  if (selectionCount === undefined) return;
  const bundleId = globalThis.crypto?.randomUUID?.().replace(/-/g, "") ||
    `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  const bundle = {
    kind: "bundle",
    bundleId,
    storeId: "",
    name: nameInput.value.trim() || "Bundle",
    description: descriptionInput.value.trim(),
    price,
    thumbnailUrl: state.draftThumbnailUrl || null,
    items: state.bundleDraft.map((content) => ({ ...content })),
  };
  if (selectionCount !== null) bundle.selectionCount = selectionCount;
  state.items.push(bundle);
  state.bundleDraft = [];
  state.draftThumbnailUrl = "";
  bundleModeSelect.value = "fixed";
  bundleSelectionCountInput.value = "1";
  thumbnailInput.value = "";
  nameInput.value = "";
  descriptionInput.value = "";
  markDirty();
  updateSelectedPreview();
  renderBundleDraft();
  renderEntries();
}

function editBundle(entry) {
  if (state.editingBundleId) {
    setStatus("Save or cancel the current bundle edit first.", true);
    return;
  }
  if (state.bundleDraft.length) {
    setStatus("Create or remove the current bundle draft before editing an existing bundle.", true);
    return;
  }

  state.editingBundleId = entry.bundleId;
  state.bundleDraft = (entry.items || []).map((content) => ({
    ...content,
    chanceWeight: content.chanceWeight ?? 1,
  }));
  state.draftThumbnailUrl = entry.thumbnailUrl || "";
  entryTypeSelect.value = "bundle";
  bundleModeSelect.value = Number.isInteger(entry.selectionCount) ? "loot" : "fixed";
  bundleSelectionCountInput.value = String(entry.selectionCount || 1);
  nameInput.value = entry.name || "";
  descriptionInput.value = entry.description || "";
  priceInput.value = String(entry.price);
  thumbnailInput.value = "";
  updateSelectedPreview();
  renderBundleDraft();
  renderEntries();
  setStatus(`Editing "${entry.name || "Bundle"}". Save bundle changes or cancel.`);
}

function saveBundleEdits() {
  const entry = state.items.find((item) =>
    item.kind === "bundle" && item.bundleId === state.editingBundleId,
  );
  const price = Number(priceInput.value);
  if (!entry) {
    setStatus("Could not find the bundle being edited. Reload the store and try again.", true);
    return false;
  }
  if (!state.bundleDraft.length) {
    setStatus("A bundle must contain at least one item.", true);
    return false;
  }
  if (!Number.isInteger(price) || price < 0 || price > 999999999) {
    setStatus("Enter a whole-number price from 0 to 999,999,999.", true);
    return false;
  }
  if (hasInvalidBundleQuantities()) {
    setStatus("Bundle quantities must be whole numbers from 1 to 999.", true);
    return false;
  }
  if (state.bundleDraft.some((content) =>
    !Number.isInteger(content.count) || content.count < 1 || content.count > 999,
  )) {
    setStatus("Bundle quantities must be whole numbers from 1 to 999.", true);
    return false;
  }
  const selectionCount = validateBundleSelectionCount();
  if (selectionCount === undefined) return false;

  entry.name = nameInput.value.trim() || "Bundle";
  entry.description = descriptionInput.value.trim();
  entry.price = price;
  entry.thumbnailUrl = state.draftThumbnailUrl || null;
  entry.items = state.bundleDraft.map((content) => ({ ...content }));
  if (selectionCount === null) delete entry.selectionCount;
  else entry.selectionCount = selectionCount;
  state.editingBundleId = "";
  entryEditorHeading.textContent = "Add a store entry";
  state.bundleDraft = [];
  state.draftThumbnailUrl = "";
  bundleModeSelect.value = "fixed";
  bundleSelectionCountInput.value = "1";
  nameInput.value = "";
  descriptionInput.value = "";
  thumbnailInput.value = "";
  entryTypeSelect.disabled = false;
  markDirty();
  updateSelectedPreview();
  renderBundleDraft();
  renderEntries();
  setStatus("Bundle changes applied in the editor. Click Save store to persist them.");
  return true;
}

function hasInvalidBundleQuantities() {
  const selectors = bundleModeSelect.value === "loot"
    ? ".bundleDraftQuantity, .bundleDraftChanceWeight"
    : ".bundleDraftQuantity";
  return Array.from(bundleDraftList.querySelectorAll(selectors)).some((input) => !input.validity.valid);
}

function isValidBundleQuantity() {
  const count = Number(bundleCountInput.value);
  return bundleCountInput.value !== "" && Number.isInteger(count) && count >= 1 && count <= 999;
}

function validateBundleSelectionCount() {
  if (bundleModeSelect.value !== "loot") return null;
  const selectionCount = Number(bundleSelectionCountInput.value);
  if (!Number.isInteger(selectionCount) || selectionCount < 1 || selectionCount > 100) {
    setStatus("Choose a whole number of different item types from 1 to 100.", true);
    return undefined;
  }
  const selectableCount = state.bundleDraft.filter((content) => Number(content.chanceWeight ?? 1) > 0).length;
  if (selectionCount > selectableCount) {
    setStatus("The selection count cannot exceed the number of items with a chance weight above zero.", true);
    return undefined;
  }
  return selectionCount;
}

function cancelBundleEdit() {
  if (!state.editingBundleId) return;
  state.editingBundleId = "";
  entryEditorHeading.textContent = "Add a store entry";
  state.bundleDraft = [];
  state.draftThumbnailUrl = "";
  bundleModeSelect.value = "fixed";
  bundleSelectionCountInput.value = "1";
  nameInput.value = "";
  descriptionInput.value = "";
  priceInput.value = "0";
  thumbnailInput.value = "";
  entryTypeSelect.disabled = false;
  updateSelectedPreview();
  renderBundleDraft();
  renderEntries();
  setStatus("Bundle edit cancelled.");
}

async function uploadThumbnail(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch("/api/tools/store/thumbnail", {
    method: "POST",
    body: formData,
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.detail || `Upload failed (${response.status})`);
  if (typeof result.thumbnailUrl !== "string") {
    throw new Error("The server did not return a thumbnail URL.");
  }
  state.customImages.delete(result.thumbnailUrl);
  return result.thumbnailUrl;
}

async function loadStore() {
  if (state.editingBundleId) {
    setStatus("Save or cancel the bundle edit before reloading the store.", true);
    return;
  }
  reloadBtn.disabled = true;
  saveBtn.disabled = true;
  setStatus("Loading store and item catalog…");
  try {
    const [store, blocks, seeds] = await Promise.all([
      requestJson("/api/tools/store"),
      fetch("/data/blocks.json", { cache: "no-store" }).then((response) => {
        if (!response.ok) throw new Error("Could not load block definitions.");
        return response.json();
      }),
      fetch("/data/seeds.json", { cache: "no-store" }).then((response) => {
        if (!response.ok) throw new Error("Could not load seed definitions.");
        return response.json();
      }),
    ]);
    const atlases = [...(blocks.atlases || []), ...(seeds.atlases || [])];
    state.atlases = new Map(atlases.map((atlas) => [String(atlas.ATLAS_ID).toLowerCase(), atlas]));
    state.catalog = [
      ...(blocks.blocks || []).map((source) => ({
        itemType: "block",
        itemId: Number(source.ITEM_ID ?? source.ID),
        name: String(source.NAME || `Block ${source.ITEM_ID ?? source.ID}`),
        source,
      })),
      ...(seeds.seeds || []).map((source) => ({
        itemType: "seed",
        itemId: Number(source.ITEM_ID ?? source.SEED_ID),
        name: String(source.NAME || `Seed ${source.ITEM_ID ?? source.SEED_ID}`),
        source,
      })),
    ].filter((item) => Number.isInteger(item.itemId) && item.itemId >= 0);
    state.items = (store.items || []).map((item) => ({
      ...item,
      kind: item.kind || "item",
      description: item.description || "",
      items: Array.isArray(item.items)
        ? item.items.map((content) => ({ ...content, chanceWeight: content.chanceWeight ?? 1 }))
        : [],
    }));
    state.bundleDraft = [];
    state.draftThumbnailUrl = "";
    state.editingBundleId = "";
    bundleModeSelect.value = "fixed";
    bundleSelectionCountInput.value = "1";
    state.dirty = false;
    renderCatalog();
    renderBundleDraft();
    renderEntries();
    setStatus(`${state.items.length} store entries loaded`);
  } catch (error) {
    setStatus(`Could not load store editor: ${error.message}`, true);
  } finally {
    reloadBtn.disabled = false;
  }
}

async function saveStore() {
  if (state.editingBundleId && !saveBundleEdits()) return;
  if (state.items.some((item) =>
    !Number.isInteger(Number(item.price)) || Number(item.price) < 0 || Number(item.price) > 999999999,
  )) {
    setStatus("Every store entry needs a valid whole-number gem price.", true);
    return;
  }
  if (state.items.some((item) => String(item.description || "").length > 500)) {
    setStatus("Shop descriptions are limited to 500 characters.", true);
    return;
  }
  const invalidBundle = state.items.some((item) => {
    if (item.kind !== "bundle") return false;
    if (!Array.isArray(item.items) || !item.items.length) return true;
    if (item.items.some((content) =>
      !Number.isInteger(content.count) || content.count < 1 || content.count > 999
    )) return true;
    if (item.items.some((content) =>
      !Number.isInteger(content.chanceWeight ?? 1) ||
      (content.chanceWeight ?? 1) < 0 ||
      (content.chanceWeight ?? 1) > 1000000
    )) return true;
    return item.selectionCount !== undefined && item.selectionCount !== null &&
      (!Number.isInteger(item.selectionCount) ||
        item.selectionCount < 1 ||
        item.selectionCount > item.items.filter((content) => (content.chanceWeight ?? 1) > 0).length);
  });
  if (invalidBundle) {
    setStatus("Every bundle must have valid quantities and chance weights; loot bundles need enough selectable item types.", true);
    return;
  }
  saveBtn.disabled = true;
  setStatus("Saving store…");
  try {
    const result = await requestJson("/api/tools/store", {
      method: "PUT",
      body: JSON.stringify({ items: state.items }),
    });
    state.items = result.items || [];
    state.dirty = false;
    renderEntries();
    setStatus("Store saved.");
  } catch (error) {
    saveBtn.disabled = false;
    setStatus(`Could not save store: ${error.message}`, true);
  }
}

searchInput.addEventListener("input", renderCatalog);
itemSelect.addEventListener("change", updateSelectedPreview);
entryTypeSelect.addEventListener("change", () => {
  nameInput.value = "";
  updateSelectedPreview();
  renderBundleDraft();
});
bundleModeSelect.addEventListener("change", () => {
  updateSelectedPreview();
  renderBundleDraft();
});
bundleCountInput.addEventListener("input", () => {
  updateSelectedPreview();
  if (entryTypeSelect.value !== "bundle") return;
  if (!isValidBundleQuantity()) {
    setStatus("Bundle quantities must be whole numbers from 1 to 999.", true);
  } else if (status.textContent === "Bundle quantities must be whole numbers from 1 to 999.") {
    setStatus("");
  }
});
bundleSelectionCountInput.addEventListener("input", updateSelectedPreview);
priceInput.addEventListener("input", updateSelectedPreview);
nameInput.addEventListener("input", updateSelectedPreview);
thumbnailInput.addEventListener("change", async () => {
  const file = thumbnailInput.files?.[0];
  if (!file) return;
  try {
    state.draftThumbnailUrl = await uploadThumbnail(file);
    updateSelectedPreview();
    setStatus("Custom thumbnail uploaded. Save the store entry to keep it.");
  } catch (error) {
    thumbnailInput.value = "";
    setStatus(`Could not upload thumbnail: ${error.message}`, true);
  }
});
addBtn.addEventListener("click", addSelectedItem);
createBundleBtn.addEventListener("click", createBundle);
cancelBundleEditBtn.addEventListener("click", cancelBundleEdit);
saveBtn.addEventListener("click", saveStore);
reloadBtn.addEventListener("click", loadStore);
window.addEventListener("beforeunload", (event) => {
  if (state.dirty || state.bundleDraft.length || state.editingBundleId) {
    event.preventDefault();
    event.returnValue = "";
  }
});
loadStore();
