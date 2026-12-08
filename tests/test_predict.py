"""The stop walk (predict.py) must predict exactly what the real tick loop does when no new requests arrive."""

import copy

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.factory import build_simulation
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.predict import walk_stops
from elevator_sim.requests import random_requests


@pytest.mark.parametrize("seed", range(10))
def test_walk_matches_the_real_run(seed):
    reqs = random_requests(n=12 + seed, floors=12, horizon=15, seed=seed)
    s = build_simulation(SimConfig(n_floors=12, n_cars=1 + seed % 3, capacity=1 + seed % 4), reqs, "nearest_car")
    while s.t <= max(r.time for r in reqs):              # until every request has arrived and been assigned
        s.step()
    t0 = s.t
    forecasts = {car.id: walk_stops(car, s.cfg, s.controller, t0) for car in s.cars}
    s.run()
    for p in s.passengers:
        if p.get_off_time >= t0:                         # still in the system when the forecast was made
            assert forecasts[p.car_id].board[p.id] == p.board_time
            assert forecasts[p.car_id].get_off[p.id] == p.get_off_time


def test_walk_with_a_new_passenger_leaves_the_real_car_alone():
    # At 3 heading up with a rider to 6. c asks at t=4 for 4 -> 7: stops at 4 (t=5), 6 (t=8), 7 (t=10).
    car = Car(0, 3, Direction.UP)
    car.riders = [Passenger(Request(0, "a", 1, 6), car_id=0, board_time=0)]
    snapshot = repr(copy.deepcopy(car))
    forecast = walk_stops(car, SimConfig(n_floors=8), LookController(), 4,
                          new_passenger=Passenger(Request(4, "c", 4, 7)))
    assert forecast.board == {"a": 0, "c": 5}
    assert forecast.get_off == {"a": 8, "c": 10}
    assert forecast.max_load == 2                         # a and c ride together from 4 to 6
    assert repr(car) == snapshot
