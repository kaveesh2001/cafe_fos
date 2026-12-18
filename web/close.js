"use strict";

/*
 * "Close the day" panel. Loaded after dashboard.js, so it can use $, el and money from there.
 * Python does the real maths (expected cash, difference, short/over) and saves the result.
 * The live hint and the numbers in the confirm box are only a preview for the person typing.
 */

let closeData = null;            // the newest answer from /api/closing/preview
let closeTicket = 0;             // ignore answers that arrive late
let closeTimer = null;

// ---------- small helpers ----------

async function closeRequest(path, options) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "Request failed.");
  return body;
}

/** Today as 2026-12-03 in the computer's own time zone (toISOString would use UTC). */
function todayLocal() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate());
}

/** "10,450.50" -> 10450.5.  Empty or not a number -> null. */
function readMoney(text) {
  const cleaned = String(text).replace(/,/g, "").trim();
  if (cleaned === "") return null;
  const number = Number(cleaned);
  return Number.isFinite(number) && number >= 0 ? number : null;
}

function statusOf(difference) {          // same rule as difference_status() in Python
  if (Math.abs(difference) < 0.005) return "balanced";
  return difference > 0 ? "over" : "short";
}

function statusText(status, difference) {
  if (status === "balanced") return "Balanced";
  return (status === "short" ? "Short " : "Over ") + money(Math.abs(difference));
}

function showCloseError(text) {
  $("close-error").textContent = text;
  $("close-error").hidden = false;
}

// ---------- the numbers for the chosen day ----------

async function loadClosePreview() {
  const ticket = ++closeTicket;
  if ($("close-day").value === "") $("close-day").value = todayLocal();
  const query = "?day=" + encodeURIComponent($("close-day").value) +
                "&float=" + encodeURIComponent($("close-float").value.trim() || "0");
  try {
    const data = await closeRequest("/api/closing/preview" + query);
    if (ticket !== closeTicket) return;
    $("close-error").hidden = true;
    closeData = data;
    renderClose();
  } catch (error) {
    if (ticket !== closeTicket) return;
    showCloseError(error.message);
  }
}

function renderClose() {
  const closed = closeData.closed;
  const figures = closed ? closeData.closing : closeData;

  $("c-orders").textContent = figures.orders;
  $("c-card").textContent = money(figures.card_sales);
  $("c-cash").textContent = money(figures.cash_sales);
  $("c-total").textContent = money(figures.total_sales);
  $("c-expected").textContent = money(figures.expected_cash);

  $("close-form").hidden = closed;
  $("close-done").hidden = !closed;
  if (closed) {
    renderClosed(closeData.closing);
  } else {
    updateHint();
  }
}

function renderClosed(closing) {
  const badge = el("span", "diff-badge " + closing.status, statusText(closing.status, closing.difference));
  $("done-badge").replaceChildren(el("span", "done-title", "Closed. "), badge);
  $("done-meta").textContent = "By " + closing.closed_by + " at " + closing.closed_at +
    (closing.note ? " · Note: " + closing.note : "");
  $("d-expected").textContent = money(closing.expected_cash);
  $("d-counted").textContent = money(closing.counted_cash);
  $("done-report").textContent = closing.report_text;
  $("done-file").textContent = closing.report_file
    ? "Saved as " + closing.report_file
    : "The report file could not be saved. The numbers are safe in the database.";
}

function updateHint() {
  const hint = $("close-hint");
  const counted = readMoney($("close-counted").value);
  if (counted === null || !closeData || closeData.closed) {
    hint.textContent = "";
    hint.className = "close-hint";
    return;
  }
  const difference = Math.round((counted - closeData.expected_cash) * 100) / 100;
  const status = statusOf(difference);
  hint.textContent = statusText(status, difference);
  hint.className = "close-hint " + status;
}

// ---------- closing: review, then confirm ----------

const closeDialog = $("close-dialog");

function reviewClose(event) {
  event.preventDefault();
  $("close-error").hidden = true;
  const counted = readMoney($("close-counted").value);
  if (counted === null) {
    showCloseError("Type the cash you counted, for example 10450.50");
    $("close-counted").focus();
    return;
  }
  const difference = Math.round((counted - closeData.expected_cash) * 100) / 100;
  $("close-dialog-title").textContent = "Close " + closeData.day + "?";
  $("q-expected").textContent = money(closeData.expected_cash);
  $("q-counted").textContent = money(counted);
  $("q-diff").textContent = statusText(statusOf(difference), difference);
  closeDialog.showModal();
}

async function confirmClose() {
  const button = $("close-confirm");
  button.disabled = true;                       // one click = one closing
  try {
    const closing = await closeRequest("/api/closing", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        day: $("close-day").value,
        counted_cash: $("close-counted").value,
        opening_float: $("close-float").value.trim() || "0",
        note: $("close-note").value,
      }),
    });
    closeDialog.close();
    closeData = { day: closing.closing_date, closed: true, closing };
    renderClose();
    loadCloseHistory();
  } catch (error) {
    closeDialog.close();
    showCloseError(error.message);
  } finally {
    button.disabled = false;
  }
}

// ---------- recent closings ----------

async function loadCloseHistory() {
  const host = $("close-history");
  try {
    const rows = await closeRequest("/api/closing?limit=10");
    if (rows.length === 0) {
      host.replaceChildren(el("p", "note", "No day has been closed yet."));
      return;
    }
    const summary = await closeRequest("/api/closing/summary?limit=10");
    const head = el("tr");
    for (const name of ["Day", "Orders", "Total sales", "Counted cash", "Result", "Closed by"]) {
      head.append(el("th", "", name));
    }
    const body = el("tbody");
    for (const row of rows) {
      const line = el("tr");
      const dayCell = el("td");
      const open = el("button", "link-button", row.closing_date);
      open.type = "button";
      open.addEventListener("click", () => {
        $("close-day").value = row.closing_date;
        loadClosePreview();
        $("close-panel").scrollIntoView({ behavior: "smooth", block: "start" });
      });
      dayCell.append(open);

      const resultCell = el("td");
      resultCell.append(el("span", "diff-badge " + row.status, statusText(row.status, row.difference)));
      line.append(dayCell, el("td", "num", String(row.orders)), el("td", "num", money(row.total_sales)),
        el("td", "num", money(row.counted_cash)), resultCell, el("td", "", row.closed_by));
      body.append(line);
    }
    const table = el("table");
    const thead = el("thead");
    thead.append(head);
    table.append(thead, body);
    const scroller = el("div", "scroll");
    scroller.append(table);
    const line = "Last " + summary.days + " closings: " + summary.balanced + " balanced, " +
      summary.short + " short, " + summary.over + " over. Net difference: " + money(summary.net_difference) + ".";
    host.replaceChildren(el("p", "note", line), scroller);
  } catch (error) {
    host.replaceChildren(el("p", "note", "Could not load the history: " + error.message));
  }
}

// ---------- start ----------

$("close-day").max = todayLocal();
$("close-day").value = todayLocal();
$("close-day").addEventListener("change", loadClosePreview);
$("close-float").addEventListener("input", () => {
  clearTimeout(closeTimer);
  closeTimer = setTimeout(loadClosePreview, 300);        // wait until typing pauses
});
$("close-counted").addEventListener("input", updateHint);
$("close-form").addEventListener("submit", reviewClose);
$("close-cancel").addEventListener("click", () => closeDialog.close());
$("close-confirm").addEventListener("click", confirmClose);

loadClosePreview();
loadCloseHistory();