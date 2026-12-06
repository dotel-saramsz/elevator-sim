"""Rules that must hold after every tick, whatever the algorithms do. Checked by Simulation; a failure is a bug."""

from __future__ import annotations

from collections.abc import Sequence

from .config import SimConfig
from .model import Car


class InvariantError(AssertionError):
    pass


def check_tick(cars: Sequence[Car], floors_before: Sequence[int], t: int, cfg: SimConfig) -> None:
    for car, before in zip(cars, floors_before):
        where = f"t={t} {car.name}"
        if not 1 <= car.floor <= cfg.n_floors:
            raise InvariantError(f"{where}: floor {car.floor} outside 1..{cfg.n_floors}")
        if abs(car.floor - before) > 1:
            raise InvariantError(f"{where}: moved {before}->{car.floor}, more than one floor in a tick")
        if car.load > cfg.capacity:
            raise InvariantError(f"{where}: load {car.load} exceeds capacity {cfg.capacity}")
        for p in car.riders:
            if p.car_id != car.id:
                raise InvariantError(f"{where}: {p.id} is riding a car it wasn't assigned to")
            if p.board_time is None or p.board_time < p.request_time:
                raise InvariantError(f"{where}: {p.id} boarded before requesting")
        for p in car.assigned:
            if p.car_id != car.id or p.board_time is not None:
                raise InvariantError(f"{where}: {p.id} is in the wrong waiting list")
