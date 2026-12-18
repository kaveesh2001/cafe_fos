"use strict";

const $ = (id) => document.getElementById(id);
let allEntries = [];                       // everything the server sent

// The database keeps short codes; people read these words instead.
const ACTION_NAMES = {
  login: "Logged in",
  logout: "Logged out",
  login_failed: "Wrong password",
  order_voided: "Voided an order",
  price_changed: "Changed a price",
  restocked: "Restocked",
  item_added: "Added an item",
  item_hidden: "Hid an item",
  day_closed: "Closed the day",
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path) {
  const response = await fetch(path);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function render() {
  const wanted = $("action-filter").value;    // "" = everything
  const entries = wanted ? allEntries.filter((entry) => entry.action === wanted) : allEntries;
  const body = $("log-body");
  body.replaceChildren();
  $("log-count").textContent = entries.length + " shown";

  if (!entries.length) {
    const row = el("tr");
    const cell = el("td", "empty", "Nothing here yet.");
    cell.colSpan = 5;
    row.append(cell);
    body.append(row);
    return;
  }
  for (const entry of entries) {
    const row = el("tr");
    row.append(
      el("td", "", entry.at),
      el("td", "", entry.username),
      el("td", "", ACTION_NAMES[entry.action] || entry.action),
      el("td", "", entry.target),
      el("td", "details", entry.details),
    );
    body.append(row);
  }
}

async function load() {
  try {
    allEntries = await api("/api/audit?limit=300");
    render();
  } catch (problem) {
    const box = $("manage-message");
    box.textContent = problem.message;
    box.className = "error";
    box.hidden = false;
  }
}

$("action-filter").addEventListener("change", render);   // just filter the list, no new request
load();