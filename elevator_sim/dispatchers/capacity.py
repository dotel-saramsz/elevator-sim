"""Capacity checks: "does this car have room for this passenger?" A Strategy, injected into every dispatcher
(lives in dispatchers/ because only dispatchers use it).

This is the assignment-time check. Mechanics separately enforces capacity at boarding, always.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from .context import DispatchContext
from ..model import Car, Passenger
from ..registry import register_capacity_check


class CapacityPolicy(ABC):
    name: ClassVar[str]
    description: ClassVar[str] = ""
    # Suffix on the dispatcher in run folder names: round_robin_C (committed), round_robin_N (none). The precise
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
class Committed(CapacityPolicy):
    name = "committed"
    tag = "C"
    description = ("Fully booked = riders + assigned-and-waiting reaches capacity. Simple and safe, but conservative: "
                   "it ignores people who get off before you board.")

    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool:
        return car.committed < ctx.cfg.capacity
