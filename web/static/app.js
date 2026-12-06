// The page: a setup form that POSTs to /api/simulate, and a player over the returned trace.
// The server runs the whole simulation up front; playing, pausing, stepping and scrubbing only change `state.idx`.

const $ = (id) => document.getElementById(id);

const state = {
  trace: null,
  idx: 0,
  timer: null,
  selectedId: null,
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
    o.textContent = s.name;
    $("scenario").appendChild(o);
  }
  $("scenario").addEventListener("change", (e) => {
    if (!e.target.value) return;
    $("requests").value = e.target.value;
    $("floors").value = "";              // let the server use the highest floor in the file
    e.target.selectedIndex = 0;
  });

  $("random").addEventListener("click", loadRandom);
  $("run").addEventListener("click", runSimulation);

  $("floors").value = 10;
  await loadRandom();
  await runSimulation();
}

function fillSelect(select, items, selected, descEl) {
  for (const it of items) {
    const o = document.createElement("option");
    o.value = it.name;
    o.textContent = it.name;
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

async function loadRandom() {
  const floors = parseInt($("floors").value, 10) || 10;
  const body = { n: num("rand-n", 30), floors, horizon: num("rand-horizon", 60), seed: num("rand-seed", 0) };
  const res = await fetch("/api/random", { method: "POST", headers: { "Content-Type": "application/json" },
                                           body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) return showError(data.detail);
  $("requests").value = data.text;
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
  }
}

function formatError(detail) {
  if (Array.isArray(detail)) return detail.map(d => `${d.loc.slice(1).join(".")}: ${d.msg}`).join("\n");
  return detail;
}

function showError(msg) { $("error").textContent = msg || ""; }

// ---------- trace + player ----------

function loadTrace(trace) {
  pause();
  state.trace = trace;
  state.idx = 0;
  state.selectedId = null;
  const run = trace.summary.run;
  $("run-info").textContent = `${run.dispatcher} · capacity check ${run.capacity_check} · ${run.controller} · ` +
    `${run.n_floors} floors · ${run.n_cars} car${run.n_cars > 1 ? "s" : ""} · capacity ${run.capacity} · ` +
    `logs in ${trace.run_dir}/`;
  $("scrub").max = trace.ticks.length - 1;
  view.setup(trace);
  renderSummary(trace.summary);
  renderPassengerTable();
  render(false);
}

function render(animate) {
  if (!state.trace) return;
  const svg = $("building");
  svg.classList.toggle("no-anim", !animate);
  const frame = state.trace.ticks[state.idx];
  const last = state.trace.ticks.length - 1;
  $("scrub").value = state.idx;
  $("tick-label").textContent = `t = ${frame.t} / ${state.trace.ticks[last].t}`;
  $("tick-title").textContent = `t = ${frame.t}`;
  view.draw(state.idx, state.selectedId);
  renderCars(frame);
  renderEvents(frame);
  updatePassengerStates(frame.t);
}

function renderCars(frame) {
  const cap = state.trace.summary.run.capacity;
  $("cars-table").querySelector("tbody").innerHTML = frame.cars.map(c => `
    <tr><td><span class="swatch" style="background:${carColor(c.car_id)}"></span>${c.car}</td>
        <td class="num">${c.floor}</td><td>${c.action}</td><td>${c.direction}</td>
        <td class="num">${c.load}/${cap}</td></tr>`).join("");
}

function renderEvents(frame) {
  const ul = $("events");
  if (!frame.events.length) { ul.innerHTML = `<li class="none">nothing happened</li>`; return; }
  ul.innerHTML = frame.events.map(e =>
    `<li class="ev-${e.kind}">${e.car} @${e.floor} <b>${e.kind}</b> ${e.passenger_id} ${escapeHtml(e.detail)}</li>`
  ).join("");
}

function renderSummary(s) {
  const row = (label, st) => st
    ? `<tr><td>${label}</td><td class="num">${fmt(st.min)}</td><td class="num">${st.avg.toFixed(1)}</td>` +
      `<td class="num">${fmt(st.p95)}</td><td class="num">${fmt(st.max)}</td></tr>`
    : `<tr><td>${label}</td><td colspan="4">–</td></tr>`;
  $("summary").innerHTML = `
    <div class="muted">${s.delivered}/${s.passengers} delivered · ${s.ticks} ticks</div>
    <table class="compact">
      <thead><tr><th></th><th class="num">min</th><th class="num">avg</th><th class="num">p95</th><th class="num">max</th></tr></thead>
      <tbody>${row("Wait", s.wait)}${row("Total", s.total)}${row("Ideal total", s.ideal_total)}</tbody>
    </table>
    <div class="note">Ideal total = a private car already waiting at the passenger's floor (ideal wait is 0).</div>
    <div>Overflowed passengers: <b>${s.overflowed}</b></div>
    ${s.observations.length ? `<ul>${s.observations.map(o => `<li>${escapeHtml(o)}</li>`).join("")}</ul>` : ""}`;
}

const fmt = (x) => Number.isInteger(x) ? x : x.toFixed(1);
const dash = (x) => (x === null || x === undefined ? "–" : x);
function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function renderPassengerTable() {
  const tbody = $("pass-table").querySelector("tbody");
  tbody.innerHTML = state.trace.passengers.map(p => `
    <tr data-pid="${escapeHtml(p.id)}">
      <td>${escapeHtml(p.id)}</td><td>${p.source}→${p.dest}</td>
      <td><span class="swatch" style="background:${carColor(p.car_id)}"></span>${p.car}${p.overflowed ? " ⚠" : ""}</td>
      <td class="num">${p.request_time}</td><td class="num">${dash(p.board_time)}</td><td class="num">${dash(p.alight_time)}</td>
      <td class="num">${dash(p.wait)}</td><td class="num">${dash(p.total)}</td><td class="num">${p.ideal_total}</td>
      <td class="state"></td>
    </tr>`).join("");
  state.rows = [...tbody.querySelectorAll("tr")];
}

function updatePassengerStates(t) {
  state.trace.passengers.forEach((p, i) => {
    const s = passengerState(p, t);
    const cell = state.rows[i].lastElementChild;
    cell.textContent = s === "NOT-YET" ? "not yet" : s.toLowerCase();
    cell.className = `state state-${s}`;
    state.rows[i].classList.toggle("selected", p.id === state.selectedId);
  });
}

function goTo(idx, animate = false) {
  if (!state.trace) return;
  state.idx = Math.max(0, Math.min(state.trace.ticks.length - 1, idx));
  render(animate);
}

function tickMs() { return 1000 / parseFloat($("speed").value); }

function play() {
  if (!state.trace) return;
  if (state.idx >= state.trace.ticks.length - 1) goTo(0);
  const ms = tickMs();
  document.documentElement.style.setProperty("--tick-ms", `${Math.round(ms * 0.9)}ms`);
  const animate = ms >= 40;
  $("play").textContent = "⏸";
  state.timer = setInterval(() => {
    if (state.idx >= state.trace.ticks.length - 1) return pause();
    goTo(state.idx + 1, animate);
  }, ms);
}

function pause() {
  clearInterval(state.timer);
  state.timer = null;
  $("play").textContent = "▶";
}

const togglePlay = () => (state.timer ? pause() : play());

$("play").addEventListener("click", togglePlay);
$("first").addEventListener("click", () => { pause(); goTo(0); });
$("last").addEventListener("click", () => { pause(); goTo(Infinity); });
$("back").addEventListener("click", () => { pause(); goTo(state.idx - 1); });
$("fwd").addEventListener("click", () => { pause(); goTo(state.idx + 1, true); });
$("scrub").addEventListener("input", (e) => { pause(); goTo(parseInt(e.target.value, 10)); });
$("speed").addEventListener("change", () => { if (state.timer) { pause(); play(); } });

$("pass-table").addEventListener("click", (e) => {
  const tr = e.target.closest("tr[data-pid]");
  if (!tr) return;
  state.selectedId = state.selectedId === tr.dataset.pid ? null : tr.dataset.pid;
  render(false);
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
  else if (e.key === "ArrowRight") { pause(); goTo(state.idx + 1, true); }
  else if (e.key === "ArrowLeft") { pause(); goTo(state.idx - 1); }
  else if (e.key === "Home") { pause(); goTo(0); }
  else if (e.key === "End") { pause(); goTo(Infinity); }
});

window.addEventListener("resize", () => { if (state.trace) { view.setup(state.trace); render(false); } });

init().catch((e) => showError(`Could not load the app: ${e}`));
