// The x-ray building view. A pure render of one tick: draw(idx) depends only on the trace and the index,
// so stepping backwards is as easy as stepping forwards.

const CAR_COLORS = ["#5B8DEF", "#F178B6", "#3FC79A", "#F5B04C", "#A78BFA",
                    "#38BDF8", "#F87171", "#A3E635", "#FB923C", "#2DD4BF"];
const carColor = (id) => CAR_COLORS[id % CAR_COLORS.length];
const SVG_NS = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

// Passenger state at instant t (the start of tick t, when positions.csv row t is taken), from their timestamps.
// Someone who boards or gets off during tick t is still waiting / riding at instant t.
function passengerState(p, t) {
  if (p.request_time > t) return "NOT-YET";
  if (p.board_time === null || p.board_time >= t) return "WAITING";
  if (p.get_off_time === null || p.get_off_time >= t) return "RIDING";
  return "DONE";
}

class BuildingView {
  constructor(svg, wrap) {
    this.svg = svg;
    this.wrap = wrap;
  }

  // Lay out and draw the static parts (floors, shafts, car shells) once per trace or resize.
  setup(trace) {
    const run = trace.summary.run;
    this.trace = trace;
    this.nFloors = run.n_floors;
    this.nCars = run.n_cars;
    this.capacity = run.capacity;

    this.top = 26;
    const availH = Math.max(220, this.wrap.clientHeight - this.top - 16);
    this.floorH = Math.max(16, Math.min(56, Math.floor(availH / this.nFloors)));

    const availW = Math.max(320, this.wrap.clientWidth - 32 - 14);   // padding + room for a scrollbar
    this.numW = 30;                                     // floor numbers
    this.waitX = this.numW + 10;                        // waiting queue (right-aligned against the shafts)
    this.shaftGap = this.nCars > 6 ? 6 : 10;
    const shaftBudget = availW * 0.62;
    this.shaftW = Math.max(26, Math.min(70, Math.floor(shaftBudget / this.nCars) - this.shaftGap));
    this.waitW = Math.max(64, Math.min(260, availW - this.waitX - this.nCars * (this.shaftW + this.shaftGap) - 12));
    this.shaftX0 = this.waitX + this.waitW + 12;
    const width = this.shaftX0 + this.nCars * (this.shaftW + this.shaftGap) - this.shaftGap + 4;
    const height = this.top + this.nFloors * this.floorH + 6;
    this.width = width;

    this.svg.innerHTML = "";
    this.svg.setAttribute("width", width);
    this.svg.setAttribute("height", height);
    this.svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const base = el("g", {}, this.svg);
    for (let f = 1; f <= this.nFloors; f++) {
      const y = this.floorY(f);
      el("rect", { class: `b-row${f % 2 ? "" : " alt"}`, x: 0, y, width, height: this.floorH }, base);
      el("line", { class: "b-floor-line", x1: this.numW + 4, x2: width, y1: y + this.floorH, y2: y + this.floorH }, base);
      const t = el("text", { class: "b-floor-num", x: this.numW, y: y + this.floorH / 2 }, base);
      t.textContent = f;
    }
    for (let c = 0; c < this.nCars; c++) {
      const x = this.shaftX(c);
      el("rect", { class: "b-shaft", x, y: this.top, width: this.shaftW, height: this.nFloors * this.floorH, rx: 6 }, base);
      el("line", { class: "b-rail", x1: x + this.shaftW / 2, x2: x + this.shaftW / 2,
                   y1: this.top + 2, y2: this.top + this.nFloors * this.floorH - 2 }, base);
      const name = el("text", { class: "b-car-name", x: x + this.shaftW / 2, y: this.top - 10, fill: carColor(c) }, base);
      name.textContent = `E${c + 1}`;
      name.setAttribute("style", `fill:${carColor(c)}`);
    }

    this.flashLayer = el("g", {}, this.svg);
    this.markLayer = el("g", {}, this.svg);
    this.waitLayer = el("g", {}, this.svg);
    this.carLayer = el("g", {}, this.svg);
    this.peopleLayer = el("g", { class: "b-people" }, this.svg);    // boarding / getting-off figures, above the cars

    // Car shell: a cabin with two door panels that slide apart when the car stops.
    const pad = 3, w = this.shaftW - 2 * pad, h = this.floorH - 2 * pad;
    this.cars = [];
    for (let c = 0; c < this.nCars; c++) {
      const color = carColor(c);
      const g = el("g", { class: "car" }, this.carLayer);
      const inner = el("g", { transform: `translate(${pad},${pad})` }, g);
      el("rect", { class: "halo", x: -2, y: -2, width: w + 4, height: h + 4, rx: 7 }, inner);
      el("rect", { class: "cabin", width: w, height: h, rx: 5, fill: color + "26", stroke: color }, inner);
      el("rect", { class: "door l", x: 1, y: 1, width: w / 2 - 1.5, height: h - 2, rx: 4, fill: color }, inner);
      el("rect", { class: "door r", x: w / 2 + 0.5, y: 1, width: w / 2 - 1.5, height: h - 2, rx: 4, fill: color }, inner);
      const label = el("text", { class: "label", x: w / 2, y: h / 2 + 0.5 }, inner);
      const title = el("title", {}, g);
      this.cars.push({ g, label, title });
    }
  }

  floorY(f) { return this.top + (this.nFloors - f) * this.floorH; }
  shaftX(c) { return this.shaftX0 + c * (this.shaftW + this.shaftGap); }

  // The building at instant t: the START of tick t, before its action. Cars are at their positions.csv floor.
  // playTick() then animates tick t's action on top of this.
  draw(idx, selectedId) {
    const frame = this.trace.ticks[idx];
    const t = frame.t;
    const half = this.floorH / 2;
    (this.timers || []).forEach(clearTimeout);
    this.timers = [];
    this.flashLayer.innerHTML = "";
    this.peopleLayer.innerHTML = "";

    // Who is riding / waiting at instant t.
    const ridersByCar = Array.from({ length: this.nCars }, () => []);
    const pickupsByCar = Array.from({ length: this.nCars }, () => new Set());
    const waitingByFloor = new Map();
    let selected = null;
    for (const p of this.trace.passengers) {
      const s = passengerState(p, t);
      if (p.id === selectedId) selected = { p, s };
      if (s === "RIDING") ridersByCar[p.car_id].push(p);
      else if (s === "WAITING") {
        pickupsByCar[p.car_id].add(p.source);
        if (!waitingByFloor.has(p.source)) waitingByFloor.set(p.source, []);
        waitingByFloor.get(p.source).push(p);
      }
    }

    // Planned stops inside each shaft: a solid tick for a rider's drop-off, a hollow dot for a pickup.
    this.markLayer.innerHTML = "";
    for (let c = 0; c < this.nCars; c++) {
      const color = carColor(c), x = this.shaftX(c);
      for (const d of new Set(ridersByCar[c].map(p => p.dest))) {
        const y = this.floorY(d) + half;
        el("rect", { x: x + this.shaftW / 2 - 7, y: y - 1.5, width: 14, height: 3, rx: 1.5, fill: color }, this.markLayer);
      }
      for (const s of pickupsByCar[c]) {
        const y = this.floorY(s) + half;
        el("circle", { cx: x + this.shaftW / 2, cy: y, r: 3.2, fill: "none", stroke: color, "stroke-width": 1.5 },
           this.markLayer);
      }
    }
    if (selected && selected.s !== "NOT-YET" && selected.s !== "DONE") {
      // The followed passenger's destination: a white chevron at the floor numbers.
      const y = this.floorY(selected.p.dest) + half;
      el("path", { d: `M${this.numW + 4},${y - 4} l5,4 l-5,4`, fill: "none", stroke: "#fff", "stroke-width": 1.6,
                   "stroke-linecap": "round", "stroke-linejoin": "round" }, this.markLayer);
    }

    // Waiting passengers: "9▲" = destination floor + a triangle pointing their way, colored by the assigned car.
    // Queued against the shafts, oldest nearest.
    this.waitLayer.innerHTML = "";
    const size = Math.min(5, half - 2.5);
    const font = Math.min(10.5, Math.max(8, this.floorH * 0.42));
    const labelW = String(this.nFloors).length * font * 0.62;          // monospace digits
    const step = labelW + size * 2 + 9;
    const right = this.shaftX0 - 10;
    const maxShown = Math.max(1, Math.floor((this.waitW - 26) / step));
    for (const [floor, list] of waitingByFloor) {
      list.sort((a, b) => a.request_time - b.request_time || (a.id < b.id ? -1 : 1));
      const cy = this.floorY(floor) + half;
      list.slice(0, maxShown).forEach((p, i) => {
        const cx = right - i * step;
        const up = p.dest > p.source;
        const d = up ? `M${cx},${cy - size} L${cx + size},${cy + size * 0.8} L${cx - size},${cy + size * 0.8} Z`
                     : `M${cx},${cy + size} L${cx + size},${cy - size * 0.8} L${cx - size},${cy - size * 0.8} Z`;
        const g = el("g", { class: "b-wait", "data-pid": p.id }, this.waitLayer);
        el("title", {}, g).textContent =
          `${p.id}: ${p.source}→${p.dest} on ${p.car}, waiting since t=${p.request_time}`;
        el("text", { class: "b-dest", x: cx - size - 2, y: cy, "font-size": font }, g).textContent = p.dest;
        el("path", { d, fill: carColor(p.car_id) }, g);
        if (p.id === selectedId) {
          el("rect", { class: "b-sel", x: cx - size - 4 - labelW, y: cy - size - 4,
                       width: labelW + size * 2 + 8, height: size * 2 + 8, rx: 4 }, this.waitLayer);
        }
      });
      if (list.length > maxShown) {
        el("text", { class: "b-more", x: right - maxShown * step + size, y: cy }, this.waitLayer)
          .textContent = `+${list.length - maxShown}`;
      }
    }

    // Cars at their floor at the start of tick t (the positions.csv value), with the load they started the tick with.
    // Doors show open when this tick is a STOP.
    frame.cars.forEach((cf, c) => {
      const car = this.cars[c];
      car.g.style.transform = `translate(${this.shaftX(c)}px, ${this.floorY(cf.floor)}px)`;
      car.g.classList.toggle("open", cf.action === "STOP");
      car.g.classList.toggle("idle", cf.action === "IDLE" && cf.start_load === 0);
      car.g.classList.toggle("selected", ridersByCar[c].some(p => p.id === selectedId));
      this.setLoad(c, cf, cf.start_load);
      car.title.textContent = `E${c + 1} at floor ${cf.floor}, this tick: ${cf.action} ${cf.direction}, ` +
        `${cf.start_load}/${this.capacity}\nriders: ${ridersByCar[c].map(p => `${p.id} (→${p.dest})`).join(", ") || "none"}`;
    });
  }

  setLoad(c, cf, load) {
    const roomy = this.floorH >= 22 && this.shaftW >= 46;
    const arrow = cf.direction === "UP" ? "▲" : cf.direction === "DOWN" ? "▼" : "";
    const label = this.cars[c].label;
    label.textContent = roomy ? `${arrow} ${load}/${this.capacity}`.trim() : `${arrow}${load}`;
    label.style.fontSize = this.floorH < 20 ? "9px" : "";
  }

  // Animate tick t's own action, starting from draw(idx), and return how long the tick lasts on screen (ms).
  // Stopped cars hold still while their people go one at a time, each labelled with their id: first everyone getting
  // off (out through the roof), then everyone boarding (in from below), with a short gap between people. The whole tick
  // lasts as long as its longest stop needs (at least moveMs), and every moving car slides across that same duration,
  // so all cars arrive at the end of the tick together and the next tick never starts while someone is still walking.
  // Ends exactly where draw(idx + 1) starts, so the player can switch to t+1 without a jump.
  playTick(idx, moveMs) {
    const frame = this.trace.ticks[idx];
    const figures = moveMs >= 100;                                   // 16x and up: fast-forward, no figures

    // Who goes through which car's doors, in order: get-offs first, then boarders (each in event order).
    const queues = new Map();                                        // car_id -> { floor, people: [{ kind, id }] }
    for (const kind of ["GET_OFF", "BOARD"]) {
      for (const e of frame.events) {
        if (e.kind !== kind) continue;
        if (!queues.has(e.car_id)) queues.set(e.car_id, { floor: e.floor, people: [] });
        queues.get(e.car_id).people.push({ kind, id: e.passenger_id });
      }
    }
    const personMs = Math.max(600, Math.min(950, 550 + moveMs * 0.4));   // one person through the doors
    const gapMs = 180, leadMs = 200;                                      // between people; doors open before the first
    const most = Math.max(0, ...[...queues.values()].map(q => q.people.length));
    const tickMs = figures && most ? Math.max(moveMs, leadMs + most * (personMs + gapMs)) : moveMs;

    // Cars: everyone moves over the full tick.
    this.svg.style.setProperty("--tick-ms", `${Math.round(tickMs)}ms`);
    this.cars.forEach(car => getComputedStyle(car.g).transform);     // commit the start position before moving
    this.svg.classList.remove("no-anim");
    frame.cars.forEach((cf, c) => {
      this.cars[c].g.style.transform = `translate(${this.shaftX(c)}px, ${this.floorY(cf.end_floor)}px)`;
    });
    if (!figures) return tickMs;

    const fig = Math.max(10, Math.min(20, this.floorH * 0.75));     // figure height
    const travel = Math.max(fig + 4, this.floorH * 0.9);            // how far each one walks
    for (const [c, q] of queues) {
      const cf = frame.cars[c];
      const x = this.shaftX(c) + this.shaftW / 2;
      const cy = this.floorY(q.floor) + this.floorH / 2;             // car centre
      const glow = el("rect", { class: "b-glow", x: this.shaftX(c) - 3, y: this.floorY(q.floor) + 1,
                                width: this.shaftW + 6, height: this.floorH - 2, rx: 6, fill: carColor(c) }, this.flashLayer);
      glow.animate([{ opacity: 0 }, { opacity: 0.35, offset: 0.1 }, { opacity: 0.35, offset: 0.85 }, { opacity: 0 }],
                   { duration: tickMs, fill: "both" });
      let load = cf.start_load;
      q.people.forEach((person, i) => {
        const delay = leadMs + i * (personMs + gapMs);
        const off = person.kind === "GET_OFF";
        this.walk(x, off ? cy : cy + travel, off ? cy - travel : cy, person.id, personMs, delay, fig);
        if (!off) {                                                  // their triangle leaves the queue as they walk in
          this.waitLayer.querySelector(`[data-pid="${CSS.escape(person.id)}"]`)
            ?.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 200, delay, fill: "forwards" });
        }
        load += off ? -1 : 1;
        const shown = load;                                          // count them through the doors one by one
        this.timers.push(setTimeout(() => this.setLoad(c, cf, shown), delay + personMs * 0.55));
      });
    }
    return tickMs;
  }
}

// One stick figure walking from fromY to toY (car centre to above the roof, or from below into the car), with the
// passenger's id beside it.
BuildingView.prototype.walk = function (x, fromY, toY, name, dur, delay, h) {
  const g = el("g", { class: "b-person" }, this.peopleLayer);
  const head = h * 0.18, top = -h / 2, neck = top + head * 2, hip = top + h * 0.62, w = h * 0.32;
  el("circle", { cx: 0, cy: top + head, r: head }, g);
  el("path", { d: `M0,${neck} L0,${hip} M${-w},${neck + h * 0.14} L0,${neck + h * 0.05} L${w},${neck + h * 0.14}` +
                  ` M${-w * 0.8},${h / 2} L0,${hip} L${w * 0.8},${h / 2}` }, g);
  const label = String(name).length > 10 ? String(name).slice(0, 9) + "…" : String(name);
  el("text", { class: "b-person-n", x: w + 4, y: 0, "font-size": Math.max(9, Math.min(12, h * 0.6)) }, g)
    .textContent = label;
  g.style.opacity = 0;
  g.animate([
    { transform: `translate(${x}px, ${fromY}px)`, opacity: 0 },
    { opacity: 1, offset: 0.15 },
    { opacity: 1, offset: 0.8 },
    { transform: `translate(${x}px, ${toY}px)`, opacity: 0 },
  ], { duration: dur, delay, easing: "ease-in-out", fill: "both" });
};

window.BuildingView = BuildingView;
window.carColor = carColor;
window.passengerState = passengerState;
