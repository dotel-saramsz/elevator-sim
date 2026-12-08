// Draws report/charts.html from window.SWEEP (written by `python -m elevator_sim.sweep`). Display only: no stats here.

const S = window.SWEEP;

// Each algorithm keeps one color (fixed categorical order) and one line style on every chart.
const ALGO = {
  round_robin:        { name: "Round robin",        color: "#257de0", dash: [6, 4] },
  nearest_car:        { name: "Nearest car",        color: "#f47230", dash: [] },
  shortest_eta:       { name: "Shortest ETA",       color: "#00b894", dash: [2, 3] },
  shortest_etd:       { name: "Shortest ETD",       color: "#f2a600", dash: [9, 3, 2, 3] },
  least_overall_time: { name: "Least overall time", color: "#ee7fac", dash: [], width: 3 },
};
const PATTERN = { uniform: "Uniform", up_peak: "Up-peak (morning)", down_peak: "Down-peak (evening)" };
const LEVEL = { light: "Light", medium: "Medium", heavy: "Heavy" };
const INK = "#1a1a1a", INK2 = "#666", GRID = "#efefec", AXIS = "#c9c9c4";

const algos = S.dispatchers;
const levels = Object.keys(S.intensity);
const fmt = v => (Math.round(v * 10) / 10).toFixed(1);
const main = (p, l, d) => S.conditions.find(c => c.sweep === "main" && c.pattern === p && c.intensity === l && c.dispatcher === d);
const knob = (p, w) => S.conditions.find(c => c.sweep === "fairness" && c.pattern === p && c.fairness === w);
const step = max => (max > 50 ? 20 : 10);
const niceMax = xs => {                                                   // one y-axis for all of a chart's tabs
  const top = Math.max(...xs) * 1.08;
  return Math.ceil(top / step(top)) * step(top);
};

Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.font.size = 12;
Chart.defaults.color = INK2;
Chart.defaults.animation = false;
Chart.defaults.maintainAspectRatio = false;
Chart.defaults.plugins.legend.display = false;

// ---- small DOM helpers (names go in with textContent) -------------------------------------------------------------
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function key(kind, color, dash = [], width = 20) {
  if (kind === "line") {                  // a real dashed stroke, so each line style reads the same as on the chart
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", width); svg.setAttribute("height", 6);
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    Object.entries({ x1: 1, y1: 3, x2: width - 1, y2: 3, stroke: color, "stroke-width": 2.5,
                     "stroke-dasharray": dash.join(" ") }).forEach(([k, v]) => line.setAttribute(k, v));
    svg.append(line);
    return svg;
  }
  const k = el("i", `key-${kind}`);
  k.style.background = color;
  return k;
}

function legend(id, kind, items) {
  const box = document.getElementById(id);
  box.replaceChildren(...items.map(it => {
    const s = el("span");
    s.append(key(kind, it.color, it.dash), document.createTextNode(it.name));
    return s;
  }));
}
const algoItems = algos.map(d => ALGO[d]);

// ---- tooltip: one HTML card, value first then name -----------------------------------------------------------------
// build(dataPoints) returns { title, rows: [{ color?, dash?, value, label }], note? }
function tooltip(build) {
  return ({ chart, tooltip: t }) => {
    const plot = chart.canvas.parentNode;
    let tip = plot.querySelector(".tip");
    if (!tip) { tip = el("div", "tip"); plot.append(tip); }
    if (t.opacity === 0 || !t.dataPoints?.length) { tip.style.opacity = 0; return; }

    const { title, rows, note } = build(t.dataPoints);
    tip.replaceChildren(el("div", "tip-title", title), ...rows.map(r => {
      const row = el("div", "tip-row");
      row.append(r.color ? key("line", r.color, r.dash, 14) : el("i"), el("b", "", r.value), el("span", "", r.label));
      return row;
    }));
    if (note) tip.append(el("div", "tip-note", note));

    // Sit beside the hovered marks (the whole bar group, for grouped bars), never on top of them.
    const els = t.dataPoints.map(p => p.element);
    const left = Math.min(...els.map(e => e.x - (e.width ?? 0) / 2));
    const right = Math.max(...els.map(e => e.x + (e.width ?? 0) / 2));
    const w = tip.offsetWidth, h = tip.offsetHeight, gap = 14;
    let x = right + gap;
    if (x + w > plot.clientWidth) x = left - gap - w;
    const y = Math.min(Math.max(t.caretY - h / 2, 0), plot.clientHeight - h);
    tip.style.left = `${Math.max(x, 0)}px`;
    tip.style.top = `${y}px`;
    tip.style.opacity = 1;
  };
}
const tipOpts = (build, interaction) => ({
  interaction,
  plugins: { tooltip: { enabled: false, external: tooltip(build) } },
});
const byValue = rows => rows.sort((a, b) => a.sort - b.sort);    // best (lowest wait) first

// Vertical hairline at the hovered x, for line charts.
const crosshair = {
  id: "crosshair",
  afterDatasetsDraw(chart) {
    const a = chart.tooltip?.getActiveElements?.() ?? [];
    if (!a.length) return;
    const { ctx, chartArea: { top, bottom } } = chart, x = a[0].element.x;
    ctx.save();
    ctx.strokeStyle = AXIS; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
    ctx.restore();
  },
};

// Names written next to scatter dots: try right, left, above, below, and keep the first spot that hits no other
// label and no dot, so every name stays beside its own dot.
const dotLabels = {
  id: "dotLabels",
  afterDatasetsDraw(chart) {
    const { ctx, chartArea: area } = chart;
    ctx.save();
    ctx.font = `12px ${Chart.defaults.font.family}`;
    const dots = chart.data.datasets.map((ds, i) => ({ ...chart.getDatasetMeta(i).data[0].getProps(["x", "y"]),
                                                     name: ds.label }));
    const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
    const dotBoxes = dots.map(d => ({ x: d.x - 10, y: d.y - 10, w: 20, h: 20 }));
    const placed = [];
    for (const d of dots) {
      const w = ctx.measureText(d.name).width, h = 14, r = 13;
      const spots = [
        { x: d.x + r, y: d.y - h / 2 }, { x: d.x - r - w, y: d.y - h / 2 },
        { x: d.x - w / 2, y: d.y - r - h }, { x: d.x - w / 2, y: d.y + r },
        { x: d.x + r, y: d.y - r - h + 4 }, { x: d.x + r, y: d.y + r - 4 },
      ].map(s => ({ ...s, w, h }));
      const inside = s => s.x >= area.left && s.x + s.w <= area.right && s.y >= area.top && s.y + s.h <= area.bottom;
      const free = s => inside(s) && !placed.some(o => hit(s, o)) && !dotBoxes.some(o => hit(s, o));
      const spot = spots.find(free) ?? spots.find(inside) ?? spots[0];
      placed.push(spot);
      ctx.fillStyle = INK; ctx.textBaseline = "top"; ctx.textAlign = "left";
      ctx.fillText(d.name, spot.x, spot.y + 1);
    }
    ctx.restore();
  },
};

// ---- axes ----------------------------------------------------------------------------------------------------------
const yAxis = (title, max) => ({
  min: 0, max, border: { display: false }, grid: { color: GRID }, ticks: { padding: 6, stepSize: step(max) },
  title: { display: true, text: title, color: INK2 },
});
const xCat = title => ({
  border: { color: AXIS }, grid: { display: false }, ticks: { color: INK, padding: 6 },
  title: { display: !!title, text: title, color: INK2 },
});

// ---- tabs: attached to the card, one chart per tab ------------------------------------------------------------------
function tabbed(id, options, label, initial, config) {
  const strip = document.getElementById(`${id}-tabs`);
  let chart;
  const show = opt => {
    strip.querySelectorAll(".tab").forEach(b => b.classList.toggle("on", b.dataset.opt === opt));
    chart?.destroy();
    chart = new Chart(document.getElementById(id), config(opt));
  };
  strip.replaceChildren(...options.map(o => {
    const b = el("button", "tab", label(o));
    b.dataset.opt = o;
    b.onclick = () => show(o);
    return b;
  }));
  show(initial);
}

// ---- experiment setup: four tiles ------------------------------------------------------------------
const b = S.building;
function tile(label, value, sub, extra) {
  const t = el("div", "tile");
  t.append(el("div", "tile-label", label));
  if (value) t.append(el("div", "tile-value", value));
  if (extra) t.append(extra);
  if (sub) t.append(el("div", "tile-sub", sub));
  return t;
}
const flows = el("div", "flows");
for (const [name, trip] of [["Uniform", "any floor → any floor"], ["Up-peak", "lobby → up (85%)"],
                            ["Down-peak", "down → lobby (85%)"]]) flows.append(el("b", "", name), el("span", "", trip));
document.getElementById("setup").replaceChildren(
  tile("Building", `${b.floors} floors · ${b.cars} cars`, `${b.capacity} people per car`),
  tile("Traffic patterns", null, null, flows),
  tile("Traffic intensity", null, null, (() => {
    const chips = el("div", "chips");
    chips.append(...levels.map(l => el("span", "chip", LEVEL[l])));
    return chips;
  })()),
  tile("Runs", `${S.seeds} per setting`, "same riders for all"),
);

const allMain = S.conditions.filter(c => c.sweep === "main");
const waitMax = niceMax(allMain.map(c => c.wait_avg));

// ---- 1. which algorithm is best: bars by pattern, tab = intensity ----------------------------------------------------
legend("best-legend", "box", algoItems);
tabbed("best", levels, l => LEVEL[l], "heavy", level => ({
  type: "bar",
  data: {
    labels: S.patterns.map(p => PATTERN[p]),
    datasets: algos.map(d => ({
      label: ALGO[d].name, backgroundColor: ALGO[d].color, hoverBackgroundColor: ALGO[d].color,
      borderRadius: 4, borderSkipped: "start", maxBarThickness: 24, barPercentage: 0.88, categoryPercentage: 0.7,
      data: S.patterns.map(p => main(p, level, d).wait_avg),
    })),
  },
  options: {
    scales: { x: xCat(), y: yAxis("Average wait (ticks)", waitMax) },
    ...tipOpts(pts => ({
      title: `${pts[0].label} · ${LEVEL[level].toLowerCase()} traffic`,
      rows: byValue(pts.map(p => ({ color: ALGO[algos[p.datasetIndex]].color, value: fmt(p.raw),
                                    label: ALGO[algos[p.datasetIndex]].name, sort: p.raw }))),
      note: "average wait in ticks",
    }), { mode: "index", axis: "x", intersect: false }),
  },
}));

// ---- 2. traffic grows: lines over intensity, tab = pattern ------------------------------------------------------------
legend("growth-legend", "line", algoItems);
tabbed("growth", S.patterns, p => PATTERN[p], "uniform", pattern => ({
  type: "line",
  data: {
    labels: levels.map(l => `${LEVEL[l]} (${S.intensity[l]}/tick)`),
    datasets: algos.map(d => ({
      label: ALGO[d].name, borderColor: ALGO[d].color, backgroundColor: ALGO[d].color, borderDash: ALGO[d].dash,
      borderWidth: ALGO[d].width ?? 2, borderCapStyle: "round", borderJoinStyle: "round",
      pointRadius: 4, pointHoverRadius: 6, pointBorderColor: "#fff", pointBorderWidth: 2,
      data: levels.map(l => main(pattern, l, d).wait_avg),
    })),
  },
  options: {
    layout: { padding: { left: 8, right: 24 } },
    scales: { x: xCat("Traffic intensity"), y: yAxis("Average wait (ticks)", waitMax) },
    ...tipOpts(pts => ({
      title: `${PATTERN[pattern]} · ${pts[0].label}`,
      rows: byValue(pts.map(p => ({ color: ALGO[algos[p.datasetIndex]].color, dash: ALGO[algos[p.datasetIndex]].dash,
                                    value: fmt(p.raw), label: ALGO[algos[p.datasetIndex]].name, sort: p.raw }))),
      note: "average wait in ticks",
    }), { mode: "index", axis: "x", intersect: false }),
  },
  plugins: [crosshair],
}));

// ---- 3. fast vs fair: avg vs p95 at heavy traffic, tab = pattern ------------------------------------------------------
const heavy = allMain.filter(c => c.intensity === "heavy");
const ffX = niceMax(heavy.map(c => c.wait_avg)), ffY = niceMax(heavy.map(c => c.wait_p95));
legend("fastfair-legend", "dot", algoItems);
tabbed("fastfair", S.patterns, p => PATTERN[p], "uniform", pattern => ({
  type: "scatter",
  data: {
    datasets: algos.map(d => {
      const c = main(pattern, "heavy", d);
      return { label: ALGO[d].name, backgroundColor: ALGO[d].color, borderColor: "#fff", borderWidth: 2,
               pointRadius: 8, pointHoverRadius: 10, pointHitRadius: 14, data: [{ x: c.wait_avg, y: c.wait_p95 }] };
    }),
  },
  options: {
    layout: { padding: { top: 8, right: 12 } },
    scales: {
      x: { ...yAxis("Average wait (ticks)", ffX), border: { color: AXIS } },
      y: yAxis("p95 wait (ticks)", ffY),
    },
    ...tipOpts(pts => {
      const d = algos[pts[0].datasetIndex], v = pts[0].raw;
      return { title: `${ALGO[d].name} · ${PATTERN[pattern].toLowerCase()}, heavy`,
               rows: [{ color: ALGO[d].color, value: fmt(v.x), label: "average wait" },
                      { color: ALGO[d].color, value: fmt(v.y), label: "p95 wait (95% wait less)" }] };
    }, { mode: "nearest", intersect: true }),
  },
  plugins: [dotLabels],
}));

// ---- 4. fairness knob: avg and worst wait over w, tab = pattern -------------------------------------------------------
const KNOB = [
  { field: "wait_avg", name: "Average wait", color: ALGO.least_overall_time.color, dash: [] },
  { field: "wait_max", name: "Worst wait in a run", color: "#6a4ce2", dash: [6, 4] },
];
const knobMax = niceMax(S.conditions.filter(c => c.sweep === "fairness").map(c => c.wait_max));
legend("knob-legend", "line", KNOB);
tabbed("knob", S.patterns, p => PATTERN[p], "uniform", pattern => ({
  type: "line",
  data: {
    labels: S.fairness_w.map(String),
    datasets: KNOB.map(k => ({
      label: k.name, borderColor: k.color, backgroundColor: k.color, borderDash: k.dash, borderWidth: 2.5,
      pointRadius: 4, pointHoverRadius: 6, pointBorderColor: "#fff", pointBorderWidth: 2,
      data: S.fairness_w.map(w => knob(pattern, w)[k.field]),
    })),
  },
  options: {
    layout: { padding: { left: 8, right: 24 } },
    scales: { x: xCat("Fairness weight w (0 = plain least overall time)"), y: yAxis("Wait (ticks)", knobMax) },
    ...tipOpts(pts => ({
      title: `Least overall time, w = ${pts[0].label} · ${PATTERN[pattern].toLowerCase()}`,
      rows: pts.map(p => ({ color: KNOB[p.datasetIndex].color, dash: KNOB[p.datasetIndex].dash,
                            value: fmt(p.raw), label: KNOB[p.datasetIndex].name.toLowerCase() })),
    }), { mode: "index", axis: "x", intersect: false }),
  },
  plugins: [crosshair],
}));

// ---- 5. wait spread: box plots by pattern, tab = intensity ------------------------------------------------------------
const spreadMax = niceMax(allMain.map(c => c.box.p95));
legend("spread-legend", "box", algoItems);
tabbed("spread", levels, l => LEVEL[l], "heavy", level => ({
  type: "boxplot",
  data: {
    labels: S.patterns.map(p => PATTERN[p]),
    datasets: algos.map(d => ({
      label: ALGO[d].name, backgroundColor: ALGO[d].color + "40", hoverBackgroundColor: ALGO[d].color + "70",
      borderColor: ALGO[d].color, borderWidth: 1.5, medianColor: ALGO[d].color,
      meanBackgroundColor: ALGO[d].color, meanBorderColor: "#fff", meanBorderWidth: 1.5, meanRadius: 4,
      outlierRadius: 0, itemRadius: 0, maxBarThickness: 24, barPercentage: 0.88, categoryPercentage: 0.7,
      data: S.patterns.map(p => {
        const x = main(p, level, d).box;                   // whiskers at p5 / p95, as the subtitle says
        return { min: x.p5, q1: x.q1, median: x.median, q3: x.q3, max: x.p95, mean: x.mean, outliers: [] };
      }),
    })),
  },
  options: {
    scales: { x: xCat(), y: yAxis("Wait (ticks)", spreadMax) },
    ...tipOpts(pts => {
      const d = algos[pts[0].datasetIndex], v = pts[0].raw, c = ALGO[d].color;
      return { title: `${ALGO[d].name} · ${pts[0].label.toLowerCase()}, ${level}`,
               rows: [{ color: c, value: String(v.median), label: "median" },
                      { color: c, value: fmt(v.mean), label: "average" },
                      { color: c, value: `${v.q1}–${v.q3}`, label: "middle half" },
                      { color: c, value: `${v.min}–${v.max}`, label: "5th to 95th percentile" }],
               note: "wait in ticks" };
    }, { mode: "nearest", axis: "xy", intersect: false }),
  },
}));
