"use strict";

// The order being built: item_id -> { item, quantity }  (a Map is like a Python dict)
const cart = new Map();
let previewTicket = 0;   // numbers each request so old answers can be ignored
let lastTotals = null;   // newest answer from /api/orders/preview

const $ = (id) => document.getElementById(id);
const ui = {
  empty: $("cart-empty"),
  count: $("order-count"),
  customer: $("customer-name"),
  paidRow: $("paid-row"),
  subtotalLabel: $("t-subtotal-label"),
  lines: $("cart-lines"),
  details: $("cart-details"),
  discountType: $("discount-type"),
  discountValue: $("discount-value"),
  subtotal: $("t-subtotal"),
  discountRow: $("t-discount-row"),
  discountLabel: $("t-discount-label"),
  discount: $("t-discount"),
  tax: $("t-tax"),
  total: $("t-total"),
  paid: $("paid"),
  exact: $("exact"),
  changeLine: $("change-line"),
  error: $("cart-error"),
  pay: $("pay"),
  clear: $("clear"),
  dialog: $("receipt-dialog"),
  receiptChange: $("receipt-change"),
  receiptText: $("receipt-text"),
  receiptFile: $("receipt-file"),
  receiptClose: $("receipt-close"),
};

// ---------- small helpers ----------

function postJson(body) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

function selectedMethod() {
  return document.querySelector('input[name="method"]:checked').value;
}

function selectedOrderType() {
  return document.querySelector('input[name="order-type"]:checked').value;
}

function itemCount() {
  let count = 0;
  for (const line of cart.values()) count += line.quantity;
  return count;
}

function showCartError(text) {
  ui.error.textContent = text;
  ui.error.hidden = false;
}

function clearCartError() {
  ui.error.hidden = true;
}

/** What we send to the server: only ids and quantities. The server knows the prices. */
function orderPayload() {
  return {
    items: [...cart.values()].map((line) => ({
      item_id: line.item.item_id,
      quantity: line.quantity,
    })),
    discount: {
      type: ui.discountType.value,
      value: Number(ui.discountValue.value) || 0,
    },
    order_type: selectedOrderType(),
    customer_name: ui.customer.value,
  };
}

// ---------- changing the cart ----------

function addToCart(item) {
  const line = cart.get(item.item_id);
  const wanted = line ? line.quantity + 1 : 1;
  if (wanted > item.stock) {
    showCartError("Only " + item.stock + " of " + item.name + " left.");
    return;
  }
  cart.set(item.item_id, { item, quantity: wanted });
  cartChanged();
}

function changeQuantity(itemId, step) {
  const line = cart.get(itemId);
  const wanted = line.quantity + step;
  if (wanted <= 0) {
    cart.delete(itemId);
  } else if (wanted > line.item.stock) {
    showCartError("Only " + line.item.stock + " of " + line.item.name + " left.");
    return;
  } else {
    line.quantity = wanted;
  }
  cartChanged();
}

function cartChanged() {
  clearCartError();
  renderLines();
  updateTotals();
}

function resetCart() {
  cart.clear();
  previewTicket++;          // forget any answer that is still on its way
  lastTotals = null;
  ui.discountType.value = "none";
  ui.discountValue.value = "";
  ui.discountValue.hidden = true;
  ui.paid.value = "";
  ui.customer.value = "";
  document.querySelector('input[name="method"][value="cash"]').checked = true;
  document.querySelector('input[name="order-type"][value="takeaway"]').checked = true;
  methodChanged();
  clearCartError();
  renderLines();
}

// ---------- drawing ----------

function smallButton(text, label, onClick) {
  const button = el("button", "small", text);
  button.type = "button";
  button.setAttribute("aria-label", label);
  button.addEventListener("click", onClick);
  return button;
}

function renderLines() {
  const isEmpty = cart.size === 0;
  ui.empty.hidden = !isEmpty;
  ui.details.hidden = isEmpty;
  ui.lines.replaceChildren();
  const count = itemCount();
  ui.count.textContent = isEmpty ? "" : count + (count === 1 ? " item" : " items");

  for (const { item, quantity } of cart.values()) {
    const row = el("li", "cart-line");
    row.append(itemPicture(item, "line-picture"));      // from menu.js

    const info = el("span", "line-info");
    info.append(el("span", "cart-name", item.name), el("span", "line-price", money(item.price)));

    const stepper = el("span", "stepper");
    const amount = el("output", "", String(quantity));
    stepper.append(
      smallButton("\u2212", "One less " + item.name, () => changeQuantity(item.item_id, -1)),
      amount,
      smallButton("+", "One more " + item.name, () => changeQuantity(item.item_id, +1))
    );
    row.append(info, stepper, el("span", "cart-sum", money(item.price * quantity)));
    ui.lines.append(row);
  }
}

function showTotals(result) {
  if (result === null) {
    for (const node of [ui.subtotal, ui.discount, ui.tax, ui.total]) node.textContent = "-";
    ui.pay.textContent = "Charge";
    ui.discountRow.hidden = true;
    updateChange();
    return;
  }
  const count = itemCount();
  ui.subtotalLabel.textContent = "Subtotal (" + count + (count === 1 ? " item)" : " items)");
  ui.subtotal.textContent = money(result.subtotal);
  ui.discountRow.hidden = result.discount === 0;
  ui.discountLabel.textContent = "Discount (" + result.discount_label + ")";
  ui.discount.textContent = "-" + money(result.discount);
  ui.tax.textContent = money(result.tax);
  ui.total.textContent = money(result.total);
  ui.pay.textContent = "Charge " + money(result.total);

  if (selectedMethod() === "card") setExact();
  updateChange();
}

function setExact() {
  if (lastTotals) ui.paid.value = lastTotals.total.toFixed(2);
  updateChange();
}

function updateChange() {
  if (!lastTotals || ui.paid.value === "" || selectedMethod() === "card") {
    ui.changeLine.hidden = true;
    return;
  }
  const difference = Math.round((Number(ui.paid.value) - lastTotals.total) * 100) / 100;
  ui.changeLine.hidden = false;
  ui.changeLine.classList.toggle("short", difference < 0);
  ui.changeLine.textContent =
    difference >= 0 ? "Change: " + money(difference) : "Short by " + money(-difference);
}

// ---------- talking to the server ----------

async function updateTotals() {
  if (cart.size === 0) {
    lastTotals = null;
    return;
  }
  const ticket = ++previewTicket;
  try {
    const result = await api("/api/orders/preview", postJson(orderPayload()));
    if (ticket !== previewTicket) return;   // a newer request has already been sent
    lastTotals = result;
    showTotals(result);
  } catch (error) {
    if (ticket !== previewTicket) return;
    lastTotals = null;
    showTotals(null);
    showCartError(error.message);
  }
}

async function charge() {
  clearCartError();
  ui.pay.disabled = true;      // stops a double click from saving the order twice
  try {
    const result = await api(
      "/api/orders",
      postJson({ ...orderPayload(), payment_method: selectedMethod(), paid: ui.paid.value })
    );
    showReceipt(result);
  } catch (error) {
    showCartError(error.message);
  } finally {
    ui.pay.disabled = false;
  }
}

function showReceipt(result) {
  ui.receiptChange.textContent = "Change to give: " + money(result.change);
  ui.receiptText.textContent = result.receipt_text;
  ui.receiptFile.textContent = result.receipt_file
    ? "Saved as " + result.receipt_file
    : "The order is saved, but the receipt file could not be written.";
  ui.dialog.showModal();
}

// ---------- wiring ----------

document.addEventListener("add-to-cart", (event) => addToCart(event.detail));

ui.discountType.addEventListener("change", () => {
  const type = ui.discountType.value;
  ui.discountValue.hidden = type === "none";
  ui.discountValue.placeholder = type === "percent" ? "10" : "100";
  updateTotals();
});
ui.discountValue.addEventListener("input", updateTotals);
ui.paid.addEventListener("input", updateChange);
ui.exact.addEventListener("click", setExact);
ui.pay.addEventListener("click", charge);
ui.clear.addEventListener("click", resetCart);

/** Card: the machine charges the exact total, so the "cash received" box is not needed. */
function methodChanged() {
  const card = selectedMethod() === "card";
  ui.paidRow.hidden = card;
  if (card) setExact();
  else updateChange();
}

for (const radio of document.querySelectorAll('input[name="method"]')) {
  radio.addEventListener("change", methodChanged);
}

ui.receiptClose.addEventListener("click", () => ui.dialog.close());
ui.dialog.addEventListener("close", () => {
  resetCart();
  loadMenu();               // from menu.js: stock numbers changed
});