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

// Passenger state at the end of tick t, derived from their timestamps (the trace doesn't store it per tick).
function passengerState(p, t) {
  if (p.request_time > t) return "NOT-YET";
  if (p.board_time === null || p.board_time > t) return "WAITING";
  if (p.alight_time === null || p.alight_time > t) return "RIDING";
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

  draw(idx, selectedId) {
    const frame = this.trace.ticks[idx];
    const t = frame.t;
    const half = this.floorH / 2;

    // Who is riding / waiting at the end of tick t.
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

    // A brief glow on the floors where someone boarded or got off this tick.
    this.flashLayer.innerHTML = "";
    const flashed = new Set(frame.events.filter(e => e.kind === "BOARD" || e.kind === "ALIGHT")
                                        .map(e => `${e.car_id}:${e.floor}`));
    for (const key of flashed) {
      const [c, f] = key.split(":").map(Number);
      el("rect", { class: "b-flash", x: this.shaftX(c) - 3, y: this.floorY(f) + 1, width: this.shaftW + 6,
                   height: this.floorH - 2, rx: 6, fill: carColor(c) }, this.flashLayer);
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

    // Waiting passengers: triangles queued against the shafts (oldest nearest), colored by car, pointing their way.
    this.waitLayer.innerHTML = "";
    const step = Math.min(12, Math.max(9, this.floorH * 0.5)), size = Math.min(5, half - 2.5);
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
        const tri = el("path", { class: "b-wait", d, fill: carColor(p.car_id), "data-pid": p.id }, this.waitLayer);
        el("title", {}, tri).textContent =
          `${p.id}: ${p.source}→${p.dest} on ${p.car}, waiting since t=${p.request_time}`;
        if (p.id === selectedId) el("circle", { class: "b-sel", cx, cy, r: size + 4 }, this.waitLayer);
      });
      if (list.length > maxShown) {
        el("text", { class: "b-more", x: right - maxShown * step - 2, y: cy }, this.waitLayer)
          .textContent = `+${list.length - maxShown}`;
      }
    }

    // Cars, at their floor at the START of tick t (the positions.csv value).
    const roomy = this.floorH >= 22 && this.shaftW >= 46;
    frame.cars.forEach((cf, c) => {
      const car = this.cars[c];
      car.g.style.transform = `translate(${this.shaftX(c)}px, ${this.floorY(cf.floor)}px)`;
      car.g.classList.toggle("open", cf.action === "STOP" || cf.action === "DWELL");
      car.g.classList.toggle("idle", cf.action === "IDLE" && cf.load === 0);
      car.g.classList.toggle("selected", ridersByCar[c].some(p => p.id === selectedId));
      const arrow = cf.direction === "UP" ? "▲" : cf.direction === "DOWN" ? "▼" : "";
      car.label.textContent = roomy ? `${arrow} ${cf.load}/${this.capacity}`.trim() : `${arrow}${cf.load}`;
      car.label.style.fontSize = this.floorH < 20 ? "9px" : "";
      car.title.textContent = `E${c + 1} at floor ${cf.floor}: ${cf.action} ${cf.direction}, ` +
        `${cf.load}/${this.capacity}\nriders: ${ridersByCar[c].map(p => `${p.id} (→${p.dest})`).join(", ") || "none"}`;
    });
  }
}

window.BuildingView = BuildingView;
window.carColor = carColor;
window.passengerState = passengerState;
