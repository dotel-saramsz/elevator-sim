"""Writers: turn the trace and summary into files. One folder per run.

    positions.csv    the spec's required log: one row per tick, one column per car, plain floor numbers
    car_states.csv   one row per car per tick: floor, action (MOVE/STOP/IDLE), direction, load
    passenger_events.log  what happened to passengers (assign, board, get off, pass), one line per event; quiet ticks write nothing
    summary.txt      the spec's required stats, for people
    summary.json     the same, for the web app and comparisons
    trace.json       every TickRecord (what the web player plays)
"""

from __future__ import annotations

import csv
import json
import re
import shutil
from collections.abc import Sequence
from pathlib import Path

from .events import TickRecord
from .metrics import Summary, format_summary
from .model import Passenger, car_name


def run_name(scenario: str, dispatcher: str, check_tag: str, n_cars: int, capacity: int, fairness: float = 0.0) -> str:
    """<scenario>_<dispatcher>[_w<fairness>][_<check tag>]_e<cars>_c<capacity>, e.g. hand_sim_round_robin_C_e1_c8 or
    busy_least_overall_time_w0.05_e3_c8. The tag is the capacity check's (C = conservative, N = none, nothing for the
    precise projected check); the fairness weight appears only when it isn't 0."""
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", scenario).strip("_") or "scenario"
    algo = f"{dispatcher}_w{fairness:g}" if fairness else dispatcher
    algo = f"{algo}_{check_tag}" if check_tag else algo
    return f"{safe}_{algo}_e{n_cars}_c{capacity}"


def new_run_dir(root: str | Path, name: str) -> Path:
    """runs/<name>, emptied first if it exists: the same name means the same scenario and settings, and the engine is
    deterministic, so a repeat would write the same files anyway. One folder per combination."""
    path = Path(root) / name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def write_run(run_dir: Path, records: Sequence[TickRecord], summary: Summary,
              passengers: Sequence[Passenger]) -> None:
    write_positions(run_dir / "positions.csv", records)
    write_car_states(run_dir / "car_states.csv", records)
    write_passenger_events(run_dir / "passenger_events.log", records)
    write_passengers(run_dir / "passengers.csv", passengers)
    (run_dir / "summary.txt").write_text(format_summary(summary))
    (run_dir / "summary.json").write_text(json.dumps(summary.to_dict(), indent=2))
    (run_dir / "trace.json").write_text(json.dumps(trace_dict(records, summary, passengers)))


def write_positions(path: Path, records: Sequence[TickRecord]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        n_cars = len(records[0].cars) if records else 0
        w.writerow(["time"] + [car_name(i) for i in range(n_cars)])
        for r in records:
            w.writerow([r.t] + [c.floor for c in r.cars])


def write_car_states(path: Path, records: Sequence[TickRecord]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "car", "floor", "action", "direction", "load"])
        for r in records:
            for c in r.cars:
                w.writerow([r.t, car_name(c.car_id), c.floor, c.action, c.direction, c.load])


def write_passengers(path: Path, passengers: Sequence[Passenger]) -> None:
    """One row per passenger, in request order: the trip, when they asked / boarded / got off, and the result.
    Boarded and got_off are the ticks during which that happened; blank if it never did."""
    blank = lambda x: "" if x is None else x  # noqa: E731
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["passenger", "from", "to", "asked", "boarded", "got_off", "car", "wait", "total", "ideal_total",
                    "overflowed"])
        for p in sorted(passengers, key=lambda p: (p.request_time, p.id)):
            w.writerow([p.id, p.source, p.dest, p.request_time, blank(p.board_time), blank(p.get_off_time),
                        car_name(p.car_id) if p.car_id is not None else "", blank(p.wait), blank(p.total),
                        p.ideal_total, "yes" if p.overflowed else ""])


def write_passenger_events(path: Path, records: Sequence[TickRecord]) -> None:
    with path.open("w") as f:
        for r in records:
            for e in r.events:
                f.write(e.to_line() + "\n")


def trace_dict(records: Sequence[TickRecord], summary: Summary, passengers: Sequence[Passenger]) -> dict:
    """Everything the web player needs. Per-tick waiting/riding lists are derived in the browser from `passengers`."""
    return {
        "summary": summary.to_dict(),
        "passengers": [passenger_dict(p) for p in passengers],
        "ticks": [r.to_dict() for r in records],
    }


def passenger_dict(p: Passenger) -> dict:
    return {
        "id": p.id, "source": p.source, "dest": p.dest, "request_time": p.request_time,
        "car": car_name(p.car_id), "car_id": p.car_id, "board_time": p.board_time, "get_off_time": p.get_off_time,
        "wait": p.wait, "total": p.total, "ideal_total": p.ideal_total, "overflowed": p.overflowed,
    }
