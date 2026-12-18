"use strict";

const state = { items: [], filter: "" };
const $ = (id) => document.getElementById(id);

// ---------- helpers (same ideas as menu.js) ----------

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function money(value) {
  return "Rs. " + Number(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function post(path, body) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
}

let noticeTimer = null;
function notify(text, isError) {
  const box = $("manage-message");
  box.textContent = text;
  box.className = isError ? "error" : "success";
  box.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { box.hidden = true; }, 5000);
}

// ---------- READ: the table ----------

function renderTable() {
  const body = $("items-body");
  body.replaceChildren();
  const word = state.filter.trim().toLowerCase();
  const rows = state.items.filter((item) => item.name.toLowerCase().includes(word));

  $("items-count").textContent = rows.length + " of " + state.items.length + " items";
  if (rows.length === 0) {
    const row = el("tr");
    const cell = el("td", "empty", "No items match.");
    cell.colSpan = 6;
    row.append(cell);
    body.append(row);
    return;
  }

  for (const item of rows) {
    const row = el("tr");
    const photoCell = el("td", "photo-col");
    const thumb = el("button", "thumb-button");
    thumb.type = "button";
    thumb.title = item.image_url ? "Change photo" : "Add a photo";
    thumb.setAttribute("aria-label", thumb.title + " for " + item.name);
    if (item.image_url) {
      const img = el("img");
      img.src = item.image_url;
      img.alt = "";
      thumb.append(img);
    } else {
      thumb.append(el("span", "thumb-plus", "+"));
    }
    thumb.addEventListener("click", () => openPhoto(item));
    photoCell.append(thumb);
    row.append(photoCell, el("td", "", item.name), el("td", "", item.category));
    row.append(el("td", "num", money(item.price)));

    const stock = el("td", "num", String(item.stock));
    if (item.low_stock) stock.append(el("span", "badge-low", "Low"));
    row.append(stock);

    const cell = el("td");
    const actions = el("div", "row-actions");
    cell.append(actions);
    if (item.is_active === false) {
      actions.append(el("span", "badge-hidden", "Hidden"));
    } else {
      actions.append(
        actionButton("Change price", () => openDialog("price", item)),
        actionButton("Restock", () => openDialog("restock", item)),
        actionButton("Photo", () => openPhoto(item)),
        actionButton("Hide", () => openDialog("hide", item))
      );
    }
    row.append(cell);
    body.append(row);
  }
}

function actionButton(label, onClick) {
  const button = el("button", "ghost", label);
  button.type = "button";
  button.addEventListener("click", onClick);
  return button;
}

async function loadItems() {
  try {
    state.items = await api("/api/menu");
    renderTable();
  } catch (error) {
    notify("Could not load the menu: " + error.message, true);
  }
}

// ---------- CREATE: the add form ----------

async function addItem(event) {
  event.preventDefault();
  const error = $("add-error");
  error.hidden = true;

  const stockText = $("new-stock").value.trim();
  const button = $("add-button");
  button.disabled = true;               // no double click = no double item
  try {
    const item = await post("/api/menu", {
      name: $("new-name").value,
      category: $("new-category").value,
      price: $("new-price").value,
      stock: stockText === "" ? 0 : stockText,
    });
    $("add-form").reset();
    notify(item.name + " added to the menu.");
    await loadItems();
  } catch (problem) {
    error.textContent = problem.message;
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
}

// ---------- UPDATE + DELETE (hide): one pop-up, three modes ----------

const MODES = {
  price: {
    title: "Change price",
    label: "New price (Rs.)",
    save: "Save price",
    inputType: "text",
    run: (item, value) => post("/api/menu/" + item.item_id + "/price", { price: value }),
    done: (item) => "Price of " + item.name + " updated.",
  },
  restock: {
    title: "Restock",
    label: "Quantity to add",
    save: "Add stock",
    inputType: "number",
    run: (item, value) => post("/api/menu/" + item.item_id + "/restock", { quantity: value }),
    done: (item) => "Stock of " + item.name + " updated.",
  },
  hide: {
    title: "Hide item",
    save: "Hide item",
    text: (item) => "Hide " + item.name + " from the counter? Old orders keep their history.",
    run: (item) => post("/api/menu/" + item.item_id + "/hide", {}),
    done: (item) => item.name + " is hidden.",
  },
};

const dialog = $("edit-dialog");
let current = null;                      // { mode, item }

function openDialog(modeName, item) {
  const mode = MODES[modeName];
  current = { mode, item };

  $("edit-title").textContent = mode.title + ": " + item.name;
  $("edit-text").textContent = mode.text ? mode.text(item) : "";
  $("edit-text").hidden = !mode.text;
  $("edit-error").hidden = true;
  $("edit-save").textContent = mode.save;

  const wantsInput = Boolean(mode.label);
  $("edit-field").hidden = !wantsInput;
  const input = $("edit-input");
  if (wantsInput) {
    $("edit-label").textContent = mode.label;
    input.type = mode.inputType;
    input.min = "1";
    input.value = modeName === "price" ? Number(item.price).toFixed(2) : "";
  }
  dialog.showModal();
  if (wantsInput) {
    input.focus();
    input.select();
  }
}

async function saveDialog(event) {
  event.preventDefault();
  const { mode, item } = current;
  const save = $("edit-save");
  save.disabled = true;
  try {
    await mode.run(item, $("edit-input").value);
    dialog.close();
    notify(mode.done(item));
    await loadItems();
  } catch (problem) {
    $("edit-error").textContent = problem.message;
    $("edit-error").hidden = false;
  } finally {
    save.disabled = false;
  }
}

// ---------- photos ----------

const photoDialog = $("photo-dialog");
const MAX_PHOTO_SIDE = 900;          // pixels: plenty for a card, and small enough to load fast
let photoItem = null;
let photoData = null;                // the shrunk photo, as "data:image/jpeg;base64,..."

function showPhotoError(text) {
  $("photo-error").textContent = text;
  $("photo-error").hidden = !text;
}

function showPreview(src) {
  const box = $("photo-preview");
  box.replaceChildren();
  if (src) {
    const img = el("img");
    img.src = src;
    img.alt = "Preview";
    box.append(img);
  } else {
    box.append(el("span", "muted", "No photo yet"));
  }
}

function openPhoto(item) {
  photoItem = item;
  photoData = null;
  $("photo-title").textContent = "Photo: " + item.name;
  $("photo-file").value = "";
  $("photo-remove").hidden = !item.image_url;
  showPhotoError("");
  showPreview(item.image_url);
  photoDialog.showModal();
}

/** Read the chosen file, shrink it on a canvas, and keep it as a JPEG ready to send. */
function shrinkPhoto(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("The file could not be read."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("That file is not a photo."));
      img.onload = () => {
        const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        const context = canvas.getContext("2d");
        context.fillStyle = "#ffffff";              // transparent PNGs get a white background
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(img, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", 0.85));
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

async function photoChosen() {
  const file = $("photo-file").files[0];
  showPhotoError("");
  if (!file) return;
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    showPhotoError("Choose a JPEG, PNG or WebP photo.");
    return;
  }
  try {
    photoData = await shrinkPhoto(file);
    showPreview(photoData);
  } catch (problem) {
    photoData = null;
    showPhotoError(problem.message);
  }
}

async function savePhoto(event) {
  event.preventDefault();
  if (!photoData) {
    showPhotoError("Choose a photo first.");
    return;
  }
  const save = $("photo-save");
  save.disabled = true;
  try {
    await post("/api/menu/" + photoItem.item_id + "/image", { image: photoData });
    photoDialog.close();
    notify("Photo of " + photoItem.name + " saved.");
    await loadItems();
  } catch (problem) {
    showPhotoError(problem.message);
  } finally {
    save.disabled = false;
  }
}

async function removePhoto() {
  try {
    await api("/api/menu/" + photoItem.item_id + "/image", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
    });
    photoDialog.close();
    notify("Photo of " + photoItem.name + " removed.");
    await loadItems();
  } catch (problem) {
    showPhotoError(problem.message);
  }
}

$("photo-file").addEventListener("change", photoChosen);
$("photo-form").addEventListener("submit", savePhoto);
$("photo-remove").addEventListener("click", removePhoto);
$("photo-cancel").addEventListener("click", () => photoDialog.close());

// ---------- start ----------

const categorySelect = $("new-category");
for (const name of ["Coffee", "Tea", "Cold Drinks", "Food", "Dessert"]) {
  const option = el("option", "", name);
  option.value = name;
  categorySelect.append(option);
}

$("add-form").addEventListener("submit", addItem);
$("edit-form").addEventListener("submit", saveDialog);
$("edit-cancel").addEventListener("click", () => dialog.close());
$("filter").addEventListener("input", (event) => {
  state.filter = event.target.value;
  renderTable();
});

loadItems();