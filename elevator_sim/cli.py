"""Command line: python -m elevator_sim run requests.csv [options]"""

from __future__ import annotations

import argparse
import logging
import sys

from .config import SimConfig
from .inputs import max_floor, read_requests
from .metrics import format_summary
from .runner import run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m elevator_sim",
                                     description="Destination Dispatch elevator simulation")
    sub = parser.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="simulate a request file and write a run folder")
    r.add_argument("requests", help="CSV with rows time,id,source,dest")
    r.add_argument("--floors", type=int, help="number of floors (default: highest floor in the input)")
    r.add_argument("--cars", type=int, default=1, help="number of cars (default 1)")
    r.add_argument("--capacity", type=int, default=8, help="max riders per car (default 8)")
    r.add_argument("--stop-ticks", type=int, default=1, help="ticks the doors stay open per stop (default 1)")
    r.add_argument("--start-floor", type=int, default=1, help="floor every car starts on (default 1)")
    r.add_argument("--max-ticks", type=int, default=100_000, help="give up after this many ticks (default 100000)")
    r.add_argument("--out", default="runs", help="folder for run outputs (default runs/)")
    r.add_argument("-v", "--verbose", action="store_true", help="print every event as it happens")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        reqs = read_requests(args.requests)
        cfg = SimConfig(
            n_floors=args.floors or max(2, max_floor(reqs)),
            n_cars=args.cars,
            capacity=args.capacity,
            stop_ticks=args.stop_ticks,
            start_floor=args.start_floor,
            max_ticks=args.max_ticks,
        )
        result = run(cfg, reqs, out_root=args.out, verbose=args.verbose)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(format_summary(result.summary), end="")
    print(f"\nWrote {result.run_dir}/")
    return 0
