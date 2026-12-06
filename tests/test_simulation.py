"""Whole-run behaviour with one car. The hand-simulated scenarios from NOTES.md are the golden tests."""

import pytest

from elevator_sim.events import EventKind
from elevator_sim.model import Request
from elevator_sim.simulation import SimulationError

from .helpers import by_id, one_car_sim, random_requests


def positions(sim):
    return [r.cars[0].floor for r in sim.records]


def test_hand_simulation_tick_by_tick():
    sim = one_car_sim([Request(0, "A", 1, 5), Request(1, "B", 3, 1), Request(2, "C", 2, 4)], n_floors=6)
    sim.run()
    assert positions(sim) == [1, 1, 2, 2, 3, 4, 4, 5, 5, 4, 3, 3, 2, 1]
    p = by_id(sim)
    assert (p["A"].wait, p["A"].total) == (0, 7)
    assert (p["B"].wait, p["B"].total) == (9, 12)      # passed at t=4 because the car was heading up
    assert (p["C"].wait, p["C"].total) == (0, 3)
    passes = [e for r in sim.records for e in r.events if e.kind is EventKind.PASS]
    assert [(e.t, e.passenger_id) for e in passes] == [(4, "B")]


def test_alice_five_to_eleven_with_car_at_three():
    sim = one_car_sim([Request(0, "Alice", 5, 11)], n_floors=12, start_floor=3)
    sim.run()
    alice = by_id(sim)["Alice"]
    assert (alice.board_time, alice.alight_time) == (2, 9)
    assert (alice.wait, alice.travel, alice.total) == (2, 7, 9)
    assert alice.ideal_total(stop_ticks=1) == 7


def test_same_tick_boarding_when_car_is_already_there():
    sim = one_car_sim([Request(0, "X", 1, 3)], n_floors=5)
    sim.run()
    x = by_id(sim)["X"]
    assert x.wait == 0 and x.total == x.ideal_total(1) == 3


def test_ticks_through_idle_time_before_late_requests():
    sim = one_car_sim([Request(5, "late", 1, 2)], n_floors=3)
    sim.run()
    assert [r.t for r in sim.records] == list(range(8))       # 0..4 idle, 5 board, 6 move, 7 alight
    assert [r.cars[0].action for r in sim.records[:5]] == ["IDLE"] * 5


def test_longer_stops_cost_more_ticks():
    sim = one_car_sim([Request(0, "Alice", 5, 11)], n_floors=12, start_floor=3, stop_ticks=2)
    sim.run()
    alice = by_id(sim)["Alice"]
    assert (alice.wait, alice.total) == (2, 10)              # 2 to arrive, 2 with doors open, 6 floors
    assert alice.ideal_total(stop_ticks=2) == 8
    assert [r.cars[0].action for r in sim.records[2:4]] == ["STOP", "DWELL"]


def test_capacity_is_enforced_and_extra_riders_get_the_next_trip():
    reqs = [Request(0, f"p{i}", 1, 5) for i in range(4)]
    sim = one_car_sim(reqs, n_floors=5, capacity=2)
    sim.run()
    p = by_id(sim)
    assert [p[f"p{i}"].board_time for i in range(4)] == [0, 0, 10, 10]   # oldest first; others on trip 2
    full = [e for r in sim.records for e in r.events if e.kind is EventKind.CAR_FULL]
    assert {e.passenger_id for e in full} == {"p2", "p3"}
    assert max(r.cars[0].load for r in sim.records) == 2


def test_full_car_does_not_stop_for_pickups():
    sim = one_car_sim([Request(0, "A", 1, 10), Request(0, "B", 5, 10)], n_floors=10, capacity=1)
    sim.run()
    p = by_id(sim)
    # A fills the car, so it passes B at floor 5 without opening; B is fetched after A gets off.
    assert p["A"].alight_time == 10
    assert p["B"].board_time > p["A"].alight_time
    stops_at_5_going_up = [r.t for r in sim.records if r.cars[0].floor == 5 and r.cars[0].action == "STOP"
                           and r.t < 10]
    assert stops_at_5_going_up == []


def test_turnaround_pickup_takes_the_waiting_direction():
    # Car idles at 1; a DOWN request at floor 4: the car goes up, turns at 4, boards, comes down.
    sim = one_car_sim([Request(0, "D", 4, 2)], n_floors=5)
    sim.run()
    d = by_id(sim)["D"]
    assert (d.board_time, d.alight_time) == (3, 6)
    assert sim.records[3].cars[0].direction == "DOWN"


@pytest.mark.parametrize("seed", range(40))
def test_random_runs_deliver_everyone(seed):
    reqs = random_requests(seed, n=60, floors=15, horizon=120)
    sim = one_car_sim(reqs, n_floors=15, capacity=1 + seed % 6)
    sim.run()                                   # invariants are checked every tick
    assert all(p.total is not None for p in sim.passengers)
    assert all(p.total >= p.ideal_total(1) for p in sim.passengers)


def test_max_ticks_guard_raises():
    sim = one_car_sim([Request(0, "far", 1, 50)], n_floors=50, max_ticks=10)
    with pytest.raises(SimulationError):
        sim.run()


@pytest.mark.parametrize("bad, msg", [
    (Request(0, "x", 3, 3), "same floor"),
    (Request(0, "x", 0, 3), "within"),
    (Request(-1, "x", 1, 3), "time"),
])
def test_invalid_requests_are_rejected(bad, msg):
    with pytest.raises(ValueError, match=msg):
        one_car_sim([bad], n_floors=5)


def test_duplicate_ids_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        one_car_sim([Request(0, "x", 1, 3), Request(1, "x", 2, 4)], n_floors=5)
