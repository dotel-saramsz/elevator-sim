"""Least overall time's fairness knob: each passenger costs T + w * T^2 (T = predicted ticks from request to getting off)."""

import pytest

from elevator_sim.cli import main
from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import DispatchContext, LeastOverallTimeDispatcher, Projected
from elevator_sim.factory import build_simulation, options
from elevator_sim.model import Car, Direction, Passenger, Request
from elevator_sim.outputs import run_name

from .helpers import random_requests, sim


def two_cars_with_one_rider_each(t):
    """A and B both at 1 heading up, each with one rider to 9. A's rider asked at t=0 (has waited long);
    B's rider asked just now. Adding p (2 -> 3) to either car delays its rider by the same 2 ticks."""
    a, b = Car(0, 1, Direction.UP), Car(1, 1, Direction.UP)
    a.riders = [Passenger(Request(0, "old", 1, 9), car_id=0, board_time=0)]
    b.riders = [Passenger(Request(t, "new", 1, 9), car_id=1, board_time=t)]
    return a, b


def test_equal_delays_w0_ties_w_positive_protects_the_long_trip():
    """Both riders would get off at t=28 without p, t=30 with p. T: old 28 -> 30, new 8 -> 10.
    w = 0: both cars cost the same (tie goes to A). w > 0: delaying old costs 2 + w(900 - 784) = 2 + 116w,
    delaying new costs 2 + w(100 - 64) = 2 + 36w, so p goes to B and the old rider isn't slowed down."""
    t = 20
    a, b = two_cars_with_one_rider_each(t)
    ctx = DispatchContext(t=t, cfg=SimConfig(n_floors=10, n_cars=2), controller=LookController())
    p = Passenger(Request(t, "p", 2, 3))
    plain, fair = LeastOverallTimeDispatcher(Projected()), LeastOverallTimeDispatcher(Projected(), fairness=0.1)
    assert plain.score(a, p, ctx) == plain.score(b, p, ctx)
    assert plain.assign(p, [a, b], ctx).car is a
    p_cost = 3 + 0.1 * 9                                            # p: asked at 20, gets off at 23
    assert fair.score(a, p, ctx) == pytest.approx(p_cost + 2 + 0.1 * (30 * 30 - 28 * 28))
    assert fair.score(b, p, ctx) == pytest.approx(p_cost + 2 + 0.1 * (10 * 10 - 8 * 8))
    assert fair.assign(p, [a, b], ctx).car is b


@pytest.mark.parametrize("seed", range(4))
def test_w0_is_exactly_least_overall_time(seed):
    reqs = random_requests(seed, n=60, floors=12, horizon=40)
    runs = []
    for kwargs in ({}, {"fairness": 0.0}):
        s = build_simulation(SimConfig(n_floors=12, n_cars=3, capacity=4), reqs, "least_overall_time", **kwargs)
        s.run()
        runs.append([(p.id, p.car_id, p.board_time, p.get_off_time) for p in s.passengers])
    assert runs[0] == runs[1]


def test_negative_fairness_is_rejected():
    with pytest.raises(ValueError):
        LeastOverallTimeDispatcher(Projected(), fairness=-0.1)


def test_fairness_only_for_dispatchers_that_have_it():
    with pytest.raises(ValueError, match="only applies to least_overall_time"):
        build_simulation(SimConfig(n_floors=10), [], "nearest_car", fairness=0.1)
    assert {d["name"]: d["has_fairness"] for d in options()["dispatchers"]}["least_overall_time"] is True
    assert not any(d["has_fairness"] for d in options()["dispatchers"] if d["name"] != "least_overall_time")


def test_run_name_shows_the_weight_only_when_set():
    assert run_name("s", "least_overall_time", "", 3, 8) == "s_least_overall_time_e3_c8"
    assert run_name("s", "least_overall_time", "", 3, 8, 0.05) == "s_least_overall_time_w0.05_e3_c8"
    assert run_name("s", "least_overall_time", "C", 3, 8, 0.5) == "s_least_overall_time_w0.5_C_e3_c8"


def test_cli_fairness(tmp_path, capsys):
    req = tmp_path / "r.csv"
    req.write_text("time,id,source,dest\n0,a,1,9\n0,b,1,5\n2,c,7,2\n")
    out = tmp_path / "runs"
    assert main(["run", str(req), "--cars", "2", "--dispatcher", "least_overall_time", "--fairness", "0.05",
                 "--out", str(out)]) == 0
    assert [p.name for p in out.iterdir()] == ["r_least_overall_time_w0.05_e2_c8"]
    assert "fairness=0.05" in capsys.readouterr().out
    assert main(["run", str(req), "--dispatcher", "nearest_car", "--fairness", "0.05", "--out", str(out)]) == 2


@pytest.mark.parametrize("w", [0.01, 0.1, 1.0])
@pytest.mark.parametrize("seed", range(3))
def test_fair_runs_deliver_everyone(w, seed):
    reqs = random_requests(seed, n=80, floors=20, horizon=60)
    s = build_simulation(SimConfig(n_floors=20, n_cars=3, capacity=4), reqs, "least_overall_time", fairness=w)
    s.run()                                                # invariants checked every tick
    assert all(p.total is not None for p in s.passengers)
