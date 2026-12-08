"""Command line.

    python -m elevator_sim run scenarios/scenario2_morning_rush.csv [--cars 3 --dispatcher nearest_car ...]
    python -m elevator_sim random --n 50 --floors 20 --horizon 100 --seed 1 > requests.csv
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import SimConfig
from .factory import DEFAULTS
from .registry import CONTROLLERS, DISPATCHERS
from .runner import run, summary_text
from .requests import max_floor, random_requests, read_requests, read_settings, to_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m elevator_sim",
                                     description="Destination Dispatch elevator simulation")
    sub = parser.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="simulate a request file and write a run folder")
    r.add_argument("requests", help="CSV with rows time,id,source,dest")
    # Building flags default to what the scenario's comments say (e.g. "# Run with --floors 10 --cars 3"), then to
    # the values below.
    r.add_argument("--floors", type=int, help="number of floors (default: from the file, else its highest floor)")
    r.add_argument("--cars", type=int, help="number of cars (default: from the file, else 1)")
    r.add_argument("--capacity", type=int, help="max riders per car (default: from the file, else 8)")
    r.add_argument("--start-floor", type=int, help="floor every car starts on (default: from the file, else 1)")
    r.add_argument("--max-ticks", type=int, default=100_000, help="give up after this many ticks (default 100000)")
    r.add_argument("--dispatcher", choices=list(DISPATCHERS), default=DEFAULTS["dispatcher"])
    r.add_argument("--controller", choices=list(CONTROLLERS), default=DEFAULTS["controller"])
    r.add_argument("--fairness", type=float, default=0.0, metavar="W",
                   help="least_overall_time only: each passenger costs T + W*T^2 (default 0)")
    r.add_argument("--out", default="runs", help="folder for run outputs (default runs/)")
    r.add_argument("-v", "--verbose", action="store_true", help="print every event as it happens")

    g = sub.add_parser("random", help="print a random request CSV")
    g.add_argument("--n", type=int, default=50, help="number of passengers (default 50)")
    g.add_argument("--floors", type=int, default=20, help="number of floors (default 20)")
    g.add_argument("--horizon", type=int, default=100, help="requests arrive in [0, horizon] (default 100)")
    g.add_argument("--seed", type=int, default=0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "random":
            print(to_csv(random_requests(args.n, args.floors, args.horizon, args.seed)), end="")
            return 0

        logging.basicConfig(level=logging.INFO, format="%(message)s")
        reqs = read_requests(args.requests)
        file = read_settings(args.requests)
        pick = lambda flag, key, default: flag if flag is not None else file.get(key, default)  # noqa: E731
        cfg = SimConfig(
            n_floors=pick(args.floors, "floors", max(2, max_floor(reqs))),
            n_cars=pick(args.cars, "cars", 1),
            capacity=pick(args.capacity, "capacity", 8),
            start_floor=pick(args.start_floor, "start_floor", 1),
            max_ticks=args.max_ticks,
        )
        result = run(cfg, reqs, args.dispatcher, args.controller,
                     out_root=args.out, verbose=args.verbose, scenario=Path(args.requests).stem,
                     fairness=args.fairness)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(summary_text(result), end="")
    return 0
