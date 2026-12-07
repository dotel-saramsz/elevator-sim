"""Shortest ETD (L5) and least overall time (L6, a.k.a. marginal cost): one hand-worked case per rung where the rung
below picks the wrong car, plus the marginal-cost identity."""

from pathlib import Path

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import (DispatchContext, LeastOverallTimeDispatcher, Projected, ShortestEtaDispatcher,
                                      ShortestEtdDispatcher)
from elevator_sim.factory import options
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.predict import walk_stops
from elevator_sim.requests import read_requests

from .helpers import random_requests, sim

UP = Direction.UP


def ctx(t=0, floors=10, n_cars=2):
    return DispatchContext(t=t, cfg=SimConfig(n_floors=floors, n_cars=n_cars), controller=LookController())


def riders(*dests, source=1):
    return [Passenger(Request(0, f"r{d}", source, d), car_id=0, board_time=0) for d in dests]


def scores(dispatcher_cls, cars, p, c):
    return [dispatcher_cls(Projected()).score(car, p, c) for car in cars]


def test_etd_counts_your_ride():
    """A at 2 heading up, dropping riders at 4, 5, 6, 7. p asks 3 -> 8.
    A: pickup after 1 floor (ETA 1), then 4 drop-off stops on the way: gets off at t=11.
    B idle at 5: down 2 floors (ETA 2), then straight up to 8: gets off at t=8.
    Shortest ETA picks A (1 < 2); shortest ETD picks B (8 < 11)."""
    a = Car(0, 2, UP)
    a.riders = riders(4, 5, 6, 7)
    b = Car(1, 5)
    p = Passenger(Request(0, "p", 3, 8))
    c = ctx()
    assert scores(ShortestEtaDispatcher, [a, b], p, c) == [1, 2]
    assert scores(ShortestEtdDispatcher, [a, b], p, c) == [11, 8]
    assert ShortestEtaDispatcher(Projected()).assign(p, [a, b], c).car is a
    assert ShortestEtdDispatcher(Projected()).assign(p, [a, b], c).car is b


def test_least_overall_time_counts_the_delay_to_others():
    """A at 1 heading up with 3 riders to 9. p asks 2 -> 3.
    On A, p gets off at t=3 (ETD 3), but A's two extra stops (2 and 3) delay each rider by 2 ticks: 3 + 6 = 9.
    B idle at 6: down to 2, up to 3: ETD 6, nobody else delayed: 6.
    Shortest ETD picks A (3 < 6); least overall time picks B (6 < 9)."""
    a = Car(0, 1, UP)
    a.riders = [Passenger(Request(0, f"r{i}", 1, 9), car_id=0, board_time=0) for i in range(3)]
    b = Car(1, 6)
    p = Passenger(Request(0, "p", 2, 3))
    c = ctx()
    assert scores(ShortestEtdDispatcher, [a, b], p, c) == [3, 6]
    assert scores(LeastOverallTimeDispatcher, [a, b], p, c) == [9, 6]
    assert ShortestEtdDispatcher(Projected()).assign(p, [a, b], c).car is a
    assert LeastOverallTimeDispatcher(Projected()).assign(p, [a, b], c).car is b


def test_a_stop_already_planned_costs_others_nothing():
    """Grouping: A already stops at 5 (a rider gets off there). p asks 1 -> 5 at A's floor: p's stops are 1 (A is
    already here) and 5 (already planned), so the riders are delayed only by the 1-tick boarding stop."""
    a = Car(0, 1, UP)
    a.riders = [Passenger(Request(0, "r", 1, 5), car_id=0, board_time=0),
                Passenger(Request(0, "s", 1, 9), car_id=0, board_time=0)]
    p = Passenger(Request(0, "p", 1, 5))
    c = ctx()
    with_p = walk_stops(a, c.cfg, c.controller, 0, new_passenger=p)
    without_p = walk_stops(a, c.cfg, c.controller, 0)
    assert {q: with_p.get_off[q] - without_p.get_off[q] for q in ("r", "s")} == {"r": 1, "s": 1}


@pytest.mark.parametrize("seed", range(8))
def test_score_is_the_change_in_everyones_total_time(seed):
    """least overall time = sum of everyone's predicted total time with p - without p (the marginal cost)."""
    reqs = random_requests(seed, n=40, floors=12, horizon=20)
    s = sim(reqs, dispatcher="least_overall_time", capacity_check="projected", n_floors=12, n_cars=3, capacity=4)
    for _ in range(12):
        s.step()
    c = DispatchContext(t=s.t, cfg=s.cfg, controller=s.controller)
    p = Passenger(Request(s.t, "new", 2, 11))
    for car in s.cars:
        with_p = walk_stops(car, s.cfg, s.controller, s.t, new_passenger=p)
        without_p = walk_stops(car, s.cfg, s.controller, s.t)
        others = car.riders + car.assigned
        total_with = sum(with_p.get_off[q.id] - q.request_time for q in others + [p])
        total_without = sum(without_p.get_off[q.id] - q.request_time for q in others)
        assert LeastOverallTimeDispatcher(Projected()).score(car, p, c) == total_with - total_without


def test_ladder_order_in_the_dropdown():
    assert [d["name"] for d in options()["dispatchers"]] == [
        "round_robin", "nearest_car", "shortest_eta", "shortest_etd", "least_overall_time"]


@pytest.mark.parametrize("dispatcher", ["shortest_etd", "least_overall_time"])
@pytest.mark.parametrize("n_cars", [1, 2, 4])
@pytest.mark.parametrize("check", ["projected", "conservative", "none"])
@pytest.mark.parametrize("seed", range(4))
def test_delivers_everyone(dispatcher, n_cars, check, seed):
    reqs = random_requests(seed, n=80, floors=20, horizon=100)
    s = sim(reqs, dispatcher=dispatcher, capacity_check=check, n_floors=20, n_cars=n_cars, capacity=1 + seed % 5)
    s.run()                                                # invariants checked every tick
    assert all(p.total is not None for p in s.passengers)


def _run(name, dispatcher, **cfg):
    reqs = read_requests(Path(__file__).parent.parent / "scenarios" / name)
    s = sim(reqs, dispatcher=dispatcher, capacity_check="projected", **cfg)
    s.run()
    return {p.id: (p.car_id, p.wait, p.total) for p in s.passengers}


def test_selfish_vs_social_scenario():
    """scenarios/selfish_vs_social.csv: avg total 14.33 -> 12.33 -> 10.67 up the top three rungs."""
    cfg = dict(n_floors=10, n_cars=2, capacity=8)
    assert _run("selfish_vs_social.csv", "shortest_eta", **cfg) == {
        "P1": (0, 15, 19), "P2": (0, 9, 20), "P3": (0, 2, 4)}
    assert _run("selfish_vs_social.csv", "shortest_etd", **cfg) == {
        "P1": (0, 12, 16), "P2": (1, 8, 17), "P3": (0, 2, 4)}
    assert _run("selfish_vs_social.csv", "least_overall_time", **cfg) == {
        "P1": (0, 4, 8), "P2": (1, 10, 19), "P3": (1, 3, 5)}
