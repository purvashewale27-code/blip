/* Small drawing helpers. Text is always set with textContent, never as HTML. */
const NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const fmt = (n) => Number(n).toLocaleString("en-US");
const pct = (x, digits = 1) => (x * 100).toFixed(digits) + "%";

/* el("td", {class: "num"}, "5") builds an HTML element with children */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children.filter((c) => c !== null && c !== undefined).map((c) => (c instanceof Node ? c : String(c))));
  return node;
}
function svg(tag, attrs = {}, text) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}

function tip(event, value, ...lines) {
  const box = $("tooltip");
  box.replaceChildren(el("b", {}, value), ...lines.map((l) => el("div", {}, l)));
  box.hidden = false;
  const { width, height } = box.getBoundingClientRect();
  box.style.left = Math.max(8, Math.min(innerWidth - width - 8, event.clientX - width / 2)) + "px";
  box.style.top = (event.clientY - height - 18 < 8 ? event.clientY + 22 : event.clientY - height - 18) + "px";
}
const hideTip = () => { $("tooltip").hidden = true; };

/* columns: [title, (row) => cell, className] */
function table(target, columns, rows) {
  const head = el("tr", {}, ...columns.map(([title, , cls]) => el("th", { class: cls || "", scope: "col" }, title)));
  const body = rows.map((row) => el("tr", {}, ...columns.map(([, cell, cls]) => el("td", { class: cls || "" }, cell(row)))));
  target.replaceChildren(el("table", {}, el("thead", {}, head), el("tbody", {}, ...body)));
}

/* rows: {label, value, fill?}; label may be an element */
function bars(target, rows) {
  const max = Math.max(...rows.map((r) => r.value));
  const box = el("div", { class: "bars" });
  for (const r of rows) {
    const bar = el("i", { style: `width:${(r.value / max) * 82}%` + (r.fill ? `;--fill:${r.fill}` : "") });
    box.append(el("span", {}, r.label), el("div", { class: "bar" }, bar, el("b", {}, fmt(r.value))));
  }
  target.replaceChildren(box);
}

function pills(target, options, selected, onChoose) {
  const buttons = options.map(([key, label]) => {
    const b = el("button", { type: "button", "aria-pressed": key === selected }, label);
    b.onclick = () => {
      buttons.forEach((x) => x.setAttribute("aria-pressed", x === b));
      onChoose(key);
    };
    return b;
  });
  target.replaceChildren(...buttons);
}

const GAP_LABEL = "No logs recorded";
const hourMs = 3600e3;

/* Decorative version of the hourly data for the hero and the closing section */
function skyline(target, series, limit, height, normal = "#e9e9e9") {
  const t0 = Date.parse(series[0].t), n = (Date.parse(series.at(-1).t) - t0) / hourMs + 1;
  const max = Math.max(...series.map((d) => d.failed));
  const s = svg("svg", { viewBox: `0 0 ${n} ${height}`, height, preserveAspectRatio: "none", role: "img", "aria-label": "Bar chart of failed logins per hour" });
  for (const d of series) {
    const h = Math.max(1.5, (d.failed / max) * height);
    s.append(svg("rect", { x: (Date.parse(d.t) - t0) / hourMs, y: height - h, width: 0.8, height: h, fill: isAlarm(d, limit) ? "#ff5a1f" : normal }));
  }
  target.replaceChildren(s);
}
const isAlarm = (d, fixed) => d.failed > fixed || (d.limit !== null && d.failed > d.limit);

/* Main dashboard chart */
function volumeChart(target, series, fixed) {
  const W = Math.max(320, target.clientWidth), H = W < 600 ? 300 : 380;
  const m = { l: 52, r: 8, t: 26, b: 34 };
  const t0 = Date.parse(series[0].t), hours = (Date.parse(series.at(-1).t) - t0) / hourMs + 1;
  const top = Math.ceil((Math.max(...series.map((d) => d.failed), fixed) * 1.08) / 500) * 500;
  const x = (t) => m.l + (((t - t0) / hourMs) / hours) * (W - m.l - m.r);
  const y = (v) => H - m.b - (Math.min(v, top) / top) * (H - m.t - m.b);
  const s = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, height: H, tabindex: 0, role: "img", "aria-label": "Failed logins per hour with alarm limits. Use the arrow keys to read each hour." });

  const step = top > 3000 ? 1000 : 500;
  for (let v = 0; v <= top; v += step) {
    s.append(svg("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }));
    s.append(svg("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, fmt(v)));
  }
  const dayEvery = Math.max(1, Math.ceil(hours / 24 / Math.floor((W - 60) / 72)));
  const first = new Date(series[0].t); first.setHours(24, 0, 0, 0);
  for (let d = first, i = 0; d <= new Date(series.at(-1).t); d = new Date(+d + 24 * hourMs), i++) {
    if (i % dayEvery === 0 && x(+d) < W - 40) s.append(svg("text", { x: x(+d), y: H - 10 }, d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })));
  }
  // Missing logs are drawn as an empty, labelled block
  series.forEach((d, i) => {
    if (i && Date.parse(d.t) - Date.parse(series[i - 1].t) > 24 * hourMs) {
      const a = x(Date.parse(series[i - 1].t) + hourMs), b = x(Date.parse(d.t));
      s.append(svg("rect", { x: a, y: m.t, width: b - a, height: H - m.t - m.b, fill: "rgba(255,255,255,.07)" }));
      if (b - a > 108) s.append(svg("text", { x: (a + b) / 2, y: H / 2, "text-anchor": "middle" }, GAP_LABEL));
    }
  });
  const bw = Math.max(1, ((W - m.l - m.r) / hours) * 0.82);
  const marks = series.map((d) => {
    const r = svg("rect", { x: x(Date.parse(d.t)), y: y(d.failed), width: bw, height: Math.max(0.8, y(0) - y(d.failed)), fill: isAlarm(d, fixed) ? "#ff5a1f" : "#b9b9b9" });
    s.append(r); return r;
  });
  // Rolling limit: broken where it is unknown or above the top of the chart
  let path = "", pen = false;
  series.forEach((d, i) => {
    const jump = i && Date.parse(d.t) - Date.parse(series[i - 1].t) > hourMs;
    if (d.limit === null || d.limit > top) { pen = false; return; }
    path += `${pen && !jump ? "L" : "M"}${x(Date.parse(d.t)).toFixed(1)} ${y(d.limit).toFixed(1)}`; pen = true;
  });
  s.append(svg("path", { d: path, fill: "none", stroke: "#5eead4", "stroke-width": 1.5 }));
  s.append(svg("line", { x1: m.l, x2: W - m.r, y1: y(fixed), y2: y(fixed), stroke: "#ffd84d", "stroke-width": 2, "stroke-dasharray": "7 5" }));

  const cross = svg("line", { y1: m.t, y2: H - m.b, stroke: "#fff", visibility: "hidden" });
  s.append(cross);
  let current = 0;
  const show = (i, event) => {
    current = Math.max(0, Math.min(series.length - 1, i));
    const d = series[current], px = x(Date.parse(d.t)) + bw / 2;
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible");
    const box = s.getBoundingClientRect(), at = event || { clientX: box.left + (px / W) * box.width, clientY: box.top + 60 };
    tip(at, `${fmt(d.failed)} failed logins`, new Date(d.t).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }),
      `From ${d.ips} addresses`, d.limit === null ? "Rolling limit: not enough history" : d.limit > 1e5 ? "Rolling limit: above 100,000" : `Rolling limit: ${fmt(Math.round(d.limit))}`,
      isAlarm(d, fixed) ? "Alarm" : "Within limits");
  };
  s.onpointermove = (e) => {
    const box = s.getBoundingClientRect(), t = t0 + ((((e.clientX - box.left) / box.width) * W - m.l) / (W - m.l - m.r)) * hours * hourMs;
    let best = 0;
    series.forEach((d, i) => { if (Math.abs(Date.parse(d.t) - t) < Math.abs(Date.parse(series[best].t) - t)) best = i; });
    show(best, e);
  };
  s.onkeydown = (e) => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (move) { e.preventDefault(); show(current + move); }
  };
  s.onpointerleave = s.onblur = () => { hideTip(); cross.setAttribute("visibility", "hidden"); };
  target.replaceChildren(s);
}

/* Precision-recall curves: the chosen detector in colour, the others in grey */
function prChart(target, curves, chosen, point) {
  const W = Math.max(280, target.clientWidth), H = 320, m = { l: 46, r: 12, t: 12, b: 44 };
  const x = (v) => m.l + v * (W - m.l - m.r), y = (v) => H - m.b - v * (H - m.t - m.b);
  const s = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": `Precision and recall curve for ${chosen}` });
  for (const v of [0, 0.25, 0.5, 0.75, 1]) {
    s.append(svg("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }));
    s.append(svg("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, v * 100 + "%"));
    s.append(svg("text", { x: x(v), y: H - 24, "text-anchor": v === 1 ? "end" : "middle" }, v * 100 + "%"));
  }
  s.append(svg("text", { x: x(0.5), y: H - 4, "text-anchor": "middle" }, "Recall: attacks found"));
  const line = (c) => c.recall.map((r, i) => `${i ? "L" : "M"}${x(r).toFixed(1)} ${y(c.precision[i]).toFixed(1)}`).join("");
  for (const c of curves.filter((c) => c.name !== chosen)) s.append(svg("path", { d: line(c), fill: "none", stroke: "#5c5c5c", "stroke-width": 1.5 }));
  s.append(svg("path", { d: line(curves.find((c) => c.name === chosen)), fill: "none", stroke: "#a78bfa", "stroke-width": 3 }));
  const dot = svg("circle", { cx: x(point.recall), cy: y(point.precision), r: 7, fill: "#fff", stroke: "#0a0a0a", "stroke-width": 2 });
  const hit = svg("circle", { cx: x(point.recall), cy: y(point.precision), r: 24, fill: "transparent" });
  hit.onpointermove = (e) => tip(e, chosen, `Precision ${pct(point.precision)}`, `Recall ${pct(point.recall)}`);
  hit.onpointerleave = hideTip;
  s.append(dot, hit);
  target.replaceChildren(s, el("p", { class: "note" }, "Up is precision: alerts that were right. Purple is the chosen detector, grey the others, and the white dot is the limit we used."));
}
