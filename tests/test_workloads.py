"""Sweep traffic: reproducible, and the rush patterns really send most people through the lobby."""

from elevator_sim.workloads import LOBBY, traffic


def test_traffic_is_seeded_and_peaks_go_through_the_lobby():
    assert traffic("up_peak", 0.5, 200, 20, seed="x") == traffic("up_peak", 0.5, 200, 20, seed="x")
    up = traffic("up_peak", 1.0, 2000, 20, seed=1)
    down = traffic("down_peak", 1.0, 2000, 20, seed=1)
    assert 0.83 < sum(r.source == LOBBY for r in up) / len(up) < 0.89        # 85% rush plus chance
    assert 0.83 < sum(r.dest == LOBBY for r in down) / len(down) < 0.89
