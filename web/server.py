"""Web server: a thin edge over the same runner the CLI uses.

    uv run --extra web python -m web            # http://127.0.0.1:8000

POST /api/simulate runs the whole simulation (it takes milliseconds), writes the usual run folder under runs/,
logs the summary to the console, and returns the trace. The browser just plays it back.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from elevator_sim.config import SimConfig
from elevator_sim.factory import DEFAULTS, options
from elevator_sim.inputs import max_floor, parse_requests
from elevator_sim.outputs import trace_dict
from elevator_sim.runner import run, summary_text
from elevator_sim.scenarios import random_requests, to_csv
from elevator_sim.simulation import SimulationError

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
SCENARIOS = ROOT / "scenarios"
RUNS = ROOT / "runs"

log = logging.getLogger("elevator_sim.web")
app = FastAPI(title="Elevator Sim")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class ConfigIn(BaseModel):
    n_floors: int | None = Field(default=None, description="blank = highest floor in the requests")
    n_cars: int = 3
    capacity: int = 8
    stop_ticks: int = 1
    start_floor: int = 1


class SimulateIn(BaseModel):
    config: ConfigIn = ConfigIn()
    dispatcher: str = DEFAULTS["dispatcher"]
    capacity_check: str = DEFAULTS["capacity_check"]
    controller: str = DEFAULTS["controller"]
    requests: str                                # CSV text: time,id,source,dest


class RandomIn(BaseModel):
    n: int = Field(default=30, ge=1, le=5000)
    floors: int = Field(default=10, ge=2, le=200)
    horizon: int = Field(default=60, ge=0, le=100_000)
    seed: int = 0


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/options")
def get_options() -> dict:
    return options()


@app.get("/api/scenarios")
def get_scenarios() -> list[dict]:
    """The sample CSVs in scenarios/, so the UI can load them."""
    return [{"name": p.stem, "text": p.read_text()} for p in sorted(SCENARIOS.glob("*.csv"))]


@app.post("/api/random")
def post_random(body: RandomIn) -> dict:
    return {"text": to_csv(random_requests(body.n, body.floors, body.horizon, body.seed))}


@app.post("/api/simulate")
def simulate(body: SimulateIn) -> dict:
    try:
        reqs = parse_requests(body.requests)
        if not reqs:
            raise ValueError("no requests to simulate")
        c = body.config
        cfg = SimConfig(
            n_floors=c.n_floors or max(2, max_floor(reqs)),
            n_cars=c.n_cars,
            capacity=c.capacity,
            stop_ticks=c.stop_ticks,
            start_floor=c.start_floor,
        )
        result = run(cfg, reqs, body.dispatcher, body.capacity_check, body.controller, out_root=RUNS)
    except (ValueError, SimulationError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from None

    log.info("\n%s", summary_text(result))
    trace = trace_dict(result.sim.records, result.summary, result.sim.passengers)
    trace["run_dir"] = str(result.run_dir.relative_to(ROOT))
    return trace
