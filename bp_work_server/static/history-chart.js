// The PC archive and the selected reconstruction use the same timeline controls.
// Both histories are oldest first. Range buttons refer to the end of the data.
import { createFilterGroup } from "./b5-ui/b5-ui.js";

const DAY = 86400000;
const number = value => value.toLocaleString("en-US");
const day = time => new Date(time).toISOString().slice(0, 10);

// A missing historical bucket is unknown, not zero. Keep a gap in that
// series instead of borrowing the current build's inventory.
function sum(a, b) {
  return a == null || b == null ? null : a + b;
}

export function matchingPoints(runs) {
  return runs.map(run => {
    const ts = run.imported_at || run.generated_at;
    const compiled = sum(run.exact, run.nonmatching);
    const missing = run.missing ?? (compiled != null && run.functions != null ? run.functions - compiled : null);
    return {
      ...run, ts, compiled, missing,
      image_functions: sum(run.functions, sum(run.sdk, run.unnamed)),
      matched_functions: sum(run.exact, run.sdk),
      compiled_with_sdk: sum(compiled, run.sdk),
    };
  });
}

// Keys identify the same toggle across both scopes. Fields and denominators
// change together, so counts, shares, hover values and ranges stay in sync.
export function matchingSeries(scope) {
  const whole = scope === "all";
  const bytes = whole ? "image_bytes" : "bytes";
  const functions = whole ? "image_functions" : "functions";
  const series = [
    { group: "Code bytes", key: "exact_bytes", color: "#6fcf57", of: bytes, bytes: true,
      field: whole ? "matched_bytes" : "exact_bytes", label: whole ? "matched bytes" : "exact bytes" },
    { group: "Code bytes", key: "bytes", field: bytes, label: "tracked bytes", color: "#b294df", bytes: true },
    { group: "Functions", key: "exact", color: "#edbd54", of: functions,
      field: whole ? "matched_functions" : "exact", label: whole ? "matched functions" : "exact functions" },
    { group: "Functions", key: "compiled", color: "#57a8e0", of: functions,
      field: whole ? "compiled_with_sdk" : "compiled", label: whole ? "compiled + SDK" : "compiled" },
    { group: "Functions", key: "nonmatching", label: "non-matching", color: "#d7742a", of: functions },
    { group: "Functions", key: "missing", label: "missing", color: "#e72530", of: functions },
  ];
  if (whole) series.push(
    { group: "Functions", key: "sdk", label: "SDK library", color: "#3ec9b0", of: functions },
    { group: "Functions", key: "unnamed", label: "unnamed", color: "#c087b8", of: functions },
  );
  series.push({ group: "Functions", key: "functions", field: functions, label: "tracked functions", color: "#d9cfc0" });
  return series;
}

export function historyWindow(points, days) {
  if (!days || !points.length) return points;
  const start = Date.parse(points.at(-1).date) - (days - 1) * DAY;
  return points.filter(p => p.time >= start);
}

function element(tag, cls, text) {
  const node = document.createElement(tag);
  node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

function swatch(color) {
  const sw = element("span", "sw");
  sw.style.background = color;
  return sw;
}

function svgNode(parent, tag, attrs, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  parent.appendChild(node);
  return node;
}

function nice(max) {
  if (max <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(max));
  return ([1, 2, 2.5, 5, 10].find(m => m * power >= max) ?? 10) * power;
}

export function seriesValue(point, sr, shares) {
  const value = point[sr.field ?? sr.key];
  if (value == null) return null;
  if (!shares) return value;
  return point[sr.of] > 0 ? 100 * value / point[sr.of] : null;
}

function nearest(xs, x) {
  let lo = 0, hi = xs.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] < x) lo = mid + 1;
    else hi = mid;
  }
  return lo && x - xs[lo - 1] < xs[lo] - x ? lo - 1 : lo;
}

export function createHistoryChart({ prefix, storageKey, series, defaults, inspector, output }) {
  const get = part => document.getElementById(prefix + part);
  const host = get("Chart"), legend = get("Legend"), picker = get("Picker");
  const range = get("Range"), mode = get("Mode");
  const earlier = get("Earlier");
  let days = 0, shares = true, on = new Set(defaults), all = [], available = [];
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (saved && range.querySelector('[data-b5-value="' + Number(saved.range) + '"]')) days = Number(saved.range);
    shares = saved?.mode !== "count";
    const keys = saved?.on?.filter(key => series.some(sr => sr.key === key));
    if (keys?.length) on = new Set(keys);
  } catch { /* Storage is optional. */ }
  createFilterGroup(range).select(String(days), { emit: false });
  createFilterGroup(mode).select(shares ? "share" : "count", { emit: false });

  function changed() {
    try {
      localStorage.setItem(storageKey, JSON.stringify({ range: days, mode: shares ? "share" : "count", on: [...on] }));
    } catch { /* Keep this tab's selection. */ }
    draw();
  }
  range.addEventListener("b5:filterchange", e => {
    days = Number(e.detail.value);
    changed();
  });
  mode.addEventListener("b5:filterchange", e => {
    shares = e.detail.value === "share";
    changed();
  });
  picker.addEventListener("click", e => {
    const button = e.target.closest("button[data-key]");
    if (!button || button.disabled) return;
    const key = button.dataset.key;
    if (on.has(key)) on.delete(key);
    else on.add(key);
    changed();
  });

  function draw() {
    const points = historyWindow(all, days);
    const selected = inspector?.dataset.stamp;
    picker.querySelectorAll("button").forEach(button => {
      const sr = available.find(item => item.key === button.dataset.key);
      button.disabled = shares && !sr.of;
      button.title = button.disabled ? "Totals are available in Counts" : "";
      const active = !button.disabled && on.has(sr.key);
      button.classList.toggle("on", active);
      button.setAttribute("aria-pressed", String(active));
    });
    const first = points[0], last = points.at(-1);
    const span = last ? (Date.parse(last.date) - Date.parse(first.date)) / DAY + 1 : 0;
    get("Count").textContent = last
      ? number(span) + (span === 1 ? " day" : " days") + " · " + first.date + " → " + last.date +
        (inspector ? " · " + number(points.length) + (points.length === 1 ? " run" : " runs") : "")
      : "No history yet";
    const visible = available.filter(sr => on.has(sr.key) && (!shares || sr.of));
    if (earlier) earlier.hidden = !first || first !== all[0] || !visible.length;
    host.replaceChildren();
    legend.replaceChildren();
    if (inspector) {
      inspector.hidden = true;
      inspector.oninput = inspector.onfocus = inspector.onblur = null;
      output.textContent = "";
    }
    if (!last || !visible.length) {
      host.appendChild(element("div", "muted-text vh-empty", !last
        ? "No measurements have been published." : "Select a series to plot."));
      return;
    }
    drawLines({ host, legend, points, series: visible, shares, inspector, output, selected, earlier });
  }

  let width = 0;
  new ResizeObserver(() => {
    if (host.clientWidth && host.clientWidth !== width && all.length) {
      width = host.clientWidth;
      draw();
    }
  }).observe(host);
  return {
    update(data, definitions = series) {
      all = data.flatMap(p => {
        const time = Date.parse(p.ts);
        return Number.isFinite(time) ? [{ ...p, time, date: day(time) }] : [];
      });
      available = definitions.filter(sr => all.some(p => p[sr.field ?? sr.key] != null));
      if (!available.some(sr => on.has(sr.key) && (!shares || sr.of))) on = new Set(defaults);
      picker.replaceChildren();
      const groups = new Map();
      for (const sr of available) {
        if (!groups.has(sr.group)) {
          const group = element("div", "evo-group");
          group.appendChild(element("span", "evo-group-name", sr.group));
          groups.set(sr.group, group);
          picker.appendChild(group);
        }
        const button = element("button", "evo-chip");
        button.type = "button";
        button.dataset.key = sr.key;
        button.append(swatch(sr.color), sr.label);
        groups.get(sr.group).appendChild(button);
      }
      width = host.clientWidth;
      draw();
    },
  };
}

function drawLines({ host, legend, points, series, shares, inspector, output, selected, earlier }) {
  const W = Math.max(220, host.clientWidth), H = W < 600 ? 210 : 280;
  const cols = series.map(sr => points.map(p => seriesValue(p, sr, shares)));
  const bytes = !shares && series.some(sr => sr.bytes);
  const dual = bytes && series.some(sr => !sr.bytes);
  const left = W < 600 ? 44 : 58, right = W - (dual ? 52 : 12), top = 14, bottom = H - 28;
  // Bytes and function counts differ by several orders of magnitude. In mixed
  // count views bytes use the left axis and functions the right one.
  function ceiling(byteAxis) {
    if (shares) return 100;
    let maximum = 0;
    cols.forEach((col, i) => {
      if (!!series[i].bytes === byteAxis) for (const v of col) if (v > maximum) maximum = v;
    });
    return nice(maximum);
  }
  const scale = ceiling(bytes), second = dual ? ceiling(false) : scale;
  const first = points[0], last = points.at(-1);
  const duration = last.time - first.time;
  const xs = points.map((p, i) => left + (right - left) * (duration
    ? (p.time - first.time) / duration : points.length === 1 ? 0.5 : i / (points.length - 1)));
  const y = (v, i) => bottom - v / (series[i].bytes ? scale : second) * (bottom - top);
  const fmt = (v, sr) => shares ? v.toFixed(inspector ? 2 : 1) + "%" : number(v) + (sr.bytes ? " B" : "");
  const svg = svgNode(host, "svg", { viewBox: "0 0 " + W + " " + H, height: H, role: "img",
    "aria-label": series.map(sr => sr.label).join(", ") + " from " + first.date + " to " + last.date });
  const axis = (x, y, label, align) => svgNode(svg, "text", { x, y, class: "evo-axis", "text-anchor": align }, label);
  const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 });
  for (let i = 0; i <= 4; i++) {
    const yy = bottom - (bottom - top) * i / 4;
    svgNode(svg, "line", { class: "evo-grid", x1: left, x2: right, y1: yy, y2: yy });
    const tick = scale * i / 4;
    axis(left - 6, yy + 3, shares ? tick + "%" : bytes ? compact.format(tick) + "B" : number(tick), "end");
    if (dual) axis(right + 6, yy + 3, compact.format(second * i / 4), "start");
  }
  const interval = duration <= 10 * DAY ? 1 : duration <= 65 * DAY ? 7 : 0;
  let previous = first.date.slice(0, 7), lastTick = left;
  for (const [i, p] of points.entries()) {
    const block = interval ? Math.floor((Date.parse(p.date) - Date.parse(first.date)) / DAY / interval) : p.date.slice(0, 7);
    if (block === previous) continue;
    previous = block;
    if (xs[i] - lastTick < 55 || xs[i] < left + 85 || xs[i] > right - 85 || p.date === last.date) continue;
    lastTick = xs[i];
    svgNode(svg, "line", { class: "evo-grid evo-month", x1: xs[i], x2: xs[i], y1: top, y2: bottom });
    const stamp = new Date(p.time).toLocaleDateString("en-US", { timeZone: "UTC", month: "short", day: interval ? "numeric" : undefined });
    axis(xs[i], H - 8, stamp, "middle");
  }
  axis(left, H - 8, first.date, "start");
  if (last.date !== first.date) axis(right, H - 8, last.date, "end");
  if (earlier && !earlier.hidden) {
    earlier.style.marginLeft = left + "px";
    svgNode(svg, "line", { x1: left, x2: left, y1: top, y2: bottom,
      stroke: "var(--gold)", "stroke-dasharray": "2 4", opacity: .48 });
    svgNode(svg, "circle", { cx: left, cy: bottom, r: 3, fill: "var(--gold)" });
  }

  const lines = series.map((sr, i) => {
    const group = svgNode(svg, "g", { class: "evo-series" });
    let d = "", pen = false;
    cols[i].forEach((v, j) => {
      if (v == null) { pen = false; return; }
      const xx = xs[j].toFixed(2), yy = y(v, i).toFixed(2);
      if (!pen && cols[i][j + 1] == null) svgNode(group, "circle", { cx: xx, cy: yy, r: 3, fill: sr.color });
      d += (pen ? "L" : "M") + xx + "," + yy;
      pen = true;
    });
    svgNode(group, "path", { class: "evo-line", d, stroke: sr.color, "data-key": sr.key });
    return group;
  });
  if (dual) legend.appendChild(element("span", "evo-axis-key", "Left · bytes   /   Right · functions"));
  series.forEach((sr, i) => {
    const col = cols[i].filter(v => v != null);
    const item = element("span", "evo-legend-item");
    const text = col.length ? fmt(col[0], sr) + (col.length > 1 ? " → " + fmt(col.at(-1), sr) : "") : "—";
    item.append(swatch(sr.color), sr.label + " ", element("span", "evo-legend-values", text));
    item.onmouseenter = () => lines.forEach((line, j) => line.style.opacity = i === j ? 1 : .16);
    item.onmouseleave = () => lines.forEach(line => line.style.opacity = 1);
    legend.appendChild(item);
  });

  const overlay = svgNode(svg, "g", { visibility: "hidden" });
  const cross = svgNode(overlay, "line", { class: "evo-cross", y1: top, y2: bottom });
  const dots = series.map(sr => svgNode(overlay, "circle", { r: 3.2, fill: sr.color, class: "evo-mark" }));
  const tip = element("div", "evo-tip");
  tip.hidden = true;
  host.appendChild(tip);
  function show(index, tooltip = true) {
    const point = points[index], xx = xs[index];
    const stamp = point.date + (inspector ? " " + new Date(point.time).toISOString().slice(11, 19) + " UTC" : "");
    const hash = point.commit ? " · " + String(point.commit).slice(0, 8) : "";
    const head = element("div", "evo-tip-head", stamp);
    head.appendChild(element("span", "evo-tip-commit", hash));
    tip.replaceChildren(head);
    overlay.setAttribute("visibility", tooltip ? "visible" : "hidden");
    cross.setAttribute("x1", xx);
    cross.setAttribute("x2", xx);
    const labels = [];
    series.forEach((sr, i) => {
      const v = cols[i][index];
      dots[i].style.display = v == null ? "none" : "";
      if (v == null) return;
      dots[i].setAttribute("cx", xx);
      dots[i].setAttribute("cy", y(v, i));
      const row = element("div", "evo-tip-row"), name = element("span", "evo-tip-label");
      const label = inspector ? sr.label : sr.group + " · " + sr.label;
      name.append(swatch(sr.color), label);
      labels.push(label + " " + fmt(v, sr));
      row.append(name, element("span", "evo-tip-value", fmt(v, sr)));
      tip.appendChild(row);
    });
    if (inspector) {
      inspector.value = String(index);
      inspector.dataset.stamp = index === points.length - 1 ? "" : point.ts;
      inspector.setAttribute("aria-valuetext", [stamp + hash, ...labels].join(", "));
      output.textContent = stamp + hash;
    }
    tip.hidden = !tooltip;
    if (tooltip) {
      const width = tip.offsetWidth;
      tip.style.left = Math.max(0, Math.min(W - width, xx + width + 12 > W ? xx - width - 12 : xx + 12)) + "px";
      tip.style.top = top + "px";
    }
  }
  function hide() {
    overlay.setAttribute("visibility", "hidden");
    tip.hidden = true;
  }
  const inspect = e => {
    const rect = svg.getBoundingClientRect();
    show(nearest(xs, (e.clientX - rect.left) / rect.width * W));
  };
  svg.onpointerdown = svg.onpointermove = inspect;
  svg.onpointerleave = e => { if (e.pointerType === "mouse") hide(); };
  if (inspector) {
    inspector.hidden = points.length < 2;
    inspector.max = String(points.length - 1);
    inspector.oninput = inspector.onfocus = () => show(Number(inspector.value));
    inspector.onblur = hide;
    const previousIndex = selected ? points.findIndex(p => p.ts === selected) : -1;
    show(previousIndex < 0 ? points.length - 1 : previousIndex, false);
  }
}
