"use strict";

const $ = (id) => document.getElementById(id);
let allOrders = [];                        // everything the server sent
let voiding = null;
let role = "cashier";                      // asked from the server below; only an admin sees Void

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function money(value) {
  return "Rs. " + Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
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

function notify(text, isError) {
  const box = $("manage-message");
  box.textContent = text;
  box.className = isError ? "error" : "success";
  box.hidden = false;
}

const isAdmin = () => role === "admin";

function render() {
  const wanted = $("status-filter").value;     // "", "paid" or "void"
  const orders = wanted ? allOrders.filter((order) => order.status === wanted) : allOrders;
  const body = $("orders-body");
  body.replaceChildren();
  $("orders-count").textContent = orders.length + " shown";
  if (!orders.length) {
    const row = el("tr");
    const cell = el("td", "empty", "No orders yet.");
    cell.colSpan = 6;
    row.append(cell);
    body.append(row);
    return;
  }
  for (const order of orders) {
    const row = el("tr");
    const status = el("td");
    if (order.status === "void") {
      const badge = el("span", "badge-hidden", "Void");
      badge.title = (order.void_reason || "") + (order.voided_by ? " (by " + order.voided_by + ")" : "");
      status.append(badge);
    } else {
      status.textContent = "Paid";
    }

    const actions = el("td");
    const box = el("div", "row-actions");
    const view = el("button", "ghost", "Receipt");
    view.type = "button";
    view.addEventListener("click", () => showReceipt(order.order_id));
    box.append(view);
    if (isAdmin() && order.status !== "void") {
      const voidButton = el("button", "ghost", "Void");
      voidButton.type = "button";
      voidButton.addEventListener("click", () => openVoid(order));
      box.append(voidButton);
    }
    actions.append(box);

    row.append(
      el("td", "", "#" + String(order.order_id).padStart(4, "0")),
      el("td", "", order.created_at),
      el("td", "", order.payment_method),
      el("td", "num", money(order.total)),
      status,
      actions,
    );
    body.append(row);
  }
}

async function load() {
  try {
    allOrders = await api("/api/orders?limit=100");
    render();
  } catch (problem) {
    notify(problem.message, true);
  }
}

async function showReceipt(id) {
  try {
    const data = await api("/api/orders/" + id + "/receipt");
    $("receipt-title").textContent = "Receipt #" + String(id).padStart(4, "0");
    $("receipt-text").textContent = data.receipt;
    $("receipt-dialog").showModal();
  } catch (problem) {
    notify(problem.message, true);
  }
}

function openVoid(order) {
  voiding = order;
  $("void-title").textContent = "Void order #" + String(order.order_id).padStart(4, "0") + " (" + money(order.total) + ")";
  $("void-reason").value = "";
  $("void-restock").checked = true;
  $("void-error").hidden = true;
  $("void-dialog").showModal();
  $("void-reason").focus();
}

async function saveVoid(event) {
  event.preventDefault();
  const save = $("void-save");
  save.disabled = true;
  try {
    await post("/api/orders/" + voiding.order_id + "/void", {
      reason: $("void-reason").value,
      restock: $("void-restock").checked,
    });
    $("void-dialog").close();
    notify("Order #" + voiding.order_id + " is void.");
    await load();
  } catch (problem) {
    $("void-error").textContent = problem.message;
    $("void-error").hidden = false;
  } finally {
    save.disabled = false;
  }
}

$("status-filter").addEventListener("change", render);   // no new request: just filter the list
$("void-form").addEventListener("submit", saveVoid);
$("void-cancel").addEventListener("click", () => $("void-dialog").close());
$("receipt-print").addEventListener("click", () => window.print());

async function start() {
  try {
    role = (await api("/api/auth/me")).role;
  } catch (problem) {
    return;                                  // not logged in: session.js sends us to the login page
  }
  load();
}

start();