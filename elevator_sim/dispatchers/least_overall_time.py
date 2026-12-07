"""Least overall time (ladder step L6), a.k.a. marginal cost: the car where adding you costs everyone the least.

Score = your time to destination (ETD) + the delay you add to everyone already on that car (riders and passengers
waiting for it). Your pickup and drop-off are extra stops, and each stop costs a tick to everyone still riding or
waiting further along. That equals the change in the sum of everyone's predicted total time on that car, with you
minus without you, which is why the literature calls it marginal cost.

Two stop walks per car (with and without you); LOOK fixes the stop order, so nothing is searched: the cost is linear
in the number of cars. It's the cheapest-insertion heuristic from vehicle routing.
"""

from __future__ import annotations

from ..model import Car, Passenger
from ..predict import walk_stops
from ..registry import register_dispatcher
from .base import Dispatcher
from .context import DispatchContext


@register_dispatcher
class LeastOverallTimeDispatcher(Dispatcher):
    name = "least_overall_time"
    description = ("The car where adding you costs everyone the least: your time to destination plus the delay your "
                   "stops add for everyone already on that car (a.k.a. marginal cost).")

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        with_p = walk_stops(car, ctx.cfg, ctx.controller, ctx.t, new_passenger=p)
        without_p = walk_stops(car, ctx.cfg, ctx.controller, ctx.t)
        your_etd = with_p.get_off[p.id] - ctx.t
        delay_to_others = sum(with_p.get_off[q.id] - without_p.get_off[q.id] for q in car.riders + car.assigned)
        return your_etd + delay_to_others
