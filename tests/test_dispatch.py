"""Multi-car dispatch: round robin, the capacity checks, the template method and the registry."""

import copy
import json

import pytest

from elevator_sim.dispatchers.capacity import Conservative, NoCheck
from elevator_sim.cli import main
from elevator_sim.config import SimConfig
from elevator_sim.dispatchers.context import DispatchContext
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import RoundRobinDispatcher
from elevator_sim.events import EventKind
from elevator_sim.factory import build_simulation, options
from elevator_sim.model import Car, Passenger, Request

from .helpers import by_id, random_requests, sim


def assigned_cars(s):
    return {p.id: p.car_id for p in s.passengers}


def test_round_robin_takes_turns():
    reqs = [Request(0, f"p{i}", 1 + i, 10) for i in range(6)]
    s = sim(reqs, n_floors=10, n_cars=3)
    s.run()
    assert [assigned_cars(s)[f"p{i}"] for i in range(6)] == [0, 1, 2, 0, 1, 2]


def test_round_robin_skips_fully_booked_cars_then_overflows():
    reqs = [Request(0, f"p{i}", 1, 5) for i in range(4)]
    s = sim(reqs, n_floors=5, n_cars=3, capacity=1)
    s.run()
    p = by_id(s)
    assert [p[f"p{i}"].car_id for i in range(4)] == [0, 1, 2, 0]
    assert [p[f"p{i}"].overflowed for i in range(4)] == [False, False, False, True]
    assert all(x.total is not None for x in p.values())        # p3 rides E1's second trip


def test_conservative_check_skips_a_car_whose_seats_are_promised():
    cfg = SimConfig(n_floors=10, n_cars=2, capacity=2)
    ctx = DispatchContext(t=0, cfg=cfg, controller=LookController())
    e1, e2 = Car(0, 1), Car(1, 1)
    e1.assigned = [Passenger(Request(0, "a", 3, 9), car_id=0), Passenger(Request(0, "b", 4, 9), car_id=0)]
    new = Passenger(Request(0, "c", 2, 8))
    assert not Conservative().has_room(e1, new, ctx)
    assert Conservative().has_room(e2, new, ctx)
    assert NoCheck().has_room(e1, new, ctx)

    rr = RoundRobinDispatcher(Conservative())          # E1's turn, but it's fully booked
    a = rr.assign(new, [e1, e2], ctx)
    assert (a.car.id, a.overflowed) == (1, False)


def test_assign_does_not_mutate_cars_or_the_passenger():
    cfg = SimConfig(n_floors=10, n_cars=2, capacity=4)
    ctx = DispatchContext(t=3, cfg=cfg, controller=LookController())
    cars = [Car(0, 2), Car(1, 7)]
    cars[0].assigned.append(Passenger(Request(0, "a", 5, 9), car_id=0))
    p = Passenger(Request(3, "x", 4, 1))
    before = copy.deepcopy((cars, p))
    RoundRobinDispatcher(Conservative()).assign(p, cars, ctx)
    after = (cars, p)
    assert repr(before) == repr(after)


@pytest.mark.parametrize("n_cars", [1, 2, 3, 5])
@pytest.mark.parametrize("check", ["conservative", "none"])
@pytest.mark.parametrize("seed", range(8))
def test_random_multi_car_runs_deliver_everyone(n_cars, check, seed):
    reqs = random_requests(seed, n=80, floors=20, horizon=100)
    s = sim(reqs, capacity_check=check, n_floors=20, n_cars=n_cars, capacity=1 + seed % 5)
    s.run()                                           # invariants checked every tick
    assert all(p.total is not None for p in s.passengers)
    if check == "none":
        assert not any(p.overflowed for p in s.passengers)


def test_conservative_check_means_no_full_car_pass_without_overflow():
    reqs = random_requests(7, n=60, floors=15, horizon=200)    # light load
    s = sim(reqs, n_floors=15, n_cars=4, capacity=6)
    s.run()
    if not any(p.overflowed for p in s.passengers):
        assert not any(e.kind is EventKind.PASS and e.detail.startswith("car full")
                       for r in s.records for e in r.events)


def test_registry_and_factory():
    opts = options()
    assert "round_robin" in [d["name"] for d in opts["dispatchers"]]
    assert {c["name"] for c in opts["capacity_checks"]} >= {"none", "conservative"}
    assert "look" in [c["name"] for c in opts["controllers"]]
    with pytest.raises(ValueError, match="unknown dispatcher"):
        build_simulation(SimConfig(), [], dispatcher="psychic")


def test_cli_multi_car_run(tmp_path, capsys):
    req = tmp_path / "r.csv"
    req.write_text("time,id,source,dest\n0,a,1,9\n0,b,1,5\n2,c,7,2\n")
    assert main(["run", str(req), "--cars", "3", "--out", str(tmp_path / "runs")]) == 0
    (run_dir,) = (tmp_path / "runs").iterdir()
    assert (run_dir / "positions.csv").read_text().splitlines()[0] == "time,E1,E2,E3"
    trace = json.loads((run_dir / "trace.json").read_text())
    assert {p["id"]: p["car"] for p in trace["passengers"]} == {"a": "E1", "b": "E2", "c": "E3"}
    assert "dispatcher=round_robin capacity_check=projected" in capsys.readouterr().out
