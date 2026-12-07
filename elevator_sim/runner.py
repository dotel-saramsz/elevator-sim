"""Run a simulation end to end: build, run, summarize, write the run folder.

The CLI and the web server both call `run()`, so a run from either one produces identical files.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import SimConfig
from .events import TickRecord
from .factory import DEFAULTS, build_simulation
from .metrics import Summary, format_summary, summarize
from .model import Request
from .outputs import new_run_dir, run_name, write_run
from .registry import CAPACITY_CHECKS
from .requests import scenario_id
from .simulation import Simulation

log = logging.getLogger("elevator_sim")


@dataclass
class RunResult:
    sim: Simulation
    summary: Summary
    run_dir: Path | None


def log_events(record: TickRecord) -> None:
    """Listener: stream every event to the `elevator_sim` logger as it happens."""
    for e in record.events:
        log.info(e.to_line())


def run(
    cfg: SimConfig,
    requests: list[Request],
    dispatcher: str = DEFAULTS["dispatcher"],
    capacity_check: str = DEFAULTS["capacity_check"],
    controller: str = DEFAULTS["controller"],
    out_root: str | Path | None = "runs",
    verbose: bool = False,
    scenario: str | None = None,
    fairness: float = 0.0,
) -> RunResult:
    """`scenario` names the run folder (usually the request file's name); without one it is custom<4 digits>.
    `fairness` is least overall time's weight w (cost T + w * T^2); 0 for every other dispatcher."""
    sim = build_simulation(cfg, requests, dispatcher, capacity_check, controller,
                           listeners=[log_events] if verbose else [], fairness=fairness)
    sim.run()
    info = {"dispatcher": dispatcher, "capacity_check": capacity_check, "controller": controller,
            "fairness": fairness, **asdict(cfg)}
    summary = summarize(sim.passengers, sim.records, info)
    run_dir = None
    if out_root is not None:
        name = run_name(scenario or scenario_id(requests, "custom"), dispatcher, CAPACITY_CHECKS[capacity_check].tag,
                        cfg.n_cars, cfg.capacity, fairness)
        run_dir = new_run_dir(out_root, name)
        write_run(run_dir, sim.records, summary, sim.passengers)
    return RunResult(sim, summary, run_dir)


def summary_text(result: RunResult) -> str:
    text = format_summary(result.summary)
    if result.run_dir is not None:
        text += f"\nWrote {result.run_dir}/\n"
    return text
