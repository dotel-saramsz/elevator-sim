// The page: a setup form that POSTs to /api/simulate, and a player over the returned trace.
// The server runs the whole simulation up front; playing, pausing, stepping and scrubbing only change `state.idx`.

const $ = (id) => document.getElementById(id);

const state = {
  trace: null,
  idx: 0,
  timer: null,
  speed: 4,            // ticks per second
  selectedId: null,
  passFilter: "all",
  passQuery: "",
  rows: [],
};

const view = new BuildingView($("building"), $("building-wrap"));

// ---------- setup form ----------

async function init() {
  const [opts, scenarios] = await Promise.all([
    fetch("/api/options").then(r => r.json()),
    fetch("/api/scenarios").then(r => r.json()),
  ]);
  fillSelect($("dispatcher"), opts.dispatchers, opts.defaults.dispatcher, $("dispatcher-desc"));
  fillSelect($("capacity-check"), opts.capacity_checks, opts.defaults.capacity_check, $("capacity-desc"));
  fillSelect($("controller"), opts.controllers, opts.defaults.controller, null);

  for (const s of scenarios) {
    const o = document.createElement("option");
    o.value = s.text;
    o.textContent = s.name.replace(/_/g, " ");
    $("scenario").appendChild(o);
  }
  $("scenario").addEventListener("change", (e) => {
    if (!e.target.value) return;
    $("requests").value = e.target.value;
    $("floors").value = "";              // let the server use the highest floor in the file
    e.target.selectedIndex = 0;
    updateReqCount();
  });

  $("random").addEventListener("click", loadRandom);
  $("run").addEventListener("click", runSimulation);
  $("requests").addEventListener("input", updateReqCount);

  $("floors").value = 10;
  await loadRandom();
  await runSimulation();
}

function fillSelect(select, items, selected, descEl) {
  for (const it of items) {
    const o = document.createElement("option");
    o.value = it.name;
    o.textContent = it.name.replace(/_/g, " ");
    o.dataset.desc = it.description;
    select.appendChild(o);
  }
  select.value = selected;
  if (descEl) {
    const show = () => { descEl.textContent = select.selectedOptions[0]?.dataset.desc || ""; };
    select.addEventListener("change", show);
    show();
  }
}

function updateReqCount() {
  const n = $("requests").value.split("\n")
    .filter(l => l.trim() && !l.trim().startsWith("#") && !/^\s*time\b/i.test(l)).length;
  $("req-count").textContent = `${n} request${n === 1 ? "" : "s"}`;
}

async function loadRandom() {
  const floors = parseInt($("floors").value, 10) || 10;
  const body = { n: num("rand-n", 30), floors, horizon: num("rand-horizon", 60), seed: num("rand-seed", 0) };
  const res = await fetch("/api/random", { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) return showError(formatError(data.detail));
  $("requests").value = data.text;
  updateReqCount();
}

function num(id, fallback) {
  const v = parseInt($(id).value, 10);
  return Number.isFinite(v) ? v : fallback;
}

async function runSimulation() {
  showError("");
  const floors = parseInt($("floors").value, 10);
  const body = {
    config: {
      n_floors: Number.isFinite(floors) ? floors : null,
      n_cars: num("cars", 1),
      capacity: num("capacity", 8),
      stop_ticks: num("stop-ticks", 1),
      start_floor: num("start-floor", 1),
    },
    dispatcher: $("dispatcher").value,
    capacity_check: $("capacity-check").value,
    controller: $("controller").value,
    requests: $("requests").value,
  };
  $("run").disabled = true;
  $("run").textContent = "Running…";
  try {
    const res = await fetch("/api/simulate", { method: "POST", headers: { "Content-Type": "application/json" },
                                               body: JSON.stringify(body) });
    const data = await res.json();
    if (!res.ok) return showError(formatError(data.detail));
    loadTrace(data);
  } catch (e) {
    showError(String(e));
  } finally {
    $("run").disabled = false;
    $("run").textContent = "Run simulation";
  }
}

function formatError(detail) {
  if (Array.isArray(detail)) return detail.map(d => `${d.loc.slice(1).join(".")}: ${d.msg}`).join("\n");
  return detail;
}

function showError(msg) { $("error").textContent = msg || ""; }

// ---------- trace ----------

function loadTrace(trace) {
  pause();
  state.trace = trace;
  state.idx = 0;
  state.selectedId = null;
  $("scrub").max = trace.ticks.length - 1;
  $("tick-max").textContent = trace.ticks[trace.ticks.length - 1].t;
  renderChips(trace);
  view.setup(trace);
  buildSpark(trace);
  renderSummary(trace.summary, trace.run_dir);
  buildPassengerTable();
  render(false);
}

function renderChips(trace) {
  const r = trace.summary.run, s = trace.summary;
  const chip = (k, v, cls = "") => `<span class="chip ${cls}">${k}<b>${v}</b></span>`;
  $("run-chips").innerHTML = [
    chip("", pretty(r.dispatcher), "algo"),
    chip("check", pretty(r.capacity_check)),
    chip("", `${r.n_floors} floors · ${r.n_cars} car${r.n_cars > 1 ? "s" : ""} · cap ${r.capacity}`),
    chip("delivered", `${s.delivered}/${s.passengers}`),
    s.wait ? chip("avg wait", s.wait.avg.toFixed(1)) : "",
    s.overflowed ? chip("overflowed", s.overflowed) : "",
  ].join("");
}

const pretty = (name) => String(name).replace(/_/g, " ");

// Waiting count per tick, from a difference array: +1 when someone requests, -1 when they board.
function buildSpark(trace) {
  const n = trace.ticks.length, t0 = trace.ticks[0].t;
  const diff = new Array(n + 1).fill(0);
  for (const p of trace.passengers) {
    const a = Math.max(0, p.request_time - t0);
    if (a >= n) continue;
    diff[a] += 1;
    if (p.board_time !== null) diff[Math.min(n, Math.max(0, p.board_time - t0))] -= 1;
  }
  const waiting = [];
  let run = 0;
  for (let i = 0; i < n; i++) { run += diff[i]; waiting.push(run); }
  const peak = Math.max(1, ...waiting);
  const W = Math.max(1, n - 1), H = 100;
  const pts = waiting.map((w, i) => `${i},${(H - (w / peak) * (H - 6)).toFixed(2)}`);
  const svg = $("spark");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = `<rect class="played" x="0" y="0" width="0" height="${H}"></rect>` +
    `<path class="area" d="M0,${H} L${pts.join(" L")} L${W},${H} Z"></path>` +
    `<path class="line" d="M${pts.join(" L")}"></path>`;
  svg.querySelector("title")?.remove();
  $("scrub").title = `Waiting passengers over time (peak ${peak})`;
  state.sparkPlayed = svg.querySelector(".played");
}

// ---------- render one tick ----------

function render(animate) {
  if (!state.trace) return;
  $("building").classList.toggle("no-anim", !animate);
  const frame = state.trace.ticks[state.idx];
  $("scrub").value = state.idx;
  $("tick-now").textContent = frame.t;
  if (state.sparkPlayed) state.sparkPlayed.setAttribute("width", state.idx);
  view.draw(state.idx, state.selectedId);
  renderCars(frame);
  renderEvents(frame);
  updatePassengerRows(frame.t);
}

function renderCars(frame) {
  const cap = state.trace.summary.run.capacity;
  const arrow = { UP: "▲ up", DOWN: "▼ down", IDLE: "idle" };
  $("cars-list").innerHTML = frame.cars.map(c => {
    const color = carColor(c.car_id);
    const pct = Math.min(100, (c.load / cap) * 100);
    return `
    <div class="car-card">
      <div class="car-tag" style="background:${color}">${c.car}</div>
      <div class="car-meta">
        <div class="car-line"><span class="floor">floor ${c.floor}</span><span class="dir">${arrow[c.direction] || ""}</span>
          <span class="badge ${c.action}">${c.action}</span></div>
        <div class="loadbar"><div style="width:${pct}%;background:${color}"></div></div>
      </div>
      <div class="car-load">${c.load}/${cap}</div>
    </div>`;
  }).join("");
}

function renderEvents(frame) {
  const ul = $("events");
  const shown = frame.events;
  if (!shown.length) { ul.innerHTML = `<li class="none">Nothing happened this tick.</li>`; return; }
  const verb = { ASSIGN: "assigned to", BOARD: "boarded", ALIGHT: "got off", CAR_FULL: "no room on", PASS: "passed by" };
  ul.innerHTML = shown.map(e => `
    <li class="ev-${e.kind}"><span class="ev-kind">${e.kind.replace("_", " ")}</span>
      <span class="ev-text"><b>${escapeHtml(e.passenger_id)}</b> ${verb[e.kind] || ""} <b>${e.car}</b> at floor ${e.floor}
      ${e.detail ? `<span class="ev-detail">${escapeHtml(e.detail)}</span>` : ""}</span></li>`).join("");
}

function renderSummary(s, runDir) {
  const f1 = (x) => (Number.isInteger(x) ? x : x.toFixed(1));
  const row = (label, st, cls = "") => st
    ? `<tr class="${cls}"><td>${label}</td><td class="num">${f1(st.min)}</td><td class="num">${st.avg.toFixed(1)}</td>` +
      `<td class="num">${f1(st.p95)}</td><td class="num">${f1(st.max)}</td></tr>`
    : `<tr class="${cls}"><td>${label}</td><td class="num" colspan="4">–</td></tr>`;
  const card = (k, v, unit = "", cls = "") =>
    `<div class="stat-card ${cls}"><div class="k">${k}</div><div class="v">${v}${unit ? `<small>${unit}</small>` : ""}</div></div>`;
  $("summary").innerHTML = `
    <div class="stat-cards">
      ${card("Delivered", `${s.delivered}<small>/ ${s.passengers}</small>`)}
      ${card("Ticks simulated", s.ticks)}
      ${card("Avg wait", s.wait ? s.wait.avg.toFixed(1) : "–", "ticks")}
      ${card("Overflowed", s.overflowed, "", s.overflowed ? "alert" : "")}
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>ticks</th><th class="num">min</th><th class="num">avg</th><th class="num">p95</th><th class="num">max</th></tr></thead>
        <tbody>${row("Wait", s.wait)}${row("Total", s.total)}${row("Ideal total", s.ideal_total, "ideal")}</tbody>
      </table>
    </div>
    <p class="note">Ideal total: a private car already waiting at the passenger's floor (ideal wait is 0).
      Overflowed: requested when every car was already fully booked.</p>
    ${s.observations.length ? `<h3>Observations</h3><ul class="obs">${s.observations.map(o => `<li>${escapeHtml(o)}</li>`).join("")}</ul>` : ""}
    ${runDir ? `<div class="path">Logs: ${escapeHtml(runDir)}/</div>` : ""}`;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// ---------- passengers tab ----------

function buildPassengerTable() {
  const tbody = $("pass-table").querySelector("tbody");
  const dash = (x) => (x === null || x === undefined ? "–" : x);
  tbody.innerHTML = state.trace.passengers.map(p => `
    <tr data-pid="${escapeHtml(p.id)}" title="${p.car}, board t=${dash(p.board_time)}, off t=${dash(p.alight_time)}, ideal total ${p.ideal_total}">
      <td>${escapeHtml(p.id)}</td>
      <td title="${p.car}"><span class="dot" style="background:${carColor(p.car_id)}"></span>${p.source}→${p.dest}${p.overflowed ? " ⚠" : ""}</td>
      <td class="num">${p.request_time}</td><td class="num">${dash(p.wait)}</td><td class="num">${dash(p.total)}</td>
      <td class="st"></td>
    </tr>`).join("");
  state.rows = [...tbody.querySelectorAll("tr")];
}

function updatePassengerRows(t) {
  const q = state.passQuery.toLowerCase();
  state.trace.passengers.forEach((p, i) => {
    const s = passengerState(p, t);
    const row = state.rows[i], cell = row.lastElementChild;
    cell.textContent = s === "NOT-YET" ? "not yet" : s.toLowerCase();
    cell.className = `st st-${s}`;
    row.classList.toggle("selected", p.id === state.selectedId);
    row.hidden = (state.passFilter !== "all" && s !== state.passFilter) || (q && !p.id.toLowerCase().includes(q));
  });
}

function selectPassenger(pid) {
  state.selectedId = state.selectedId === pid ? null : pid;
  render(false);
}

// ---------- player ----------

function goTo(idx, animate = false) {
  if (!state.trace) return;
  state.idx = Math.max(0, Math.min(state.trace.ticks.length - 1, idx));
  render(animate);
}

function play() {
  if (!state.trace) return;
  if (state.idx >= state.trace.ticks.length - 1) goTo(0);
  const ms = 1000 / state.speed;
  document.documentElement.style.setProperty("--tick-ms", `${Math.round(ms * 0.9)}ms`);
  const animate = ms >= 40;
  $("play").classList.add("playing");
  state.timer = setInterval(() => {
    if (state.idx >= state.trace.ticks.length - 1) return pause();
    goTo(state.idx + 1, animate);
  }, ms);
}

function pause() {
  clearInterval(state.timer);
  state.timer = null;
  $("play").classList.remove("playing");
}

const togglePlay = () => (state.timer ? pause() : play());
const stepTo = (idx, animate) => { pause(); goTo(idx, animate); };

$("play").addEventListener("click", togglePlay);
$("first").addEventListener("click", () => stepTo(0));
$("last").addEventListener("click", () => stepTo(Infinity));
$("back").addEventListener("click", () => stepTo(state.idx - 1));
$("fwd").addEventListener("click", () => stepTo(state.idx + 1, true));
$("scrub").addEventListener("input", (e) => stepTo(parseInt(e.target.value, 10)));

$("speed").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-speed]");
  if (!b) return;
  state.speed = parseFloat(b.dataset.speed);
  for (const x of $("speed").children) x.classList.toggle("on", x === b);
  if (state.timer) { pause(); play(); }
});

// tabs
document.querySelector(".tabs").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-tab]");
  if (!b) return;
  for (const x of document.querySelectorAll(".tabs button")) x.classList.toggle("on", x === b);
  for (const body of document.querySelectorAll(".tab-body")) body.hidden = body.dataset.body !== b.dataset.tab;
});

// passenger filter + search + follow
$("pass-filter").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-f]");
  if (!b) return;
  state.passFilter = b.dataset.f;
  for (const x of $("pass-filter").children) x.classList.toggle("on", x === b);
  if (state.trace) updatePassengerRows(state.trace.ticks[state.idx].t);
});
$("pass-search").addEventListener("input", (e) => {
  state.passQuery = e.target.value.trim();
  if (state.trace) updatePassengerRows(state.trace.ticks[state.idx].t);
});
$("pass-table").addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-pid]");
  if (tr) selectPassenger(tr.dataset.pid);
});
$("building").addEventListener("click", (e) => {
  const pid = e.target.dataset?.pid;
  if (!pid) return;
  state.selectedId = pid;
  render(false);
  state.rows.find(r => r.dataset.pid === pid)?.scrollIntoView({ block: "nearest" });
});

document.addEventListener("keydown", (e) => {
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
  if (e.key === " ") { e.preventDefault(); togglePlay(); }
  else if (e.key === "ArrowRight") stepTo(state.idx + 1, true);
  else if (e.key === "ArrowLeft") stepTo(state.idx - 1);
  else if (e.key === "Home") stepTo(0);
  else if (e.key === "End") stepTo(Infinity);
  else if (e.key === "Escape" && state.selectedId) selectPassenger(state.selectedId);
});

let resizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (state.trace) { view.setup(state.trace); render(false); } }, 120);
});

init().catch((e) => showError(`Could not load the app: ${e}`));
