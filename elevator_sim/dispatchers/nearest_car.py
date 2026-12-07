"""Nearest car (ladder step L2): the car that reaches you first, counting floors along its LOOK route as far as a
conventional (up/down button) system can see it.

Not |car - floor|: a car right next to you but heading away has to finish its sweep and come back.
What it knows: where cars are, which way they're heading, where riders get off, and where waiting passengers are.
What it doesn't: where waiting passengers are going (a conventional system learns that only once they're inside), and
stops on the way. Both come with shortest ETA (L4), which walks the real stops. A waiting passenger's destination
can stretch the sweep, but only if they board before the car reaches you, and that chains, so adding destinations
correctly means doing the stop walk (NOTES, 2026-12-07).
"""

from __future__ import annotations

from ..model import Car, Direction, Passenger
from ..registry import register_dispatcher
from .base import Dispatcher
from .context import DispatchContext


@register_dispatcher
class NearestCarDispatcher(Dispatcher):
    name = "nearest_car"
    description = ("The car that reaches you first, counting floors to the targets it knows (riders' destinations, "
                   "waiting passengers' floors): a car heading away finishes its sweep and comes back. Doesn't know "
                   "where waiting passengers will ride, and ignores stops on the way.")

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

    # Known targets: riders' destinations and waiting passengers' pickup floors (not where they're going; see above).
    targets = [flip * q.dest for q in car.riders] + [flip * q.source for q in car.assigned] + [c]
    top, low = max(targets), min(targets)                  # how far this sweep goes up / down
    m = min(low, s)                                        # where the car turns to come back up to s
    if d > 0 and c <= s:                                   # heading up toward s: on the way
        return s - c
    if d < 0:                                              # heading down: down to m, turn, up to s
        return (c - m) + (s - m)
    return (top - c) + (top - m) + (s - m)                 # heading up, already past s: up to top, down to m, up to s
