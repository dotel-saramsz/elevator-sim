"""Phase 1 placeholder: a one-car building has nothing to decide."""

from __future__ import annotations

from collections.abc import Sequence

from ..context import DispatchContext
from ..model import Car, Passenger
from .base import Assignment, Dispatcher


class OnlyCarDispatcher(Dispatcher):
    name = "only_car"

    def assign(self, p: Passenger, cars: Sequence[Car], ctx: DispatchContext) -> Assignment:
        if len(cars) != 1:
            raise ValueError("the only_car dispatcher needs exactly one car")
        return super().assign(p, cars, ctx)

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        return 0.0
