"""Nearest car (L2): distance along the LOOK route, one test per row of the NOTES §5 table."""

from pathlib import Path

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import Committed, DispatchContext, NearestDispatcher
from elevator_sim.dispatchers.nearest import look_distance
from elevator_sim.factory import options
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.requests import read_requests

from .helpers import random_requests, sim

UP, DOWN, IDLE = Direction.UP, Direction.DOWN, Direction.IDLE


def car(floor, direction=IDLE, drops=(), pickups=()):
    """A car at `floor` heading `direction`, carrying riders to `drops` and assigned to pick up at `pickups`."""
    c = Car(0, floor, direction)
    c.riders = [Passenger(Request(0, f"r{i}", floor, d)) for i, d in enumerate(drops)]
    c.assigned = [Passenger(Request(0, f"a{i}", s, s + 1 if s < 9 else s - 1)) for i, s in enumerate(pickups)]
    return c


def test_idle_car_goes_straight_there():
    assert look_distance(car(2), 7, UP) == 5
    assert look_distance(car(7), 2, UP) == 5


def test_heading_up_toward_the_floor():
    assert look_distance(car(3, UP, drops=[9]), 6, UP) == 3


def test_heading_down_turns_at_the_lowest_target_then_comes_up():
    # at 6 heading down to 2: down 4, then up 3 to floor 5
    assert look_distance(car(6, DOWN, drops=[2]), 5, UP) == 4 + 3
    # passenger below the car's lowest target: the car turns at the passenger's floor instead
    assert look_distance(car(6, DOWN, drops=[4]), 2, UP) == 4


def test_heading_up_past_the_floor_finishes_the_sweep_first():
    # at 5 heading up to 8, passenger at 3 going up: up 3, down 5, up 0 (the car turns at 3)
    assert look_distance(car(5, UP, drops=[8]), 3, UP) == 3 + 5


def test_down_passengers_are_the_same_picture_upside_down():
    assert look_distance(car(7, DOWN, drops=[1]), 4, DOWN) == 3                  # on the way down
    assert look_distance(car(3, UP, drops=[6]), 5, DOWN) == 3 + 1                # up to 6, turn, down to 5
    assert look_distance(car(4, DOWN, drops=[2]), 6, DOWN) == 2 + 4 + 0          # down to 2, up to 6 (turn there)


def test_the_floor_10_trap():
    """Passenger at 10 going up. Car A is 1 floor away but heading down to 1; car B is at 2 heading up.
    |car - floor| picks A (1 vs 8). Along the route, A needs 17 floors and B needs 8, so nearest picks B."""
    a = car(9, DOWN, drops=[1])
    b = Car(1, 2, UP)
    b.riders = [Passenger(Request(0, "x", 2, 8))]
    assert look_distance(a, 10, UP) == 8 + 9 and look_distance(b, 10, UP) == 8
    ctx = DispatchContext(t=0, cfg=SimConfig(n_floors=12, n_cars=2), controller=LookController())
    p = Passenger(Request(0, "p", 10, 12))
    assert NearestDispatcher(Committed()).assign(p, [a, b], ctx).car is b


def test_ties_go_to_the_lowest_car_id():
    ctx = DispatchContext(t=0, cfg=SimConfig(n_floors=8, n_cars=2), controller=LookController())
    cars = [Car(0, 1), Car(1, 1)]
    assert NearestDispatcher(Committed()).assign(Passenger(Request(0, "p", 3, 5)), cars, ctx).car.id == 0


def test_nearest_is_registered():
    assert "nearest" in [d["name"] for d in options()["dispatchers"]]


@pytest.mark.parametrize("n_cars", [1, 2, 4])
@pytest.mark.parametrize("check", ["committed", "none"])
@pytest.mark.parametrize("seed", range(6))
def test_nearest_delivers_everyone(n_cars, check, seed):
    reqs = random_requests(seed, n=80, floors=20, horizon=100)
    s = sim(reqs, dispatcher="nearest", capacity_check=check, n_floors=20, n_cars=n_cars, capacity=1 + seed % 5)
    s.run()                                                # invariants checked every tick
    assert all(p.total is not None for p in s.passengers)


def test_three_algos_scenario():
    """scenarios/three_algos.csv: nearest beats round robin; the precise check (Phase 4) should beat nearest.
    Until it exists, `none` stands in for it: no car is ever full here, so the precise check makes the same choices."""
    reqs = read_requests(Path(__file__).parent.parent / "scenarios" / "three_algos.csv")

    def run(dispatcher, check):
        s = sim(reqs, dispatcher=dispatcher, capacity_check=check, n_floors=8, n_cars=2, capacity=2)
        s.run()
        return {p.id: (p.car_id, p.wait, p.total) for p in s.passengers}

    assert run("round_robin", "committed") == {"P1": (0, 6, 11), "P2": (1, 2, 4), "P3": (0, 9, 12)}
    assert run("nearest", "committed") == {"P1": (0, 8, 13), "P2": (0, 0, 2), "P3": (1, 3, 6)}
    assert run("nearest", "none") == {"P1": (0, 9, 14), "P2": (0, 0, 2), "P3": (0, 0, 3)}
