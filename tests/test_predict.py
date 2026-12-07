"""The stop walk (predict.py) must predict exactly what the real tick loop does when no new requests arrive."""

import copy

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.predict import walk_stops

from .helpers import random_requests, sim


@pytest.mark.parametrize("dispatcher", ["round_robin", "nearest_car"])
@pytest.mark.parametrize("check", ["conservative", "none"])
@pytest.mark.parametrize("seed", range(25))
def test_walk_equals_the_real_run_once_requests_stop(dispatcher, check, seed):
    n_cars, capacity = 1 + seed % 3, 1 + seed % 4
    reqs = random_requests(seed, n=12 + seed, floors=12, horizon=15)
    s = sim(reqs, dispatcher=dispatcher, capacity_check=check, n_floors=12, n_cars=n_cars, capacity=capacity)
    last = max(r.time for r in reqs)
    while s.t <= last:                                   # every request has now arrived and been assigned
        s.step()
    t0 = s.t
    forecasts = {car.id: walk_stops(car, s.cfg, s.controller, t0) for car in s.cars}
    before = copy.deepcopy(s.cars)
    s.run()

    for car in before:
        forecast = forecasts[car.id]
        mine = [p for p in s.passengers if p.car_id == car.id and (p.get_off_time is None or p.get_off_time >= t0)]
        assert {p.id: p.board_time for p in mine} == {pid: forecast.board[pid] for pid in (p.id for p in mine)}
        assert {p.id: p.get_off_time for p in mine} == {pid: forecast.get_off[pid] for pid in (p.id for p in mine)}


def test_walk_does_not_touch_the_real_car():
    car = Car(0, 3, Direction.UP)
    car.riders = [Passenger(Request(0, "a", 1, 6), car_id=0, board_time=0)]
    car.assigned = [Passenger(Request(1, "b", 5, 8), car_id=0)]
    snapshot = repr(copy.deepcopy(car))
    walk_stops(car, SimConfig(n_floors=8), LookController(), 4, new_passenger=Passenger(Request(4, "c", 4, 7)))
    assert repr(car) == snapshot


def test_walk_with_a_new_passenger():
    # At 3 heading up with a rider to 6. c asks at t=4 for 4 -> 7: stop at 4 (t=5), 6 (t=8), 7 (t=10).
    car = Car(0, 3, Direction.UP)
    car.riders = [Passenger(Request(0, "a", 1, 6), car_id=0, board_time=0)]
    forecast = walk_stops(car, SimConfig(n_floors=8), LookController(), 4, new_passenger=Passenger(Request(4, "c", 4, 7)))
    assert forecast.board == {"a": 0, "c": 5}
    assert forecast.get_off == {"a": 8, "c": 10}
    assert forecast.max_load == 2 and forecast.end == 11           # a and c ride together from 4 to 6
