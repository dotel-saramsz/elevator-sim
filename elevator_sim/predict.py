"""The stop walk: a car's future, stop by stop, on a copy of the car.

    walk_stops(car, cfg, controller, t, new_passenger=p) -> Forecast

Repeatedly ask the controller for the car's next stop, jump straight there (t += floors travelled), open the doors with
the real mechanics.open_doors, and count 1 tick for the stop. It loops over stops, never ticks, and touches nothing
real: the car and its passengers are deep-copied. With no new requests, it predicts exactly what the real tick loop
will do (see the equivalence test in tests/test_predict.py), because both use the same next_stop and open_doors.

Who reads what:
- Shortest ETA, shortest ETD and least overall time: board / get_off times, walking with the real capacity. A full
  car can't board someone, so it comes back for them on a later sweep, and their board time includes that.
- The capacity check (is there a seat for me on every leg of my ride, counting seats already promised to others?):
  max_load, walking with a capacity that fits everyone (see dispatchers/capacity.py).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

from . import mechanics
from .config import SimConfig
from .controllers.base import CarController
from .model import Car, Passenger


@dataclass
class Forecast:
    board: dict[str, int] = field(default_factory=dict)     # passenger id -> predicted tick they board
    get_off: dict[str, int] = field(default_factory=dict)   # passenger id -> predicted tick they get off
    max_load: int = 0                                        # most people on board at once, on any leg of the route
    end: int = 0                                             # tick after the car's last stop


def walk_stops(car: Car, cfg: SimConfig, controller: CarController, t: int,
               new_passenger: Passenger | None = None) -> Forecast:
    """Predict the car's remaining stops from tick t (the tick in which it acts next). `new_passenger` is the request
    being dispatched: if given, the walk treats it as assigned to this car ("what if this car took p?").
    Reads the car, never changes it."""
    c = copy.deepcopy(car)
    if new_passenger is not None:
        p = copy.deepcopy(new_passenger)
        p.car_id = c.id
        c.assigned.append(p)
    everyone = c.riders + c.assigned
    out = Forecast(max_load=c.load)

    # The walk ends on its own: it runs on a copy, so no new requests arrive, and every stop drops someone off or
    # boards someone (a full car doesn't target pickups, so it never stops for nobody). Everyone boards once and gets
    # off once, so there are at most 2 stops per passenger. max_stops is only a safety net: if a bug ever made a stop
    # do nothing, the walk would repeat it forever; this turns that hang into a clear error.
    max_stops = 2 * len(everyone)
    stops = 0
    while (stop := controller.next_stop(c, cfg)) is not None:
        stops += 1
        if stops > max_stops:
            raise RuntimeError(f"stop walk for {car.name} passed {max_stops} stops; this is a bug")
        t += abs(stop.floor - c.floor)                # jump straight there: 1 tick per floor
        c.floor = stop.floor
        c.direction = stop.direction                  # turnarounds flip here, before anyone boards (as in mechanics)
        mechanics.open_doors(c, t, cfg)               # moves people between c.assigned and c.riders; stamps their times
        out.max_load = max(out.max_load, c.load)      # the load on the leg that starts here
        t += 1                                        # the stop itself: 1 tick

    for p in everyone:                                # riders already on board keep their real board time
        if p.board_time is not None:
            out.board[p.id] = p.board_time
        if p.get_off_time is not None:
            out.get_off[p.id] = p.get_off_time
    out.end = t
    return out

