"""Dispatchers: which car gets a new passenger. A Strategy, with a Template Method skeleton.

Every dispatcher works the same way:  capacity check -> score each car -> lowest score wins -> tie goes to lowest id.
The capacity check asks: is there a seat for me on every leg of my ride, counting seats already promised to others?
The base class owns that skeleton (`assign`). An algorithm only writes `score()`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar

from ..model import Car, Passenger
from .capacity import has_room
from .context import DispatchContext


@dataclass(frozen=True)
class Assignment:
    """A decision, not an action: Simulation applies it."""

    car: Car
    overflowed: bool     # True when no car had room, so the passenger had to go on a car's later trip


class Dispatcher(ABC):
    name: ClassVar[str]
    description: ClassVar[str] = ""
    # True if the constructor takes a `fairness` weight (only least overall time does). The factory, CLI and web app
    # read it to offer the knob only where it means something.
    has_fairness: ClassVar[bool] = False

    def assign(self, p: Passenger, cars: Sequence[Car], ctx: DispatchContext) -> Assignment:
        """Template method: the same skeleton for every algorithm. Must not mutate cars or the passenger."""
        feasible = [c for c in cars if has_room(c, p, ctx)]
        candidates = feasible or list(cars)           # every car fully booked: p overflows
        best = min(candidates, key=lambda c: (self.score(c, p, ctx), c.id))
        self.on_assigned(best, p, cars)
        return Assignment(car=best, overflowed=not feasible)

    @abstractmethod
    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        """Lower is better. The only thing an algorithm has to define."""

    def on_assigned(self, car: Car, p: Passenger, cars: Sequence[Car]) -> None:
        """Optional hook for dispatchers that keep their own state (round robin's pointer)."""
