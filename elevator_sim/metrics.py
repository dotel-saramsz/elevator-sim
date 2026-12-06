"""Summary statistics. Pure functions over finished passengers and the trace; nothing here is stored during the run."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from .config import SimConfig
from .events import EventKind, TickRecord
from .model import Passenger, PassengerState


@dataclass(frozen=True)
class Stat:
    min: float
    avg: float
    p95: float
    max: float

    @staticmethod
    def of(values: Sequence[float]) -> Stat | None:
        if not values:
            return None
        xs = sorted(values)
        return Stat(min=xs[0], avg=sum(xs) / len(xs), p95=percentile(xs, 95), max=xs[-1])


def percentile(sorted_xs: Sequence[float], q: float) -> float:
    """Nearest-rank percentile: the smallest value with at least q% of the data at or below it."""
    rank = max(1, math.ceil(q / 100 * len(sorted_xs)))
    return sorted_xs[rank - 1]


@dataclass
class Summary:
    run: dict                       # dispatcher / capacity check / controller names + config
    passengers: int
    delivered: int
    ticks: int                      # number of ticks simulated (positions.csv rows)
    wait: Stat | None
    total: Stat | None
    ideal_total: Stat | None
    overflowed: int                 # requested when every car was fully booked
    car_full_events: int            # doors opened with no seat for someone (a symptom; only under overload)
    observations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def summarize(passengers: Sequence[Passenger], records: Sequence[TickRecord], cfg: SimConfig, run: dict) -> Summary:
    done = [p for p in passengers if p.state is PassengerState.DONE]
    waits = [p.wait for p in done]
    totals = [p.total for p in done]
    ideals = [p.ideal_total(cfg.stop_ticks) for p in done]
    car_full = sum(1 for r in records for e in r.events if e.kind is EventKind.CAR_FULL)

    s = Summary(
        run=run,
        passengers=len(passengers),
        delivered=len(done),
        ticks=len(records),
        wait=Stat.of(waits),
        total=Stat.of(totals),
        ideal_total=Stat.of(ideals),
        overflowed=sum(1 for p in passengers if p.overflowed),
        car_full_events=car_full,
    )
    s.observations = _observations(s, done)
    return s


def _observations(s: Summary, done: Sequence[Passenger]) -> list[str]:
    """A few rule-based sentences for the spec's "notable observations"."""
    if not done or s.wait is None or s.total is None or s.ideal_total is None:
        return []
    obs = []
    worst = max(done, key=lambda p: (p.wait, -p.request_time))
    obs.append(f"Longest wait: {worst.wait} ticks ({worst.id}, floor {worst.source}->{worst.dest}, "
               f"requested at t={worst.request_time}).")
    if s.wait.avg > 0 and s.wait.p95 >= 2.5 * s.wait.avg:
        obs.append(f"Wait has a long tail: p95 ({s.wait.p95:g}) is {s.wait.p95 / s.wait.avg:.1f}x the average "
                   f"({s.wait.avg:.1f}).")
    overhead = s.total.avg - s.ideal_total.avg
    if s.total.avg > 0:
        obs.append(f"On average a trip took {overhead:.1f} ticks longer than its ideal total "
                   f"({overhead / s.total.avg:.0%} of the average total is waiting and sharing).")
    if s.overflowed:
        obs.append(f"{s.overflowed} passengers requested when every car was fully booked (demand exceeded capacity).")
    if s.car_full_events:
        obs.append(f"Doors opened with no seat for someone {s.car_full_events} times.")
    return obs


def format_summary(s: Summary) -> str:
    r = s.run
    lines = [
        f"Run: dispatcher={r['dispatcher']} capacity_check={r['capacity_check']} controller={r['controller']} | "
        f"{r['n_floors']} floors, {r['n_cars']} car{'s' if r['n_cars'] != 1 else ''}, "
        f"capacity {r['capacity']}, stop={r['stop_ticks']} tick{'s' if r['stop_ticks'] != 1 else ''}",
        f"Passengers: {s.delivered}/{s.passengers} delivered   Ticks simulated: {s.ticks}",
        "",
        f"{'':<14}{'min':>7}{'avg':>8}{'p95':>7}{'max':>7}",
    ]
    for label, stat in (("Wait", s.wait), ("Total", s.total), ("Ideal total", s.ideal_total)):
        if stat is None:
            lines.append(f"{label:<14}{'-':>7}{'-':>8}{'-':>7}{'-':>7}")
        else:
            lines.append(f"{label:<14}{stat.min:>7g}{stat.avg:>8.1f}{stat.p95:>7g}{stat.max:>7g}")
    lines.append("(Ideal total = a private car already waiting at the passenger's floor; ideal wait is 0.)")
    lines += ["", f"Overflowed passengers: {s.overflowed}   (requested when every car was already fully booked)"]
    if s.observations:
        lines += ["", "Observations:"] + [f"- {o}" for o in s.observations]
    return "\n".join(lines) + "\n"
