"""Presentation sweeps: run every dispatcher over a grid of traffic patterns and intensities, many seeds each.

    python -m elevator_sim.sweep                  # writes report/data/sweep_runs.csv and report/data/sweep_data.js
    python -m elevator_sim.sweep --seeds 3        # quick smoke run

Two sweeps (plan in NOTES §8):
  main      pattern x intensity x dispatcher x seed
  fairness  least overall time at heavy traffic, pattern x w x seed

Outputs:
  sweep_runs.csv   one row per run (the raw record)
  sweep_data.js    `window.SWEEP = {...}`: per-condition averages and box-plot numbers for report/charts.html.
                   A .js file (not .json) because a page opened from disk may load a script but not fetch a file.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics as st
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import SimConfig
from .factory import build_simulation
from .metrics import percentile
from .registry import DISPATCHERS
from .workloads import PATTERNS, is_rush, traffic

CFG = SimConfig(n_floors=20, n_cars=4, capacity=8)
HORIZON = 600                                                   # ticks of arrivals per run
INTENSITY = {"light": 0.2, "medium": 0.5, "heavy": 0.8}         # requests per tick
FAIRNESS_W = (0, 0.05, 0.2, 1, 5)
FAIRNESS_INTENSITY = "heavy"


@dataclass(frozen=True)
class Job:
    sweep: str            # "main" or "fairness"
    pattern: str
    intensity: str
    dispatcher: str
    fairness: float
    seed: int


def jobs(seeds: int) -> list[Job]:
    out = [Job("main", pat, lvl, d, 0.0, s)
           for pat in PATTERNS for lvl in INTENSITY for d in DISPATCHERS for s in range(seeds)]
    out += [Job("fairness", pat, FAIRNESS_INTENSITY, "least_overall_time", float(w), s)
            for pat in PATTERNS for w in FAIRNESS_W for s in range(seeds)]
    return out


def requests_for(job: Job):
    # Seeded by the condition, not the dispatcher, so every dispatcher sees the same passengers (a paired comparison).
    return traffic(job.pattern, INTENSITY[job.intensity], HORIZON, CFG.n_floors,
                   seed=f"{job.pattern}-{job.intensity}-{job.seed}")


def run_job(job: Job) -> tuple[dict, list[int]]:
    """One simulation. Returns its CSV row and every passenger's wait (for the box plots)."""
    sim = build_simulation(CFG, requests_for(job), job.dispatcher, fairness=job.fairness)
    sim.run()
    ps = sim.passengers
    waits = sorted(p.wait for p in ps)
    totals = sorted(p.total for p in ps)
    rush = [p.wait for p in ps if is_rush(job.pattern, p.source, p.dest)]
    few = [p.wait for p in ps if not is_rush(job.pattern, p.source, p.dest)]
    row = {
        **asdict(job), "rate": INTENSITY[job.intensity],
        "passengers": len(ps), "ticks": len(sim.records), "overflowed": sum(p.overflowed for p in ps),
        "wait_avg": st.mean(waits), "wait_median": st.median(waits), "wait_p95": percentile(waits, 95),
        "wait_max": waits[-1],
        "total_avg": st.mean(totals), "total_p95": percentile(totals, 95), "total_max": totals[-1],
        "ideal_avg": st.mean(p.ideal_total for p in ps),
        "rush_wait_avg": st.mean(rush) if rush else "", "few_wait_avg": st.mean(few) if few else "",
    }
    return row, waits


def _mean_ci(xs: list[float]) -> tuple[float, float]:
    """Mean and the half-width of its 95% confidence interval (normal approximation, fine for 30 seeds)."""
    m = st.mean(xs)
    return m, (1.96 * st.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0)


def aggregate(rows: list[dict], waits: list[list[int]]) -> list[dict]:
    """One record per condition: run-level metrics averaged over seeds (with 95% CI) and pooled box-plot numbers."""
    groups: dict[tuple, list[int]] = {}
    for i, r in enumerate(rows):
        groups.setdefault((r["sweep"], r["pattern"], r["intensity"], r["dispatcher"], r["fairness"]), []).append(i)
    out = []
    for (sweep, pattern, intensity, dispatcher, fairness), idx in groups.items():
        rec = {"sweep": sweep, "pattern": pattern, "intensity": intensity, "dispatcher": dispatcher,
               "fairness": fairness, "runs": len(idx)}
        for k in ("wait_avg", "wait_median", "wait_p95", "wait_max", "total_avg", "total_p95", "total_max",
                  "ideal_avg", "rush_wait_avg", "few_wait_avg", "passengers", "ticks"):
            vals = [rows[i][k] for i in idx if rows[i][k] != ""]
            if vals:
                rec[k], rec[k + "_ci"] = (round(v, 2) for v in _mean_ci(vals))
        pooled = sorted(w for i in idx for w in waits[i])
        rec["box"] = {"p5": percentile(pooled, 5), "q1": percentile(pooled, 25), "median": percentile(pooled, 50),
                      "q3": percentile(pooled, 75), "p95": percentile(pooled, 95), "max": pooled[-1],
                      "mean": round(st.mean(pooled), 2), "n": len(pooled)}
        out.append(rec)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--out", default="report/data")
    ap.add_argument("--workers", type=int, default=None, help="processes (default: one per CPU)")
    args = ap.parse_args(argv)

    todo = jobs(args.seeds)
    print(f"{len(todo)} runs on {args.workers or 'all'} CPUs ...", flush=True)
    start = time.time()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run_job, todo, chunksize=4))
    rows = [r for r, _ in results]
    waits = [w for _, w in results]
    print(f"done in {time.time() - start:.0f}s", flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "sweep_runs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in rows)
    data = {
        "building": {"floors": CFG.n_floors, "cars": CFG.n_cars, "capacity": CFG.capacity},
        "horizon": HORIZON, "seeds": args.seeds, "intensity": INTENSITY, "patterns": list(PATTERNS),
        "dispatchers": list(DISPATCHERS), "fairness_w": list(FAIRNESS_W), "fairness_intensity": FAIRNESS_INTENSITY,
        "conditions": aggregate(rows, waits),
    }
    (out / "sweep_data.js").write_text("// Generated by `python -m elevator_sim.sweep`. Do not edit.\n"
                                       f"window.SWEEP = {json.dumps(data, indent=1)};\n")
    print(f"wrote {out / 'sweep_runs.csv'} and {out / 'sweep_data.js'}")


if __name__ == "__main__":
    main()
