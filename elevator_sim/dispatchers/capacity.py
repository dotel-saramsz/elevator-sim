"""Capacity check: is there a seat for me on every leg of my ride, counting seats already promised to others?

Walk the car's planned stops with the new passenger added, and check the load on every leg is within capacity.
A seat freed before you board counts for you, so a car that looks full right now can still take you. A seat promised
to someone picked up during your ride counts against you, even if it's empty now.
Mechanics enforces capacity again at the doors, always.
"""

from __future__ import annotations

import dataclasses

from ..model import Car, Passenger
from ..predict import walk_stops
from .context import DispatchContext


def has_room(car: Car, p: Passenger, ctx: DispatchContext) -> bool:
    # Walk in a building where the car can hold everyone it knows about: nobody is refused at the doors and LOOK skips
    # no pickup, so the walk's max_load is the true peak. Only people already known are counted, never future requests.
    headcount = len(car.riders) + len(car.assigned) + 1
    cfg_everyone_fits = dataclasses.replace(ctx.cfg, capacity=headcount)
    forecast = walk_stops(car, cfg_everyone_fits, ctx.controller, ctx.t, new_passenger=p)
    return forecast.max_load <= ctx.cfg.capacity
