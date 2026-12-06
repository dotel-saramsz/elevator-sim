"""Round robin (ladder step L1): hand out cars in turn, ignoring where they are. The baseline."""

from __future__ import annotations

from collections.abc import Sequence

from ..context import DispatchContext
from ..model import Car, Passenger
from ..registry import register_dispatcher
from .base import Dispatcher


@register_dispatcher
class RoundRobinDispatcher(Dispatcher):
    name = "round_robin"
    description = "Cars take turns: E1, E2, E3, E1, ... skipping fully booked cars. Ignores position and direction."

    def __init__(self, capacity):
        super().__init__(capacity)
        self.next = 0          # whose turn it is

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        # Distance in the rotation from whoever's turn it is. With the capacity filter, this picks the next car
        # in line that has room.
        return (car.id - self.next) % ctx.cfg.n_cars

    def on_assigned(self, car: Car, p: Passenger, cars: Sequence[Car]) -> None:
        self.next = (car.id + 1) % len(cars)
