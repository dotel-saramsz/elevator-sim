"""Dispatchers: the capacity check, one hand-worked case per step up the ladder, and the demo scenarios' results."""

import copy
import statistics as st
from pathlib import Path

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import (DispatchContext, LeastOverallTimeDispatcher, ShortestEtaDispatcher,
                                      ShortestEtdDispatcher)
from elevator_sim.dispatchers.capacity import has_room
from elevator_sim.factory import build_simulation
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.predict import walk_stops
from elevator_sim.requests import random_requests, read_requests, read_settings

UP = Direction.UP
SCENARIOS = Path(__file__).parent.parent / "scenarios"


def ctx(t=0, floors=10, capacity=8):
    return DispatchContext(t=t, cfg=SimConfig(n_floors=floors, n_cars=2, capacity=capacity),
                           controller=LookController())


def rider(pid, source, dest, asked=0):
    return Passenger(Request(asked, pid, source, dest), car_id=0, board_time=asked)


def waiting(pid, source, dest):
    return Passenger(Request(0, pid, source, dest), car_id=0)


# ---- capacity: will you fit on every leg of the car's planned route? ---------------------------------------------

def test_a_seat_freed_before_you_board_counts_as_room():
    """Capacity 2, both seats taken right now: P2 rides to 4 and P1 waits at 7. P3 (4 -> 6) gets off before P1 boards."""
    car = Car(0, 4, UP)
    car.riders = [rider("P2", 3, 4)]
    car.assigned = [waiting("P1", 7, 3)]
    assert has_room(car, Passenger(Request(4, "P3", 4, 6)), ctx(4, floors=8, capacity=2))


def test_a_later_request_cannot_take_a_promised_seat():
    """Capacity 1, Ann is promised 3 -> 8. Bob (2 -> 6) would still be on board when Ann gets on at 3."""
    car = Car(0, 1)
    car.assigned = [waiting("Ann", 3, 8)]
    assert not has_room(car, Passenger(Request(0, "Bob", 2, 6)), ctx(capacity=1))
    assert has_room(car, Passenger(Request(0, "Cat", 1, 3)), ctx(capacity=1))    # Cat is off at 3 before Ann boards


# ---- the ladder: each step fixes a mistake the step below makes ----------------------------------------------------

def test_shortest_etd_counts_your_ride():
    """A at 2 heading up drops riders at 4, 5, 6, 7. p asks 3 -> 8. A picks p up first (1 tick vs 2) but its four
    drop-offs make p get off later (t=11 vs t=8 on idle B)."""
    a, b = Car(0, 2, UP), Car(1, 5)
    a.riders = [rider(f"r{d}", 1, d) for d in (4, 5, 6, 7)]
    p = Passenger(Request(0, "p", 3, 8))
    assert ShortestEtaDispatcher().assign(p, [a, b], ctx()).car is a
    assert ShortestEtdDispatcher().assign(p, [a, b], ctx()).car is b


def test_least_overall_time_counts_the_delay_to_others():
    """A at 1 heading up with 3 riders to 9. p asks 2 -> 3. On A, p is done at t=3 but A's two extra stops delay each
    rider by 2: cost 3 + 6 = 9. Idle B at 6: p is done at t=6 and nobody else waits: cost 6."""
    a, b = Car(0, 1, UP), Car(1, 6)
    a.riders = [rider(f"r{i}", 1, 9) for i in range(3)]
    p = Passenger(Request(0, "p", 2, 3))
    lot = LeastOverallTimeDispatcher()
    assert [lot.score(c, p, ctx()) for c in (a, b)] == [9, 6]
    assert ShortestEtdDispatcher().assign(p, [a, b], ctx()).car is a
    assert lot.assign(p, [a, b], ctx()).car is b


def test_least_overall_time_score_is_the_change_in_everyones_total_time():
    s = build_simulation(SimConfig(n_floors=12, n_cars=3, capacity=4),
                         random_requests(n=40, floors=12, horizon=20, seed=1), "least_overall_time")
    for _ in range(12):
        s.step()
    p = Passenger(Request(s.t, "new", 2, 11))
    c = DispatchContext(t=s.t, cfg=s.cfg, controller=s.controller)
    for car in s.cars:
        with_p = walk_stops(car, s.cfg, s.controller, s.t, new_passenger=p)
        without_p = walk_stops(car, s.cfg, s.controller, s.t)
        others = car.riders + car.assigned
        change = (sum(with_p.get_off[q.id] - q.request_time for q in others + [p])
                  - sum(without_p.get_off[q.id] - q.request_time for q in others))
        assert LeastOverallTimeDispatcher().score(car, p, c) == change


def test_fairness_weight_protects_the_longer_trip():
    """Both cars carry one rider to 9 and p (2 -> 3) would delay either by 2 ticks. A's rider has been in the system
    since t=0, B's since t=20. w = 0 sees a tie (lowest id wins); w > 0 spares the rider who has waited longer."""
    t = 20
    a, b = Car(0, 1, UP), Car(1, 1, UP)
    a.riders = [Passenger(Request(0, "old", 1, 9), car_id=0, board_time=0)]
    b.riders = [Passenger(Request(t, "new", 1, 9), car_id=1, board_time=t)]
    p = Passenger(Request(t, "p", 2, 3))
    assert LeastOverallTimeDispatcher().assign(p, [a, b], ctx(t)).car is a
    assert LeastOverallTimeDispatcher(fairness=0.1).assign(p, [a, b], ctx(t)).car is b


def test_assign_does_not_change_the_cars_or_the_passenger():
    cars = [Car(0, 2), Car(1, 7)]
    cars[0].assigned.append(waiting("a", 5, 9))
    p = Passenger(Request(3, "x", 4, 1))
    before = repr(copy.deepcopy((cars, p)))
    LeastOverallTimeDispatcher().assign(p, cars, ctx(3))
    assert repr((cars, p)) == before


# ---- the demo scenarios: the numbers in their comments -------------------------------------------------------------

@pytest.mark.parametrize("scenario, expected", [
    ("scenario1_selfish_vs_social", {"shortest_eta": 8.7, "shortest_etd": 7.3, "least_overall_time": 5.7}),
    ("scenario2_morning_rush", {"nearest_car": 4.2, "shortest_eta": 4.2, "shortest_etd": 4.2,
                                "least_overall_time": 3.6}),
    ("scenario3_evening_rush", {"nearest_car": 6.5, "shortest_eta": 6.3, "shortest_etd": 6.3,
                                "least_overall_time": 3.5}),
])
def test_scenario_average_waits(scenario, expected):
    path = SCENARIOS / f"{scenario}.csv"
    s = read_settings(path)
    cfg = SimConfig(n_floors=s["floors"], n_cars=s["cars"])
    for dispatcher, avg_wait in expected.items():
        sim = build_simulation(cfg, read_requests(path), dispatcher)
        sim.run()
        assert round(st.mean(p.wait for p in sim.passengers), 1) == avg_wait, dispatcher
