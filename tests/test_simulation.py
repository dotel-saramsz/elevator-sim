"""The rules every run must follow: one tick at a time, direction logic, capacity, valid input, nobody left behind."""

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.events import EventKind
from elevator_sim.factory import build_simulation
from elevator_sim.model import Request
from elevator_sim.requests import random_requests
from elevator_sim.simulation import SimulationError

from .helpers import by_id, simulate


def positions(sim):
    return [r.cars[0].floor for r in sim.records]


def test_one_car_tick_by_tick():
    """A rides 1 -> 5. B asks at floor 3 to go down while the car passes it heading up, so B waits for the way back."""
    sim = simulate([Request(0, "A", 1, 5), Request(1, "B", 3, 1), Request(2, "C", 2, 4)], n_floors=6)
    assert positions(sim) == [1, 1, 2, 2, 3, 4, 4, 5, 5, 4, 3, 3, 2, 1]
    p = by_id(sim)
    assert (p["A"].wait, p["A"].total) == (0, 7)
    assert (p["B"].wait, p["B"].total) == (9, 12)
    assert (p["C"].wait, p["C"].total) == (0, 3)
    passes = [(e.t, e.passenger_id) for r in sim.records for e in r.events if e.kind is EventKind.PASS]
    assert passes == [(4, "B")]


def test_car_starting_away_from_the_passenger():
    alice = by_id(simulate([Request(0, "Alice", 5, 11)], n_floors=12, start_floor=3))["Alice"]
    assert (alice.wait, alice.travel, alice.total, alice.ideal_total) == (2, 7, 9, 7)


def test_time_advances_one_tick_at_a_time_through_quiet_periods():
    sim = simulate([Request(5, "late", 1, 2)], n_floors=3)
    assert [r.t for r in sim.records] == list(range(8))          # 0..4 idle, 5 board, 6 move, 7 get off
    assert [r.cars[0].action for r in sim.records[:5]] == ["IDLE"] * 5


def test_capacity_is_enforced_and_extra_riders_take_the_next_trip():
    sim = simulate([Request(0, f"p{i}", 1, 5) for i in range(4)], n_floors=5, capacity=2)
    p = by_id(sim)
    assert [p[f"p{i}"].board_time for i in range(4)] == [0, 0, 10, 10]   # oldest first
    assert max(r.cars[0].load for r in sim.records) == 2


def test_turnaround_pickup_boards_in_the_passengers_direction():
    sim = simulate([Request(0, "D", 4, 2)], n_floors=5)
    d = by_id(sim)["D"]
    assert (d.board_time, d.get_off_time) == (3, 6)
    assert sim.records[3].cars[0].direction == "DOWN"


@pytest.mark.parametrize("bad, msg", [
    ([Request(0, "x", 3, 3)], "same floor"),
    ([Request(0, "x", 0, 3)], "within"),
    ([Request(0, "x", 1, 3), Request(1, "x", 2, 4)], "duplicate"),
])
def test_invalid_requests_are_rejected(bad, msg):
    with pytest.raises(ValueError, match=msg):
        simulate(bad, n_floors=5)


def test_runaway_run_is_stopped():
    with pytest.raises(SimulationError):
        simulate([Request(0, "far", 1, 50)], n_floors=50, max_ticks=10)


@pytest.mark.parametrize("dispatcher", ["round_robin", "nearest_car", "shortest_eta", "shortest_etd",
                                        "least_overall_time"])
@pytest.mark.parametrize("seed", range(3))
def test_everyone_is_delivered(dispatcher, seed):
    """Random busy traffic, small cars: invariants are checked every tick, and every passenger gets there."""
    reqs = random_requests(n=80, floors=15, horizon=60, seed=seed)
    sim = build_simulation(SimConfig(n_floors=15, n_cars=1 + seed, capacity=2 + seed), reqs, dispatcher)
    sim.run()
    assert all(p.total is not None and p.total >= p.ideal_total for p in sim.passengers)
