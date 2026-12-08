"""Traffic generators and the sweep runner."""

import pytest

from elevator_sim.sweep import Job, jobs, run_job
from elevator_sim.workloads import LOBBY, is_rush, traffic


def test_same_seed_same_requests_and_different_seed_differs():
    a = traffic("uniform", 0.5, 200, 20, seed="x")
    assert a == traffic("uniform", 0.5, 200, 20, seed="x")
    assert a != traffic("uniform", 0.5, 200, 20, seed="y")


def test_rate_sets_how_many_arrive():
    n = len(traffic("uniform", 0.5, 2000, 20, seed=1))
    assert 900 < n < 1100                       # about rate x horizon = 1000


def test_requests_are_valid_and_in_time_order():
    reqs = traffic("down_peak", 0.8, 300, 20, seed=2)
    assert [r.time for r in reqs] == sorted(r.time for r in reqs)
    assert all(0 <= r.time <= 300 and r.source != r.dest and 1 <= r.source <= 20 and 1 <= r.dest <= 20 for r in reqs)
    assert len({r.id for r in reqs}) == len(reqs)


@pytest.mark.parametrize("pattern, rush_trip", [("up_peak", lambda r: r.source == LOBBY),
                                                ("down_peak", lambda r: r.dest == LOBBY)])
def test_peak_patterns_send_most_people_through_the_lobby(pattern, rush_trip):
    reqs = traffic(pattern, 1.0, 2000, 20, seed=3)
    share = sum(map(rush_trip, reqs)) / len(reqs)
    assert 0.83 < share < 0.89                  # 85% rush plus the few who make the same trip by chance


def test_uniform_has_no_rush():
    assert not any(is_rush("uniform", r.source, r.dest) for r in traffic("uniform", 1.0, 100, 20, seed=4))


def test_bad_inputs_are_rejected():
    with pytest.raises(ValueError):
        traffic("lunch", 0.5, 100, 20)
    with pytest.raises(ValueError):
        traffic("uniform", 0, 100, 20)


def test_sweep_grid_size():
    assert len(jobs(30)) == 3 * 3 * 5 * 30 + 3 * 5 * 30 == 1800


def test_every_dispatcher_sees_the_same_passengers_and_a_run_delivers_everyone():
    rr = run_job(Job("main", "up_peak", "light", "round_robin", 0.0, 0))[0]
    lot = run_job(Job("main", "up_peak", "light", "least_overall_time", 0.0, 0))[0]
    assert rr["passengers"] == lot["passengers"] > 0
    assert rr["overflowed"] == 0 and lot["wait_avg"] <= rr["wait_avg"]
