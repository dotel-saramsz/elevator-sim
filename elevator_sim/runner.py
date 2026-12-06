"""Run a simulation end to end: build, run, summarize, write the run folder.

The CLI and the web server both call `run()`, so a run from either one produces identical files.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from .capacity import NoCheck
from .config import SimConfig
from .controllers import LookController
from .dispatchers import OnlyCarDispatcher
from .events import TickRecord
from .metrics import Summary, summarize
from .model import Request
from .outputs import new_run_dir, write_run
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


def run(cfg: SimConfig, requests: list[Request], out_root: str | Path | None = "runs",
        verbose: bool = False) -> RunResult:
    dispatcher = OnlyCarDispatcher(NoCheck())
    controller = LookController()
    sim = Simulation(cfg, requests, dispatcher, controller, listeners=[log_events] if verbose else [])
    sim.run()
    info = {"dispatcher": dispatcher.name, "capacity_check": dispatcher.capacity.name,
            "controller": controller.name, **asdict(cfg)}
    summary = summarize(sim.passengers, sim.records, cfg, info)
    run_dir = None
    if out_root is not None:
        run_dir = new_run_dir(out_root, dispatcher.name)
        write_run(run_dir, sim.records, summary, sim.passengers)
    return RunResult(sim, summary, run_dir)
