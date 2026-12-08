"""The CLI and its files: the required position log, the summary, input parsing."""

import csv

from elevator_sim.cli import main
from elevator_sim.requests import parse_requests


def test_cli_writes_the_position_log_and_summary(tmp_path, capsys):
    req = tmp_path / "r.csv"
    req.write_text("# Run with --floors 6\ntime,id,source,dest\n0,A,1,5\n1,B,3,1\n2,C,2,4\n")
    assert main(["run", str(req), "--out", str(tmp_path / "runs")]) == 0

    (run_dir,) = (tmp_path / "runs").iterdir()
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "car_states.csv", "passenger_events.log", "passengers.csv", "positions.csv", "summary.json", "summary.txt",
        "trace.json"]
    rows = list(csv.reader((run_dir / "positions.csv").open()))
    assert rows[0] == ["time", "E1"]
    assert [int(r[1]) for r in rows[1:]] == [1, 1, 2, 2, 3, 4, 4, 5, 5, 4, 3, 3, 2, 1]   # one row per tick from t=0
    out = capsys.readouterr().out
    assert "6 floors" in out                                                            # read from the comment
    assert "Wait" in out and "Total" in out
    assert "Cars (riders, % of time busy):  E1 3, 100%" in out                           # one car, never idle


def test_parse_skips_header_comments_and_blank_lines():
    reqs = parse_requests("# note\ntime,id,source,dest\n\n0,passenger1,1,51\n10,passenger3,20,1\n")
    assert [(r.time, r.id, r.source, r.dest) for r in reqs] == [(0, "passenger1", 1, 51), (10, "passenger3", 20, 1)]


def test_cli_reports_bad_input(tmp_path, capsys):
    req = tmp_path / "r.csv"
    req.write_text("0,A,2,2\n")
    assert main(["run", str(req), "--out", str(tmp_path)]) == 2
    assert "same floor" in capsys.readouterr().err
