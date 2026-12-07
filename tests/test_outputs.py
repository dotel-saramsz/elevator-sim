"""Inputs, stats and the run folder."""

import csv
import re

import pytest

from elevator_sim.cli import main
from elevator_sim.requests import parse_requests, random_requests, scenario_id
from elevator_sim.metrics import percentile
from elevator_sim.model import Request
from elevator_sim.outputs import run_name


def test_parse_requests_handles_header_comments_and_blank_lines():
    text = "# comment\ntime,id,source,dest\n\n0, a, 1, 5\n3,b,4,2\n"
    assert parse_requests(text) == [Request(0, "a", 1, 5), Request(3, "b", 4, 2)]


def test_parse_requests_rejects_bad_rows():
    with pytest.raises(ValueError, match="4 fields"):
        parse_requests("0,a,1\n")
    with pytest.raises(ValueError, match="integers"):
        parse_requests("0,a,one,5\n")


def test_percentile_is_nearest_rank():
    xs = list(range(1, 21))          # 1..20
    assert percentile(xs, 95) == 19
    assert percentile(xs, 100) == 20
    assert percentile([7], 95) == 7


def test_cli_writes_every_output(tmp_path, capsys):
    req = tmp_path / "r.csv"
    req.write_text("time,id,source,dest\n0,A,1,5\n1,B,3,1\n2,C,2,4\n")
    assert main(["run", str(req), "--out", str(tmp_path / "runs")]) == 0

    (run_dir,) = (tmp_path / "runs").iterdir()
    names = sorted(p.name for p in run_dir.iterdir())
    assert names == ["car_states.csv", "passenger_events.log", "passengers.csv", "positions.csv", "summary.json",
                     "summary.txt", "trace.json"]
    rows = list(csv.reader((run_dir / "passengers.csv").open()))
    assert rows[0][:8] == ["passenger", "from", "to", "asked", "boarded", "got_off", "car", "wait"]
    assert rows[1:] == [["A", "1", "5", "0", "0", "7", "E1", "0", "7", "5", ""],
                        ["B", "3", "1", "1", "10", "13", "E1", "9", "12", "3", ""],
                        ["C", "2", "4", "2", "2", "5", "E1", "0", "3", "3", ""]]

    rows = list(csv.reader((run_dir / "positions.csv").open()))
    assert rows[0] == ["time", "E1"]
    assert [int(r[1]) for r in rows[1:]] == [1, 1, 2, 2, 3, 4, 4, 5, 5, 4, 3, 3, 2, 1]
    out = capsys.readouterr().out
    assert "Wait" in out and "Ideal total" in out and "Overflowed passengers: 0" in out


def test_cli_reports_bad_input(tmp_path, capsys):
    req = tmp_path / "r.csv"
    req.write_text("0,A,2,2\n")
    assert main(["run", str(req), "--out", str(tmp_path)]) == 2
    assert "same floor" in capsys.readouterr().err


def test_run_folder_is_named_scenario_dispatcher_cars_capacity(tmp_path):
    req = tmp_path / "hand_sim.csv"
    req.write_text("time,id,source,dest\n0,A,1,5\n1,B,3,1\n2,C,2,4\n")
    out = tmp_path / "runs"
    assert main(["run", str(req), "--out", str(out)]) == 0
    assert main(["run", str(req), "--out", str(out), "--cars", "3", "--capacity", "4"]) == 0
    assert main(["run", str(req), "--out", str(out), "--capacity-check", "none"]) == 0
    (out / "hand_sim_round_robin_e1_c8" / "stale.txt").write_text("old")
    assert main(["run", str(req), "--out", str(out)]) == 0                  # same name again: overwritten
    assert sorted(p.name for p in out.iterdir()) == [
        "hand_sim_round_robin_N_e1_c8", "hand_sim_round_robin_e1_c8", "hand_sim_round_robin_e3_c4"]
    assert not (out / "hand_sim_round_robin_e1_c8" / "stale.txt").exists()


def test_run_name_tags_the_capacity_check():
    assert run_name("s", "nearest_car", "C", 3, 8) == "s_nearest_car_C_e3_c8"
    assert run_name("s", "nearest_car", "N", 3, 8) == "s_nearest_car_N_e3_c8"
    assert run_name("s", "nearest_car", "", 3, 8) == "s_nearest_car_e3_c8"           # precise (projected) check: no tag


def test_scenario_id_is_stable_and_follows_the_requests():
    a = random_requests(30, 10, 60, seed=1)
    assert scenario_id(a, "rnd") == scenario_id(random_requests(30, 10, 60, seed=1), "rnd")
    assert re.fullmatch(r"rnd\d{4}", scenario_id(a, "rnd"))
    assert scenario_id(a, "rnd") != scenario_id(random_requests(30, 10, 60, seed=2), "rnd")
