"""Capacity checks: "does this car have room for this passenger?" A Strategy, injected into every dispatcher
(lives in dispatchers/ because only dispatchers use it).

This is the assignment-time check. Mechanics separately enforces capacity at boarding, always.
"""

from __future__ import annotations

import dataclasses
from abc import ABC, abstractmethod
from typing import ClassVar

from .context import DispatchContext
from ..model import Car, Passenger
from ..predict import walk_stops
from ..registry import register_capacity_check


class CapacityPolicy(ABC):
    name: ClassVar[str]
    description: ClassVar[str] = ""
    # Suffix on the dispatcher in run folder names: round_robin_C (conservative), round_robin_N (none). The precise
    # (projected) check gets none, so its runs read as the plain dispatcher name.
    tag: ClassVar[str] = ""

    @abstractmethod
    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool: ...


@register_capacity_check
class NoCheck(CapacityPolicy):
    name = "none"
    tag = "N"
    description = "Every car always counts as having room (shows what goes wrong without a check)."

    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool:
        return True


@register_capacity_check
class Conservative(CapacityPolicy):
    name = "conservative"
    tag = "C"
    description = ("Counts every seat already promised: riders plus assigned passengers still waiting. Full when that "
                   "reaches capacity. Simple and safe, but it ignores people who get off before you board.")

    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool:
        return car.committed < ctx.cfg.capacity


@register_capacity_check
class Projected(CapacityPolicy):
    name = "projected"
    tag = ""
    description = ("Projects the car's load on every leg of its planned route (its riders and assigned passengers, "
                   "plus you). Room if no leg goes over capacity. Unlike conservative, it counts people who get off "
                   "before you board.")

    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool:
        # Walk the car's planned stops with p added, in a building where the car can hold everyone it knows about:
        # nobody is refused at the doors and LOOK skips no pickup, so the walk's max_load is the true peak load.
        # Only people already known are counted, never future requests. The real config is untouched (frozen).
        headcount = len(car.riders) + len(car.assigned) + 1
        cfg_everyone_fits = dataclasses.replace(ctx.cfg, capacity=headcount)
        forecast = walk_stops(car, cfg_everyone_fits, ctx.controller, ctx.t, new_passenger=p)
        return forecast.max_load <= ctx.cfg.capacity
