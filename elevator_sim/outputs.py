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
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from .events import TickRecord
from .metrics import Summary, format_summary
from .model import Passenger, car_name


def new_run_dir(root: str | Path, label: str) -> Path:
    """runs/<timestamp>_<label>, with a counter if two runs land in the same second."""
    root = Path(root)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = root / f"{stamp}_{label}"
    n = 2
    while path.exists():
        path = root / f"{stamp}_{label}-{n}"
        n += 1
    path.mkdir(parents=True)
    return path


def write_run(run_dir: Path, records: Sequence[TickRecord], summary: Summary,
              passengers: Sequence[Passenger]) -> None:
    write_positions(run_dir / "positions.csv", records)
    write_car_states(run_dir / "car_states.csv", records)
    write_passenger_events(run_dir / "passenger_events.log", records)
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
