"""Simulation settings. Frozen so a running simulation can't have its rules changed under it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SimConfig:
    n_floors: int = 10          # floors are numbered 1..n_floors
    n_cars: int = 1
    capacity: int = 8           # max riders per car
    stop_ticks: int = 1         # ticks a car spends with its doors open at each stop
    start_floor: int = 1        # every car starts here, idle
    max_ticks: int = 100_000    # safety net: a run longer than this is treated as a bug (starvation guard)

    def __post_init__(self) -> None:
        if self.n_floors < 2:
            raise ValueError("n_floors must be at least 2")
        if self.n_cars < 1:
            raise ValueError("n_cars must be at least 1")
        if self.capacity < 1:
            raise ValueError("capacity must be at least 1")
        if self.stop_ticks < 1:
            raise ValueError("stop_ticks must be at least 1")
        if not 1 <= self.start_floor <= self.n_floors:
            raise ValueError(f"start_floor must be within 1..{self.n_floors}")
        if self.max_ticks < 1:
            raise ValueError("max_ticks must be at least 1")
