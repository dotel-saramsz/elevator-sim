"""Shortest ETD (ladder step L5): the car that gets you to your floor soonest, in ticks.

ETD = estimated time to destination: shortest ETA's pickup time plus your ride. A car that picks you up first but
makes 4 drop-offs before your floor loses to one that arrives a bit later and takes you straight there.
Still selfish: only your own time counts, not the delay your stops add for everyone else on that car
(that's least overall time, L6).
"""

from __future__ import annotations

from ..model import Car, Passenger
from ..predict import walk_stops
from ..registry import register_dispatcher
from .base import Dispatcher
from .context import DispatchContext


@register_dispatcher
class ShortestEtdDispatcher(Dispatcher):
    name = "shortest_etd"
    description = ("The car that gets you to your floor soonest: pickup time plus your ride, from each car's planned "
                   "stops with you added. Ignores the delay you add for others.")

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        forecast = walk_stops(car, ctx.cfg, ctx.controller, ctx.t, new_passenger=p)   # the real capacity
        return forecast.get_off[p.id] - ctx.t                                          # ticks until p gets off
