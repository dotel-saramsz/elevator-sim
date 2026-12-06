"""Mechanics: the rules every car obeys, whatever the algorithms decide.

"Algorithms decide, mechanics enforce." This is the only module that moves cars and puts people in or out of them.

Who calls what:
    Simulation.step()   -> execute_tick(car, action, t, cfg)    # every car, every tick
                             -> open_doors(car, t, cfg)          # only on a STOP tick
    predict.walk_stops  -> open_doors(copy, t, cfg)             # (Phase 4) at each stop of the walk
"""

from __future__ import annotations

from .config import SimConfig
from .events import Event, EventKind
from .model import Action, ActionKind, Car, Direction


def execute_tick(car: Car, action: Action, t: int, cfg: SimConfig) -> list[Event]:
    """Exactly one tick of one car: move one floor, idle, or stop (open the doors)."""
    if action.kind is ActionKind.IDLE:
        car.direction = Direction.IDLE
        return []

    if action.kind is ActionKind.STOP:
        car.direction = action.direction          # turnarounds flip here, before anyone boards
        return open_doors(car, t, cfg)

    # MOVE
    if action.direction is Direction.IDLE:
        raise ValueError("MOVE needs a direction")
    events = _pass_events(car, action.direction, t, cfg)
    car.direction = action.direction
    car.floor += int(action.direction)
    if not 1 <= car.floor <= cfg.n_floors:
        raise RuntimeError(f"{car.name} moved out of the building to floor {car.floor}")
    return events


def open_doors(car: Car, t: int, cfg: SimConfig) -> list[Event]:
    """One door-opening at the car's current floor. No notion of ticks, so the stop walk can share it.

    1. Riders whose destination is this floor get off.
    2. This car's waiting passengers here who are heading the car's way get on, oldest request first,
       up to capacity. Anyone who doesn't fit stays assigned for the car's next pass
       (logged as PASS "car full" when the car leaves).
    """
    events: list[Event] = []

    staying = []
    for p in car.riders:
        if p.dest == car.floor:
            p.get_off_time = t
            events.append(Event(t, EventKind.GET_OFF, car.id, car.floor, p.id,
                                f"wait={p.wait} travel={p.travel} total={p.total} "
                                f"(ideal {p.ideal_total})"))
        else:
            staying.append(p)
    car.riders = staying

    here = [p for p in car.assigned if p.source == car.floor and p.direction == car.direction]
    here.sort(key=lambda p: p.request_time)   # stable: ties keep assignment order
    for p in here:
        if car.load >= cfg.capacity:
            break
        car.assigned.remove(p)
        p.board_time = t
        car.riders.append(p)
        events.append(Event(t, EventKind.BOARD, car.id, car.floor, p.id,
                            f"({p.source}->{p.dest}) wait={p.wait}"))
    return events


def _pass_events(car: Car, heading: Direction, t: int, cfg: SimConfig) -> list[Event]:
    """Log when a car leaves a floor where one of its own passengers is still waiting (useful when debugging)."""
    events = []
    for p in car.assigned:
        if p.source != car.floor:
            continue
        if p.direction != heading:
            why = f"heading {p.direction.label}, car heading {heading.label}"
        else:
            why = f"car full ({car.load}/{cfg.capacity})"
        events.append(Event(t, EventKind.PASS, car.id, car.floor, p.id, why))
    return events
