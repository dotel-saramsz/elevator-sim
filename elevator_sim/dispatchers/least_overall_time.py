"""Least overall time (ladder step L6), a.k.a. marginal cost: the car where adding you costs everyone the least.

Score = your time to destination (ETD) + the delay you add to everyone already on that car (riders and passengers
waiting for it). Your pickup and drop-off are extra stops, and each stop costs a tick to everyone still riding or
waiting further along. That equals the change in the sum of everyone's predicted total time on that car, with you
minus without you, which is why the literature calls it marginal cost.

Two stop walks per car (with and without you); LOOK fixes the stop order, so nothing is searched: the cost is linear
in the number of cars. It's the cheapest-insertion heuristic from vehicle routing.

Fairness knob w (default 0): each passenger's cost is T + w * T^2, T = their predicted total time (from their request
to getting off). w = 0 is plain least overall time. With w > 0, a tick added to someone whose trip is already long costs
more than a tick added to someone whose trip is short, so the long trips get protected. T counts from the request, so
people who have already waited a long time weigh more (a built-in form of aging).
"""

from __future__ import annotations

from ..model import Car, Passenger
from ..predict import walk_stops
from ..registry import register_dispatcher
from .base import Dispatcher
from .capacity import CapacityPolicy
from .context import DispatchContext


@register_dispatcher
class LeastOverallTimeDispatcher(Dispatcher):
    name = "least_overall_time"
    description = ("The car where adding you costs everyone the least: your time to destination plus the delay your "
                   "stops add for everyone already on that car (a.k.a. marginal cost). Fairness w > 0 makes long trips "
                   "weigh more: each person costs T + w * T^2.")
    has_fairness = True

    def __init__(self, capacity: CapacityPolicy, fairness: float = 0.0):
        super().__init__(capacity)
        if fairness < 0:
            raise ValueError("fairness must be >= 0")
        self.fairness = fairness

    def cost(self, total: int) -> float:
        """One passenger's cost for a predicted total time (ticks from request to getting off)."""
        return total + self.fairness * total * total

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        with_p = walk_stops(car, ctx.cfg, ctx.controller, ctx.t, new_passenger=p)
        without_p = walk_stops(car, ctx.cfg, ctx.controller, ctx.t)
        yours = self.cost(with_p.get_off[p.id] - p.request_time)          # w = 0: your ETD (you asked at ctx.t)
        added_to_others = sum(self.cost(with_p.get_off[q.id] - q.request_time)
                              - self.cost(without_p.get_off[q.id] - q.request_time)
                              for q in car.riders + car.assigned)          # w = 0: the delay you add to them
        return yours + added_to_others
