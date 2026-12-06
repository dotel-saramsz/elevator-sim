// The x-ray building view. A pure render of one tick: draw(frameIndex) depends only on the trace and the index,
// so stepping backwards is as easy as stepping forwards.

const CAR_COLORS = ["#2563eb", "#db2777", "#059669", "#d97706", "#7c3aed",
                    "#0891b2", "#dc2626", "#65a30d", "#9333ea", "#ea580c"];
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

  // Draw the static parts (floors, shafts) once per trace.
  setup(trace) {
    const run = trace.summary.run;
    this.trace = trace;
    this.nFloors = run.n_floors;
    this.nCars = run.n_cars;
    this.capacity = run.capacity;

    const avail = Math.max(200, this.wrap.clientHeight - 30);
    this.floorH = Math.max(16, Math.min(40, Math.floor(avail / this.nFloors)));
    this.top = 22;
    // Fit the width available: the waiting area and shafts shrink (within limits) on narrow screens.
    const availW = Math.max(300, this.wrap.clientWidth - 16);
    this.labelW = 28;
    this.waitX = this.labelW + 8;
    this.waitW = Math.max(70, Math.min(170, Math.floor(availW * 0.28)));
    this.shaftGap = this.nCars > 6 ? 6 : 10;
    this.shaftX0 = this.waitX + this.waitW + 8;
    const perShaft = Math.floor((availW - this.shaftX0 - 12) / this.nCars) - this.shaftGap;
    this.shaftW = Math.max(30, Math.min(64, perShaft));
    const width = this.shaftX0 + this.nCars * (this.shaftW + this.shaftGap) + 10;
    const height = this.top + this.nFloors * this.floorH + 10;

    this.svg.innerHTML = "";
    this.svg.setAttribute("width", width);
    this.svg.setAttribute("height", height);
    this.svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const base = el("g", {}, this.svg);
    for (let c = 0; c < this.nCars; c++) {
      el("rect", { class: "shaft", x: this.shaftX(c), y: this.top, width: this.shaftW,
                   height: this.nFloors * this.floorH }, base);
      const label = el("text", { class: "shaft-label", x: this.shaftX(c) + this.shaftW / 2, y: this.top - 8 }, base);
      label.textContent = `E${c + 1}`;
    }
    for (let f = 1; f <= this.nFloors; f++) {
      const y = this.floorY(f);
      el("line", { class: "floor-line", x1: this.labelW, x2: width, y1: y + this.floorH, y2: y + this.floorH }, base);
      const t = el("text", { class: "floor-label", x: this.labelW, y: y + this.floorH / 2 }, base);
      t.textContent = f;
    }

    this.flashLayer = el("g", {}, this.svg);
    this.markLayer = el("g", {}, this.svg);
    this.waitLayer = el("g", {}, this.svg);
    this.carLayer = el("g", {}, this.svg);
    this.cars = [];
    for (let c = 0; c < this.nCars; c++) {
      const g = el("g", { class: "car" }, this.carLayer);
      const body = el("rect", { class: "body", x: 4, y: 2, rx: 4, width: this.shaftW - 8, height: this.floorH - 4,
                                fill: carColor(c) + "33", stroke: carColor(c) }, g);
      const text = el("text", { x: this.shaftW / 2, y: this.floorH / 2, fill: carColor(c) }, g);
      const title = el("title", {}, g);
      this.cars.push({ g, body, text, title });
    }
  }

  floorY(f) { return this.top + (this.nFloors - f) * this.floorH; }
  shaftX(c) { return this.shaftX0 + c * (this.shaftW + this.shaftGap); }

  draw(idx, selectedId) {
    const frame = this.trace.ticks[idx];
    const t = frame.t;
    const passengers = this.trace.passengers;

    // Floors where someone boarded or got off this tick get a brief highlight.
    this.flashLayer.innerHTML = "";
    const flashed = new Set(frame.events.filter(e => e.kind === "BOARD" || e.kind === "ALIGHT")
                                        .map(e => `${e.car_id}:${e.floor}`));
    for (const key of flashed) {
      const [carId, floor] = key.split(":").map(Number);
      el("rect", { class: "event-flash", x: this.shaftX(carId), y: this.floorY(floor),
                   width: this.shaftW, height: this.floorH }, this.flashLayer);
    }

    // Riders and waiting passengers at the end of tick t.
    const ridersByCar = Array.from({ length: this.nCars }, () => []);
    const waitingByFloor = new Map();
    for (const p of passengers) {
      const s = passengerState(p, t);
      if (s === "RIDING") ridersByCar[p.car_id].push(p);
      else if (s === "WAITING") {
        if (!waitingByFloor.has(p.source)) waitingByFloor.set(p.source, []);
        waitingByFloor.get(p.source).push(p);
      }
    }

    // Rider destinations: a small marker on the right edge of each car's shaft.
    this.markLayer.innerHTML = "";
    ridersByCar.forEach((riders, c) => {
      const dests = new Set(riders.map(p => p.dest));
      for (const d of dests) {
        const x = this.shaftX(c) + this.shaftW, y = this.floorY(d) + this.floorH / 2;
        el("path", { d: `M${x + 7},${y - 5} L${x + 1},${y} L${x + 7},${y + 5} Z`, fill: carColor(c) }, this.markLayer);
      }
    });

    // Waiting passengers: triangles on their floor, colored by assigned car, pointing their way.
    this.waitLayer.innerHTML = "";
    const step = 11, maxShown = Math.floor((this.waitW - 24) / step);
    for (const [floor, list] of waitingByFloor) {
      list.sort((a, b) => a.request_time - b.request_time);
      const cy = this.floorY(floor) + this.floorH / 2;
      list.slice(0, maxShown).forEach((p, i) => {
        const cx = this.waitX + 6 + i * step;
        const up = p.dest > p.source;
        const d = up ? `M${cx},${cy - 5} L${cx + 5},${cy + 4} L${cx - 5},${cy + 4} Z`
                     : `M${cx},${cy + 5} L${cx + 5},${cy - 4} L${cx - 5},${cy - 4} Z`;
        const tri = el("path", { class: "waiting", d, fill: carColor(p.car_id), "data-pid": p.id }, this.waitLayer);
        const title = el("title", {}, tri);
        title.textContent = `${p.id}: ${p.source}→${p.dest}, car ${p.car}, waiting since t=${p.request_time}`;
        if (p.id === selectedId) el("circle", { class: "sel-ring", cx, cy, r: 8 }, this.waitLayer);
      });
      if (list.length > maxShown) {
        const more = el("text", { class: "floor-label", x: this.waitX + this.waitW - 2, y: cy,
                                  "text-anchor": "end" }, this.waitLayer);
        more.textContent = `+${list.length - maxShown}`;
      }
    }

    // Cars: positioned at their floor at the START of tick t (the positions.csv value).
    frame.cars.forEach((cf, c) => {
      const car = this.cars[c];
      car.g.style.transform = `translate(${this.shaftX(c)}px, ${this.floorY(cf.floor)}px)`;
      car.g.classList.toggle("open", cf.action === "STOP" || cf.action === "DWELL");
      car.g.classList.toggle("idle", cf.action === "IDLE");
      car.g.classList.toggle("selected", ridersByCar[c].some(p => p.id === selectedId));
      const arrow = cf.direction === "UP" ? "▲" : cf.direction === "DOWN" ? "▼" : "";
      const roomy = this.floorH >= 22 && this.shaftW >= 46;
      car.text.textContent = roomy ? `${arrow} ${cf.load}/${this.capacity}` : `${arrow}${cf.load}`;
      car.title.textContent = `E${c + 1} @${cf.floor} ${cf.action} ${cf.direction}\n` +
        `riders: ${ridersByCar[c].map(p => `${p.id}(→${p.dest})`).join(", ") || "none"}`;
    });
  }
}

window.BuildingView = BuildingView;
window.carColor = carColor;
window.passengerState = passengerState;
