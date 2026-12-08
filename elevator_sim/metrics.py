"""Summary statistics. Pure functions over finished passengers and the trace; nothing here is stored during the run."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from .events import TickRecord
from .model import Passenger, PassengerState, car_name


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


@dataclass(frozen=True)
class CarStat:
    """How the work was split: one car's share of the riders and of the run."""

    car_id: int
    car: str
    riders: int          # passengers assigned to this car
    busy_pct: float      # share of the run's ticks the car was moving or stopped (not idle), 0-100


@dataclass
class Summary:
    run: dict                       # dispatcher and controller names + config
    passengers: int
    delivered: int
    ticks: int                      # number of ticks simulated (positions.csv rows)
    wait: Stat | None
    total: Stat | None
    ideal_total: Stat | None
    overflowed: int                 # requested when every car was fully booked
    cars: list[CarStat] = field(default_factory=list)
    observations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def summarize(passengers: Sequence[Passenger], records: Sequence[TickRecord], run: dict) -> Summary:
    done = [p for p in passengers if p.state is PassengerState.DONE]
    waits = [p.wait for p in done]
    totals = [p.total for p in done]
    ideals = [p.ideal_total for p in done]

    s = Summary(
        run=run,
        passengers=len(passengers),
        delivered=len(done),
        ticks=len(records),
        wait=Stat.of(waits),
        total=Stat.of(totals),
        ideal_total=Stat.of(ideals),
        overflowed=sum(1 for p in passengers if p.overflowed),
        cars=_car_stats(passengers, records),
    )
    s.observations = _observations(s, done)
    return s


def _car_stats(passengers: Sequence[Passenger], records: Sequence[TickRecord]) -> list[CarStat]:
    if not records:
        return []
    out = []
    for frame in records[0].cars:
        i = frame.car_id
        busy = sum(1 for r in records for c in r.cars if c.car_id == i and c.action != "IDLE")
        out.append(CarStat(car_id=i, car=car_name(i), riders=sum(1 for p in passengers if p.car_id == i),
                           busy_pct=100 * busy / len(records)))
    return out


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
    if len(s.cars) > 1:
        most = max(s.cars, key=lambda c: c.busy_pct)
        least = min(s.cars, key=lambda c: c.busy_pct)
        if most.busy_pct - least.busy_pct >= 20:
            obs.append(f"Work was uneven across cars: {most.car} was busy {most.busy_pct:.0f}% of the time, "
                       f"{least.car} only {least.busy_pct:.0f}%.")
    if s.overflowed:
        who = "passenger" if s.overflowed == 1 else "passengers"
        obs.append(f"{s.overflowed} {who} requested when every car was fully booked (demand exceeded capacity).")
    return obs


def _fairness(run: dict) -> str:
    return f" fairness={run['fairness']:g}" if run.get("fairness") else ""


def format_summary(s: Summary) -> str:
    r = s.run
    lines = [
        f"Run: dispatcher={r['dispatcher']}{_fairness(r)} "
        f"controller={r['controller']} | "
        f"{r['n_floors']} floors, {r['n_cars']} car{'s' if r['n_cars'] != 1 else ''}, "
        f"capacity {r['capacity']}",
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
    if s.cars:
        split = "   ".join(f"{c.car} {c.riders}, {c.busy_pct:.0f}%" for c in s.cars)
        lines += ["", f"Cars (riders, % of time busy):  {split}"]
    lines += ["", f"Overflowed passengers: {s.overflowed}   (requested when every car was already fully booked)"]
    if s.observations:
        lines += ["", "Observations:"] + [f"- {o}" for o in s.observations]
    return "\n".join(lines) + "\n"
