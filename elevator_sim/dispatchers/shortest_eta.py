"""Shortest ETA (ladder step L4): the car that picks you up soonest, in ticks.

Same question as nearest car ("who reaches you first?"), but measured in time instead of floors, by walking the car's
planned stops with you added (predict.walk_stops). So it counts what nearest car can't:
  - stops on the way (1 tick each),
  - where waiting passengers are going (boarding them can stretch the sweep),
  - a full car that has to come back for you on a later sweep.
Selfish: only your pickup time counts, not your ride or the delay you add for others (that's marginal cost, L5).
"""

from __future__ import annotations

from ..model import Car, Passenger
from ..predict import walk_stops
from ..registry import register_dispatcher
from .base import Dispatcher
from .context import DispatchContext


@register_dispatcher
class ShortestEtaDispatcher(Dispatcher):
    name = "shortest_eta"
    description = ("The car that picks you up soonest, in ticks: walks each car's planned stops with you added, so "
                   "stops on the way count. Ignores your ride time and the delay you add for others.")

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        forecast = walk_stops(car, ctx.cfg, ctx.controller, ctx.t, new_passenger=p)   # the real capacity
        return forecast.board[p.id] - ctx.t                                            # ticks until p boards
