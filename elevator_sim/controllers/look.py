"""LOOK: keep going while there's work ahead, then turn around. The classic "collective control" elevator.

The single home of the LOOK logic. The real run asks it every tick and moves one floor toward the answer;
the stop walk (Phase 4) asks it once per stop and jumps straight there.
"""

from __future__ import annotations

from ..config import SimConfig
from ..model import Car, Direction, Stop
from ..registry import register_controller
from .base import CarController


@register_controller
class LookController(CarController):
    name = "look"
    description = "Keep going while there's work ahead, then turn around."

    def next_stop(self, car: Car, cfg: SimConfig) -> Stop | None:
        drops = {p.dest for p in car.riders}
        # Full-car rule: a full car doesn't target pickups, so it never opens its doors for nobody.
        pickups = [(p.source, p.direction) for p in car.assigned] if car.load < cfg.capacity else []
        if not drops and not pickups:
            return None

        d = car.direction if car.direction is not Direction.IDLE else _initial_direction(car, drops, pickups)

        for _ in range(2):                                   # current direction, then the reverse
            def ahead(floor: int) -> bool:                    # "ahead" includes the current floor
                return (floor - car.floor) * d >= 0

            # a) Work ahead that fits the current sweep: a drop-off, or a pickup heading our way. Nearest first.
            same = [f for f in drops if ahead(f)] + [f for f, pd in pickups if pd == d and ahead(f)]
            if same:
                return Stop(min(same, key=lambda f: abs(f - car.floor)), d)

            # b) Only pickups heading the other way are ahead: go to the farthest one and turn around there.
            other = [f for f, pd in pickups if pd != d and ahead(f)]
            if other:
                return Stop(max(other, key=lambda f: abs(f - car.floor)), Direction(-d))

            d = Direction(-d)                                # nothing ahead at all: reverse
        return None   # unreachable when there are targets, kept for safety


def _initial_direction(car: Car, drops: set[int], pickups: list[tuple[int, Direction]]) -> Direction:
    """An idle car heads toward its nearest target. A pickup right here sets the direction to theirs."""
    targets = [(abs(f - car.floor), f, None) for f in drops] + [(abs(f - car.floor), f, pd) for f, pd in pickups]
    _, floor, pickup_dir = min(targets, key=lambda x: (x[0], x[1]))
    if floor == car.floor:
        return pickup_dir if pickup_dir is not None else Direction.UP
    return Direction.UP if floor > car.floor else Direction.DOWN
