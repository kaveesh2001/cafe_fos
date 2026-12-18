"use strict";

const PERIODS = [1, 7, 14, 30, 90];     // days
const LOW_STOCK_LIMIT = 10;          // same number as MenuItem.LOW_STOCK_LIMIT in Python
const view = { days: 7 };
let data = null;                     // the newest numbers from the server
let loadTicket = 0;                  // ignore answers that arrive late
let firstDraw = true;                // the bars grow only the first time
let drawnWidth = 0;                  // width the charts were drawn for

const $ = (id) => document.getElementById(id);
const dash = $("dash");
const tip = $("tip");

// ---------- helpers (same ideas as menu.js) ----------

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function svgEl(name, attributes) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes || {})) {
    node.setAttribute(key, value);
  }
  return node;
}

function money(value) {
  return "Rs. " + Number(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/** 408800.4 -> "Rs. 408,800" (big headline numbers do not need the cents) */
function rupees(value) {
  return "Rs. " + Math.round(value).toLocaleString("en-US");
}

async function api(path) {
  const response = await fetch(path);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "Request failed.");
  return body;
}

function compact(value) {
  const tidy = (n) => String(Math.round(n * 10) / 10);
  if (Math.abs(value) >= 1e6) return tidy(value / 1e6) + "M";
  if (Math.abs(value) >= 1e3) return tidy(value / 1e3) + "K";
  return String(value);
}

function shortDate(iso) {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function longDate(iso) {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "short", month: "short", day: "numeric",
  });
}

function hourLabel(hour) {
  return String(hour).padStart(2, "0") + ":00";
}

/** "2026-12-08" + (-7 days) -> "2026-12-01". Uses UTC so the time zone cannot shift the day. */
function addDays(iso, days) {
  const day = new Date(iso + "T00:00:00Z");
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

/** Change from the previous period, in percent. null when there is nothing to compare with. */
function percentChange(now, before) {
  if (!before) return null;
  return ((now - before) / before) * 100;
}

/** "vs yesterday" or "vs previous 7 days" */
function compareLabel() {
  return view.days === 1 ? "vs yesterday" : "vs previous " + view.days + " days";
}

function titleCase(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/** Round the top of the axis up to a clean number: 0, 20K, 40K ... */
function niceScale(maxValue, ticks) {
  if (maxValue <= 0) return { max: ticks, step: 1 };
  const rough = maxValue / ticks;
  const power = 10 ** Math.floor(Math.log10(rough));
  const fraction = rough / power;
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10;
  const step = nice * power;
  return { max: Math.ceil(maxValue / step) * step, step };
}

/** A bar with a rounded top and a square bottom. */
function roundedTop(x, y, width, height, radius) {
  const r = Math.min(radius, height, width / 2);
  const bottom = y + height;
  return (
    `M${x},${bottom} V${y + r} Q${x},${y} ${x + r},${y} H${x + width - r} ` +
    `Q${x + width},${y} ${x + width},${y + r} V${bottom} Z`
  );
}

function emptyNote(host, text) {
  host.replaceChildren(el("p", "note", text));
}

// ---------- tooltip (shows the same numbers on hover and on keyboard focus) ----------

function showTip(lines, x, y) {
  tip.replaceChildren(el("strong", "", lines[0]), ...lines.slice(1).map((line) => el("span", "", line)));
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  const left = Math.min(x + 14, window.innerWidth - box.width - 8);
  const top = y - box.height - 12 < 8 ? y + 18 : y - box.height - 12;
  tip.style.left = Math.max(8, left) + "px";
  tip.style.top = top + "px";
}

function hideTip() {
  tip.hidden = true;
}

function attachTip(node, lines) {
  const follow = (event) => showTip(lines, event.clientX, event.clientY);
  node.addEventListener("pointerenter", follow);
  node.addEventListener("pointermove", follow);
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", () => {
    const box = node.getBoundingClientRect();
    showTip(lines, box.left + box.width / 2, box.top);
  });
  node.addEventListener("blur", hideTip);
}

// ---------- hero sparkline: revenue each day, drawn in white on the green card ----------

/** rows: [{ label, value, tip: [bigText, smallText] }] */
function sparkline(host, rows) {
  host.replaceChildren();
  const width = Math.max(host.clientWidth, 200);
  const height = 112;
  const pad = { top: 12, right: 8, bottom: 24, left: 6 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxValue = Math.max(...rows.map((row) => row.value), 1);

  const x = (i) => pad.left + (rows.length === 1 ? plotW / 2 : (i * plotW) / (rows.length - 1));
  const y = (value) => pad.top + plotH * (1 - value / maxValue);

  const points = rows.map((row, i) => `${x(i)},${y(row.value)}`);
  const svg = svgEl("svg", { width, height, viewBox: `0 0 ${width} ${height}` });

  svg.append(svgEl("path", {
    class: "area",
    d: `M${x(0)},${pad.top + plotH} L${points.join(" L")} L${x(rows.length - 1)},${pad.top + plotH} Z`,
  }));
  svg.append(svgEl("path", { class: "line", d: `M${points.join(" L")}` }));

  // the first and the last day under the line, so the shape has a time scale
  const first = svgEl("text", { x: pad.left, y: height - 6, "text-anchor": "start" });
  first.textContent = rows[0].label;
  const last = svgEl("text", { x: width - pad.right, y: height - 6, "text-anchor": "end" });
  last.textContent = rows[rows.length - 1].label;
  svg.append(first, last);

  const slot = plotW / rows.length;
  rows.forEach((row, i) => {
    const group = svgEl("g", { class: "slot" });
    group.append(svgEl("rect", { class: "hit", x: x(i) - slot / 2, y: 0, width: slot, height }));
    group.append(svgEl("circle", { class: "point", cx: x(i), cy: y(row.value), r: 4.5 }));
    attachTip(group, row.tip);
    svg.append(group);
  });

  svg.append(svgEl("circle", { class: "end-dot", cx: x(rows.length - 1), cy: y(rows[rows.length - 1].value), r: 4.5 }));
  host.append(svg);
}

// ---------- chart: columns ----------

/**
 * rows: [{ label, value, previous, tip: [lines...], accent }]
 * accent === false draws the bar in grey (everything except the one we highlight).
 * options.average draws a dashed line at that value.
 * options.compare draws row.previous as a thin dotted line (the previous period).
 * options.maxBar is the widest a bar may be; options.labelAll writes the value on every bar.
 */
function columnChart(host, rows, options) {
  host.replaceChildren();
  const width = Math.max(host.clientWidth, 280);
  const height = 240;
  const margin = { top: 22, right: 8, bottom: 28, left: 44 };
  const plotW = width - margin.left - margin.right;
  const plotH = height - margin.top - margin.bottom;

  const maxValue = Math.max(...rows.map((row) => row.value), 0);
  const previousMax = options.compare ? Math.max(...rows.map((row) => row.previous || 0), 0) : 0;
  const scale = niceScale(Math.max(maxValue, previousMax), 4);
  const y = (value) => margin.top + plotH - (value / scale.max) * plotH;
  const slot = plotW / rows.length;
  const barWidth = Math.max(2, Math.min(options.maxBar || 26, slot * 0.62));

  const svg = svgEl("svg", {
    width, height, viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": options.title,
  });
  if (options.animate) svg.classList.add("animate");

  // gridlines + y-axis numbers
  for (let i = 0; i * scale.step <= scale.max + 1e-9; i++) {
    const value = i * scale.step;
    svg.append(svgEl("line", {
      class: i === 0 ? "axis-line" : "grid-line",
      x1: margin.left, x2: width - margin.right, y1: y(value), y2: y(value),
    }));
    const text = svgEl("text", { x: margin.left - 8, y: y(value) + 4, "text-anchor": "end" });
    text.textContent = compact(value);
    svg.append(text);
  }

  // x-axis labels: only as many as fit
  const stride = Math.ceil(rows.length / Math.max(2, Math.floor(plotW / 56)));

  const topIndex = rows.findIndex((row) => row.value === maxValue);
  rows.forEach((row, i) => {
    const cx = margin.left + slot * i + slot / 2;
    const group = svgEl("g", { class: "slot", tabindex: 0, role: "img", "aria-label": row.tip.join(", ") });
    group.append(svgEl("rect", { class: "hit", x: margin.left + slot * i, y: margin.top, width: slot, height: plotH }));

    const barHeight = (row.value / scale.max) * plotH;
    if (barHeight > 0) {
      group.append(svgEl("path", {
        class: "bar" + (row.accent === false ? " dim" : ""),
        d: roundedTop(cx - barWidth / 2, y(row.value), barWidth, barHeight, 4),
      }));
    }
    attachTip(group, row.tip);
    svg.append(group);

    if (i % stride === 0) {
      const label = svgEl("text", { x: cx, y: height - 8, "text-anchor": "middle" });
      label.textContent = row.label;
      svg.append(label);
    }
  });

  // the previous period: a thin dotted line, so it reads as "the past" next to solid bars
  if (options.compare && previousMax > 0) {
    const cx = (i) => margin.left + slot * i + slot / 2;
    const points = rows.map((row, i) => `${cx(i)},${y(row.previous || 0)}`);
    svg.append(svgEl("path", { class: "prev-line", d: `M${points.join(" L")}`, "pointer-events": "none" }));
  }

  // a value on top of every bar, when there are few enough bars to read them
  if (options.labelAll) {
    rows.forEach((row, i) => {
      if (row.value <= 0) return;
      const label = svgEl("text", {
        class: "bar-label" + (row.value === maxValue ? " top" : ""),
        x: margin.left + slot * i + slot / 2, y: y(row.value) - 6, "text-anchor": "middle",
        "pointer-events": "none",
      });
      label.textContent = compact(Math.round(row.value));
      svg.append(label);
    });
  }

  // dashed average line (drawn over the bars, but it does not catch the mouse)
  if (options.average > 0) {
    svg.append(svgEl("line", {
      class: "avg-line",
      x1: margin.left, x2: width - margin.right, y1: y(options.average), y2: y(options.average),
      "pointer-events": "none",
    }));
  }

  // one direct label: the highest bar
  if (options.labelTop && !options.labelAll && maxValue > 0) {
    const cx = margin.left + slot * topIndex + slot / 2;
    const anchor = topIndex === 0 ? "start" : topIndex === rows.length - 1 ? "end" : "middle";
    const label = svgEl("text", { class: "value-label", x: cx, y: y(maxValue) - 6, "text-anchor": anchor });
    label.textContent = compact(maxValue);
    svg.append(label);
  }
  host.append(svg);
}

// ---------- chart: ranked horizontal bars ----------

/** rows: [{ name, value, text, tip: [bigText, smallText] }] */
function rankedBars(host, rows, withRank) {
  const biggest = Math.max(...rows.map((row) => row.value), 0) || 1;
  const list = el("ul", "hbars");
  rows.forEach((row, index) => {
    const item = el("li", "hrow" + (withRank ? "" : " norank") + (index === 0 ? " first" : ""));
    item.tabIndex = 0;
    if (withRank) item.append(el("span", "hrank", String(index + 1)));
    item.append(el("span", "hname", row.name));

    const track = el("span", "htrack");
    const fill = el("span", "hfill");
    fill.style.width = (row.value / biggest) * 100 + "%";
    track.append(fill);
    item.append(track, el("span", "hvalue", row.text));

    attachTip(item, row.tip);
    list.append(item);
  });
  host.replaceChildren(list);
}

// ---------- table view (the same numbers as the chart) ----------

function fillTable(host, headers, rows) {
  const headRow = el("tr");
  for (const header of headers) headRow.append(el("th", "", header));

  const body = el("tbody");
  for (const cells of rows) {
    const row = el("tr");
    for (const cell of cells) row.append(el("td", "", String(cell)));
    body.append(row);
  }

  const table = el("table");
  table.append(el("thead"), body);
  table.firstChild.append(headRow);
  const scroller = el("div", "scroll");
  scroller.append(table);
  host.replaceChildren(scroller);
}

// ---------- drawing each part ----------

/** Fill one comparison: "▲ 12.4%" in green or "▼ 5.0%" in red, plus the words after it. */
function renderDelta(id, now, before, withWords) {
  const box = $(id);
  const change = percentChange(now, before);
  if (change === null) {
    box.replaceChildren(withWords ? el("span", "delta-words", "Nothing to compare with yet") : "");
    return;
  }
  const rounded = Math.round(change * 10) / 10;
  const direction = rounded > 0 ? "up" : rounded < 0 ? "down" : "flat";
  const arrow = direction === "up" ? "\u25B2 " : direction === "down" ? "\u25BC " : "";
  const size = Math.abs(rounded) >= 1000 ? "999%+" : Math.abs(rounded).toFixed(1) + "%";   // e.g. the first weeks of a new cafe
  const chip = el("span", "delta " + direction, arrow + size);
  box.replaceChildren(chip);
  if (withWords) box.append(el("span", "delta-words", " " + compareLabel()));
  box.title = compareLabel() + ": " + before.toLocaleString("en-US");
}

function renderKpis() {
  const { summary, hourly, previous } = data;
  $("k-revenue").textContent = rupees(summary.revenue);
  $("k-discounts").textContent = summary.discounts > 0
    ? "After " + money(summary.discounts) + " in discounts"
    : "No discounts given";
  $("k-orders").textContent = summary.orders.toLocaleString("en-US");
  $("k-average").textContent = rupees(summary.average_order);
  $("k-items").textContent = summary.items_sold.toLocaleString("en-US");
  $("period-range").textContent = shortDate(summary.start) + " \u2013 " + shortDate(summary.end);

  renderDelta("d-revenue", summary.revenue, previous.revenue, true);
  renderDelta("d-orders", summary.orders, previous.orders, false);
  renderDelta("d-average", summary.average_order, previous.average_order, false);
  renderDelta("d-items", summary.items_sold, previous.items_sold, false);

  const busiest = hourly.reduce((best, row) => (row.orders > best.orders ? row : best), hourly[0]);
  $("k-hour").textContent = busiest.orders > 0 ? hourLabel(busiest.hour) : "-";
  $("k-hour-note").textContent = busiest.orders > 0 ? busiest.orders + " orders" : "";
}

function renderCharts() {
  if (!data) return;
  const { daily, hourly, previousDaily } = data;
  const animate = firstDraw;
  drawnWidth = $("chart-daily").clientWidth;

  const dayRows = daily.map((day, i) => {
    const before = previousDaily[i];
    const lines = [money(day.revenue), longDate(day.day) + " \u00b7 " + day.orders + " orders"];
    if (before) lines.push("Before: " + money(before.revenue) + " (" + shortDate(before.day) + ")");
    return {
      label: shortDate(day.day),
      value: day.revenue,
      previous: before ? before.revenue : 0,
      tip: lines,
    };
  });

  // hero sparkline + its caption: the best day
  sparkline($("spark"), dayRows);
  const best = daily.reduce((top, day) => (day.revenue > top.revenue ? day : top), daily[0]);
  $("spark-caption").textContent = best.revenue > 0
    ? "Best day: " + longDate(best.day) + " \u00b7 " + rupees(best.revenue)
    : "Revenue each day";

  const average = daily.reduce((sum, day) => sum + day.revenue, 0) / (daily.length || 1);
  const hasPrevious = previousDaily.some((day) => day.revenue > 0);
  // with a comparison line on the chart, the average is written, not drawn (two dashed lines confuse)
  $("daily-sub").textContent = average <= 0
    ? "No sales in this period."
    : hasPrevious ? "Daily average " + rupees(average) : "Dashed line: daily average, " + rupees(average);
  const legend = $("daily-legend");
  legend.replaceChildren(el("span", "key bar-key", "This period"));
  if (hasPrevious) legend.append(el("span", "key line-key", view.days === 1 ? "Yesterday" : "Previous " + view.days + " days"));

  columnChart($("chart-daily"), dayRows, {
    title: "Revenue by day", labelTop: true, labelAll: daily.length <= 14,
    maxBar: 48, compare: hasPrevious, average: hasPrevious ? 0 : average, animate,
  });

  // orders by hour: only the hours the cafe was busy (plus one either side), so bars are wider
  const busyHours = hourly.filter((row) => row.orders > 0).map((row) => row.hour);
  let first = busyHours.length ? Math.max(0, Math.min(...busyHours) - 1) : 0;
  let last = busyHours.length ? Math.min(23, Math.max(...busyHours) + 1) : 23;
  while (last - first < 7) {                      // always show at least 8 hours
    if (first > 0) first--;
    if (last - first < 7 && last < 23) last++;
  }
  const shownHours = hourly.filter((row) => row.hour >= first && row.hour <= last);
  const busiest = Math.max(...hourly.map((row) => row.orders));
  columnChart(
    $("chart-hourly"),
    shownHours.map((row) => ({
      label: String(row.hour).padStart(2, "0"),
      value: row.orders,
      accent: busiest === 0 ? undefined : row.orders === busiest,
      tip: [row.orders + " orders", hourLabel(row.hour) + " \u00b7 " + money(row.revenue)],
    })),
    { title: "Orders by hour", labelTop: true, maxBar: 30, animate }
  );
}

function renderTables() {
  const { daily, hourly, top, categories } = data;
  fillTable($("table-daily"), ["Day", "Orders", "Revenue"],
    daily.map((d) => [longDate(d.day), d.orders, money(d.revenue)]));
  fillTable($("table-hourly"), ["Hour", "Orders", "Revenue"],
    hourly.map((h) => [hourLabel(h.hour), h.orders, money(h.revenue)]));
  fillTable($("table-top"), ["Item", "Category", "Sold", "Revenue"],
    top.map((r) => [r.name, r.category, r.quantity_sold, money(r.revenue)]));
  fillTable($("table-categories"), ["Category", "Sold", "Revenue", "Share"],
    categories.map((r) => [r.category, r.quantity_sold, money(r.revenue), r.percent + "%"]));
}

function renderBars() {
  const { top, categories } = data;

  if (top.length === 0) {
    emptyNote($("bars-top"), "No sales in this period.");
  } else {
    rankedBars($("bars-top"), top.map((row) => ({
      name: row.name,
      value: row.quantity_sold,
      text: row.quantity_sold + " sold",
      tip: [row.quantity_sold + " sold", row.name + " \u00b7 " + money(row.revenue)],
    })), true);
  }

  if (categories.length === 0) {
    emptyNote($("bars-categories"), "No sales in this period.");
  } else {
    rankedBars($("bars-categories"), categories.map((row) => ({
      name: row.category,
      value: row.revenue,
      text: row.percent + "%",
      tip: [money(row.revenue), row.category + " \u00b7 " + row.quantity_sold + " items"],
    })), false);
  }
}

// Each payment method keeps its own colour, whatever its rank.
const PAYMENT_COLORS = { cash: "var(--series-1)", card: "var(--series-2)" };

function renderPayments() {
  const host = $("payments");
  const rows = ["cash", "card"]
    .map((method) => data.payments.find((row) => row.payment_method === method))
    .filter(Boolean);
  const total = rows.reduce((sum, row) => sum + row.revenue, 0);

  if (total === 0) {
    emptyNote(host, "No payments in this period.");
    return;
  }

  const bar = el("div", "segbar");
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", "Share of revenue by payment method");
  const list = el("ul", "pay-blocks");

  for (const row of rows) {
    const percent = Math.round((row.revenue / total) * 1000) / 10;
    const segment = el("span", "seg");
    segment.style.width = percent + "%";
    segment.style.background = PAYMENT_COLORS[row.payment_method];
    bar.append(segment);

    const item = el("li", "pay-block");
    item.style.borderTopColor = PAYMENT_COLORS[row.payment_method];
    const name = el("span", "pay-name");
    const swatch = el("span", "swatch");
    swatch.style.background = PAYMENT_COLORS[row.payment_method];
    name.append(swatch, titleCase(row.payment_method));
    item.append(
      name,
      el("span", "pay-pct", percent + "%"),
      el("span", "pay-detail", money(row.revenue) + " \u00b7 " + row.orders + " orders")
    );
    list.append(item);
  }
  host.replaceChildren(bar, list);
}

function renderLists() {
  const low = $("low-stock");
  if (data.lowStock.length === 0) {
    emptyNote(low, "Nothing is low on stock.");
  } else {
    const list = el("ul", "plain-list");
    for (const item of data.lowStock) {
      const row = el("li", "stock-row");
      const level = el("span", "stock-level");
      const fill = el("span", "stock-fill");
      fill.style.width = Math.max(0, Math.min(100, (item.stock / LOW_STOCK_LIMIT) * 100)) + "%";
      level.append(fill);
      const out = item.stock === 0;
      row.append(
        el("span", "", item.name),
        level,
        el("span", "low-badge" + (out ? " out" : ""), out ? "Out of stock" : item.stock + " left")
      );
      list.append(row);
    }
    low.replaceChildren(list);
  }

  const unsold = $("unsold");
  if (data.unsold.length === 0) {
    emptyNote(unsold, "Every item sold at least once.");
  } else {
    const list = el("ul", "tags");
    for (const name of data.unsold) list.append(el("li", "", name));
    unsold.replaceChildren(list);
  }
}

function renderAll() {
  renderKpis();
  renderCharts();
  renderTables();
  renderBars();
  renderPayments();
  renderLists();
  firstDraw = false;
}

// ---------- loading + the period buttons ----------

function renderPeriods() {
  const box = $("period");
  box.replaceChildren();
  for (const days of PERIODS) {
    const label = days === 1 ? "1 day" : days + " days";
    const chip = el("button", "chip" + (days === view.days ? " active" : ""), label);
    chip.type = "button";
    chip.setAttribute("aria-pressed", String(days === view.days));
    chip.addEventListener("click", () => {
      view.days = days;
      renderPeriods();
      loadDashboard();
    });
    box.append(chip);
  }
}

async function loadDashboard() {
  const ticket = ++loadTicket;
  dash.classList.add("loading");
  const query = "?days=" + view.days;
  try {
    const [summary, daily, hourly, top, categories, payments, unsold, lowStock] = await Promise.all([
      api("/api/analytics/summary" + query),
      api("/api/analytics/daily" + query),
      api("/api/analytics/hourly" + query),
      api("/api/analytics/top" + query + "&limit=8"),
      api("/api/analytics/categories" + query),
      api("/api/analytics/payments" + query),
      api("/api/analytics/unsold" + query),
      api("/api/menu/low-stock"),
    ]);
    if (ticket !== loadTicket) return;     // a newer request has already been sent

    // the same number of days just before this period, to compare with
    const before = "?start=" + addDays(summary.start, -view.days) + "&end=" + addDays(summary.start, -1);
    const [previous, previousDaily] = await Promise.all([
      api("/api/analytics/summary" + before),
      api("/api/analytics/daily" + before),
    ]);
    if (ticket !== loadTicket) return;
    data = { summary, daily, hourly, top, categories, payments, unsold, lowStock, previous, previousDaily };
    $("dash-error").hidden = true;
    renderAll();
  } catch (error) {
    if (ticket !== loadTicket) return;
    $("dash-error").textContent = "Could not load the dashboard: " + error.message;
    $("dash-error").hidden = false;
  } finally {
    if (ticket === loadTicket) dash.classList.remove("loading");
  }
}

async function showGreeting() {
  try {
    const user = await api("/api/auth/me");
    $("hello").textContent = greeting() + ", " + user.username;
  } catch (error) {
    $("hello").textContent = greeting();
  }
}

// The charts are drawn to fit their box. If the box gets wider or narrower
// (window resized, scrollbar appears, phone turned sideways) draw them again.
let resizeTimer = null;
new ResizeObserver(() => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if ($("chart-daily").clientWidth !== drawnWidth) renderCharts();
  }, 100);
}).observe($("chart-daily"));

renderPeriods();
showGreeting();
loadDashboard();