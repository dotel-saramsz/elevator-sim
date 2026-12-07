"""Nearest car (ladder step L2): the car that reaches you first, counting floors along its LOOK route.

Not |car - floor|: a car right next to you but heading away has to finish its sweep and come back.
Floors only: stops along the way aren't counted (that's what ETA adds in Phase 5).
"""

from __future__ import annotations

from ..model import Car, Direction, Passenger
from ..registry import register_dispatcher
from .base import Dispatcher
from .context import DispatchContext


@register_dispatcher
class NearestCarDispatcher(Dispatcher):
    name = "nearest_car"
    description = ("The car that reaches you first, counting floors along its route: a car heading away must finish "
                   "its sweep and come back. Ignores stops on the way.")

    def score(self, car: Car, p: Passenger, ctx: DispatchContext) -> float:
        return look_distance(car, p.source, p.direction)


def look_distance(car: Car, s: int, going: Direction) -> int:
    """Floors the car travels until it is at floor s heading `going` (NOTES §5).

    Written for a passenger going UP. A DOWN passenger is the same picture upside down, so we flip every floor
    (and the car's direction) by negating it, and reuse the same four cases.
    """
    flip = 1 if going is Direction.UP else -1
    c, s, d = flip * car.floor, flip * s, flip * int(car.direction)
    if d == 0:                                             # idle: straight there
        return abs(c - s)

    targets = [flip * q.dest for q in car.riders] + [flip * q.source for q in car.assigned] + [c]
    top, low = max(targets), min(targets)                  # how far this sweep goes up / down
    m = min(low, s)                                        # where the car turns to come back up to s
    if d > 0 and c <= s:                                   # heading up toward s: on the way
        return s - c
    if d < 0:                                              # heading down: down to m, turn, up to s
        return (c - m) + (s - m)
    return (top - c) + (top - m) + (s - m)                 # heading up, already past s: up to top, down to m, up to s
