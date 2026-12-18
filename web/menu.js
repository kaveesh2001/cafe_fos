"use strict";

// ---------- shared helpers (cart.js uses these too) ----------

/** Make an HTML element. Using textContent keeps menu names safe. */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** 1234.5 -> "Rs. 1,234.50" */
function money(value) {
  return "Rs. " + Number(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/** Call the Python server and return the JSON. Throws if the server says no. */
async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed.");
  }
  return data;
}

// ---------- one icon per category (drawn, not photographed - no copyright issues) ----------

const CATEGORY_ICONS = {
  "Coffee": '<path d="M4 9h13v6a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4V9Z"/><path d="M17 10h1.5a2.5 2.5 0 0 1 0 5H17"/><path d="M7 6c0-1 1-1 1-2S7 2.5 7 2M11 6c0-1 1-1 1-2s-1-1.5-1-2"/>',
  "Tea": '<path d="M3 9h14v5a4.5 4.5 0 0 1-4.5 4.5h-5A4.5 4.5 0 0 1 3 14V9Z"/><path d="M17 10h1.8a2 2 0 0 1 0 4H17"/><path d="M8.5 4 7 6.5M12 4l-1.5 2.5"/>',
  "Cold Drinks": '<path d="M6 3h12l-1.2 15.5a2 2 0 0 1-2 1.8H9.2a2 2 0 0 1-2-1.8L6 3Z"/><path d="M5.3 7h13.4M12 7v12M9.5 10l1 1.4M14.5 10l-1 1.4"/>',
  "Food": '<path d="M4 11 12 4l8 7"/><path d="M5 11h14v2a6 6 0 0 1-6 6h-2a6 6 0 0 1-6-6v-2Z"/><path d="M3 19h18"/>',
  "Dessert": '<path d="M12 3v4M4 20V13a8 8 0 0 1 16 0v7"/><path d="M4 16.5h16"/><path d="M4 20h16"/>',
};
const DEFAULT_ICON = '<circle cx="12" cy="12" r="8"/>';

function categoryIcon(category) {
  const wrap = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  wrap.setAttribute("viewBox", "0 0 24 24");
  wrap.innerHTML = CATEGORY_ICONS[category] || DEFAULT_ICON;
  return wrap;
}

// ---------- a photo, or the category drawing when there is no photo ----------

/** The picture for an item: its photo if it has one, else the category icon on a soft colour. */
function itemPicture(item, className) {
  const box = el("span", className);
  box.dataset.category = item.category;
  if (item.image_url) {
    const img = el("img");
    img.src = item.image_url;
    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener("error", () => img.replaceWith(categoryIcon(item.category)));
    box.append(img);
  } else {
    box.classList.add("no-photo");
    box.append(categoryIcon(item.category));
  }
  return box;
}

// ---------- the menu screen ----------

const state = { items: [], category: "All", search: "", inStockOnly: false };

const grid = document.getElementById("menu-grid");
const chips = document.getElementById("categories");
const searchBox = document.getElementById("search");
const inStockBox = document.getElementById("in-stock");
const message = document.getElementById("menu-message");

function showMessage(text) {
  message.textContent = text;
  message.hidden = false;
}

function hideMessage() {
  message.hidden = true;
}

async function loadMenu() {
  try {
    state.items = await api("/api/menu");
    renderCategories();
    renderMenu();
  } catch (error) {
    grid.replaceChildren();
    showMessage("Could not load the menu: " + error.message);
  }
}

function renderCategories() {
  const names = ["All", ...new Set(state.items.map((item) => item.category))];
  chips.replaceChildren();

  for (const name of names) {
    const chip = el("button", "filter-chip" + (name === state.category ? " active" : ""), name);
    chip.type = "button";
    chip.setAttribute("aria-pressed", String(name === state.category));
    chip.addEventListener("click", () => {
      state.category = name;
      renderCategories();
      renderMenu();
    });
    chips.append(chip);
  }
}

function visibleItems() {
  const word = state.search.trim().toLowerCase();
  return state.items.filter(
    (item) =>
      (state.category === "All" || item.category === state.category) &&
      item.name.toLowerCase().includes(word) &&
      (!state.inStockOnly || item.stock > 0)
  );
}

function renderMenu() {
  const items = visibleItems();
  grid.replaceChildren();

  if (items.length === 0) {
    showMessage(state.inStockOnly ? "No items in stock match." : "No items match.");
    return;
  }
  hideMessage();
  for (const item of items) {
    grid.append(menuCard(item));
  }
}

/** One product card: category, big picture, name, price and a + button. The whole card adds it. */
function menuCard(item) {
  const soldOut = item.stock === 0;
  const card = el("button", "product" + (soldOut ? " sold-out" : ""));
  card.type = "button";
  card.disabled = soldOut;
  card.dataset.category = item.category;
  card.setAttribute("aria-label", "Add " + item.name + ", " + money(item.price));

  const top = el("span", "product-top");
  top.append(el("span", "product-category", item.category));
  if (soldOut) {
    top.append(el("span", "stock-badge out", "Sold out"));
  } else if (item.low_stock) {
    top.append(el("span", "stock-badge", item.stock + " left"));
  }
  card.append(top, itemPicture(item, "product-picture"));

  const bottom = el("span", "product-bottom");
  const text = el("span", "product-text");
  text.append(el("span", "product-name", item.name), el("span", "product-price", money(item.price)));
  const plus = el("span", "plus", "+");
  plus.setAttribute("aria-hidden", "true");
  bottom.append(text, plus);
  card.append(bottom);

  card.addEventListener("click", () => {
    document.dispatchEvent(new CustomEvent("add-to-cart", { detail: item }));
    card.classList.remove("added");
    void card.offsetWidth;                 // restart the little "added" animation
    card.classList.add("added");
  });
  return card;
}

searchBox.addEventListener("input", () => {
  state.search = searchBox.value;
  renderMenu();
});

inStockBox.addEventListener("change", () => {
  state.inStockOnly = inStockBox.checked;
  renderMenu();
});

loadMenu();