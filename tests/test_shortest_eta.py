"""Shortest ETA (L4): ticks until pickup, from the stop walk. The first tests are cases where floors mislead."""

from pathlib import Path

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import DispatchContext, NearestCarDispatcher, Projected, ShortestEtaDispatcher
from elevator_sim.dispatchers.nearest_car import look_distance
from elevator_sim.factory import options
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.requests import read_requests

from .helpers import random_requests, sim

UP = Direction.UP


def ctx(floors=10, capacity=8):
    return DispatchContext(t=0, cfg=SimConfig(n_floors=floors, n_cars=2, capacity=capacity),
                           controller=LookController())


def rider(pid, source, dest):
    return Passenger(Request(0, pid, source, dest), car_id=0, board_time=0)


def eta(car, p, c):
    return ShortestEtaDispatcher(Projected()).score(car, p, c)


def test_stops_on_the_way_count():
    """A is 4 floors from p but drops riders at 2, 3 and 4 first: 4 floors + 3 stops = 7 ticks.
    B is idle 5 floors away: 5 ticks. Nearest car picks A (4 < 5); shortest ETA picks B (5 < 7)."""
    a = Car(0, 1, UP)
    a.riders = [rider("x", 1, 2), rider("y", 1, 3), rider("z", 1, 4)]
    b = Car(1, 10)
    p = Passenger(Request(0, "p", 5, 9))
    c = ctx()
    assert (look_distance(a, 5, UP), look_distance(b, 5, UP)) == (4, 5)
    assert (eta(a, p, c), eta(b, p, c)) == (7, 5)
    assert NearestCarDispatcher(Projected()).assign(p, [a, b], c).car is a
    assert ShortestEtaDispatcher(Projected()).assign(p, [a, b], c).car is b


def test_a_waiting_passengers_destination_stretches_the_sweep():
    """A at 4 heading up, picking up q at 5 who goes to 9. p is behind it at 3, going up.
    Nearest car thinks A turns at 5: 1 + 2 = 3 floors. Really A goes to 9 with q first:
    up 1, stop, up 4, stop, down 6 = 13 ticks. B idle at 10: 7 ticks."""
    a = Car(0, 4, UP)
    a.assigned = [Passenger(Request(0, "q", 5, 9), car_id=0)]
    b = Car(1, 10)
    p = Passenger(Request(0, "p", 3, 6))
    c = ctx()
    assert look_distance(a, 3, UP) == 3
    assert (eta(a, p, c), eta(b, p, c)) == (13, 7)
    assert ShortestEtaDispatcher(Projected()).assign(p, [a, b], c).car is b


def test_a_car_at_your_floor_has_eta_zero():
    p = Passenger(Request(0, "p", 3, 6))
    assert eta(Car(0, 3), p, ctx()) == 0


def test_eta_does_not_change_the_car():
    a = Car(0, 4, UP)
    a.assigned = [Passenger(Request(0, "q", 5, 9), car_id=0)]
    before = repr(a)
    eta(a, Passenger(Request(0, "p", 3, 6)), ctx())
    assert repr(a) == before


def test_shortest_eta_is_registered_after_nearest_car():
    names = [d["name"] for d in options()["dispatchers"]]
    assert names.index("shortest_eta") == names.index("nearest_car") + 1


@pytest.mark.parametrize("n_cars", [1, 2, 4])
@pytest.mark.parametrize("check", ["projected", "conservative", "none"])
@pytest.mark.parametrize("seed", range(6))
def test_shortest_eta_delivers_everyone(n_cars, check, seed):
    reqs = random_requests(seed, n=80, floors=20, horizon=100)
    s = sim(reqs, dispatcher="shortest_eta", capacity_check=check, n_floors=20, n_cars=n_cars, capacity=1 + seed % 5)
    s.run()                                                # invariants checked every tick
    assert all(p.total is not None for p in s.passengers)


def _run(name, dispatcher, **cfg):
    reqs = read_requests(Path(__file__).parent.parent / "scenarios" / name)
    s = sim(reqs, dispatcher=dispatcher, capacity_check="projected", **cfg)
    s.run()
    return {p.id: (p.car_id, p.wait, p.total) for p in s.passengers}


def test_dispatch_ladder_scenario():
    """scenarios/dispatch_ladder.csv: each step of the ladder cuts avg wait by 3.5 ticks (projected check)."""
    cfg = dict(n_floors=10, n_cars=2, capacity=8)
    assert _run("dispatch_ladder.csv", "round_robin", **cfg) == {
        "P1": (0, 3, 10), "P2": (1, 17, 20), "P3": (0, 17, 20), "P4": (1, 6, 11)}
    assert _run("dispatch_ladder.csv", "nearest_car", **cfg) == {
        "P1": (0, 3, 10), "P2": (0, 18, 21), "P3": (1, 1, 4), "P4": (0, 7, 12)}
    assert _run("dispatch_ladder.csv", "shortest_eta", **cfg) == {
        "P1": (0, 3, 10), "P2": (1, 5, 8), "P3": (1, 0, 3), "P4": (0, 7, 12)}


def test_three_algos_ties_with_nearest_car():
    """three_algos.csv is about capacity, with no stops between the cars and the passengers: ETA chooses the same."""
    cfg = dict(n_floors=8, n_cars=2, capacity=2)
    assert _run("three_algos.csv", "shortest_eta", **cfg) == _run("three_algos.csv", "nearest_car", **cfg)
