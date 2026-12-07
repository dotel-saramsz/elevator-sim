"""The web API is a thin edge over the runner: same results, same run folder."""

import re

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import web.server as server  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return TestClient(server.app)


def test_options_and_scenarios(client):
    opts = client.get("/api/options").json()
    assert opts["defaults"] == {"dispatcher": "round_robin", "capacity_check": "projected", "controller": "look"}
    names = [s["name"] for s in client.get("/api/scenarios").json()]
    assert "hand_sim" in names


def test_simulate_returns_the_trace_and_writes_the_run_folder(client, tmp_path):
    body = {"config": {"n_floors": 6, "n_cars": 1}, "requests": "0,A,1,5\n1,B,3,1\n2,C,2,4\n"}
    data = client.post("/api/simulate", json=body).json()
    assert [t["cars"][0]["floor"] for t in data["ticks"]] == [1, 1, 2, 2, 3, 4, 4, 5, 5, 4, 3, 3, 2, 1]
    assert {p["id"]: p["wait"] for p in data["passengers"]} == {"A": 0, "B": 9, "C": 0}
    (run_dir,) = (tmp_path / "runs").iterdir()
    assert (run_dir / "positions.csv").exists() and data["run_dir"].startswith("runs/")


def test_bad_input_is_a_400_with_a_message(client):
    res = client.post("/api/simulate", json={"requests": "0,x,2,2\n"})
    assert res.status_code == 400 and "same floor" in res.json()["detail"]
    res = client.post("/api/simulate", json={"requests": "0,x,1,2\n", "dispatcher": "psychic"})
    assert res.status_code == 400 and "unknown dispatcher" in res.json()["detail"]


def test_random_is_seeded(client):
    a = client.post("/api/random", json={"n": 5, "floors": 8, "seed": 3}).json()["text"]
    b = client.post("/api/random", json={"n": 5, "floors": 8, "seed": 3}).json()["text"]
    assert a == b and a.startswith("time,id,source,dest")


def test_parse_returns_rows_and_notes_for_the_table(client):
    text = "# Run with --floors 10.\ntime,id,source,dest\n0,P,1,9\n2,Q,4,7\n"
    data = client.post("/api/parse", json={"text": text}).json()
    assert data["notes"] == ["Run with --floors 10."]
    assert data["rows"] == [{"time": 0, "id": "P", "source": 1, "dest": 9},
                            {"time": 2, "id": "Q", "source": 4, "dest": 7}]
    assert data["max_floor"] == 9
    res = client.post("/api/parse", json={"text": "0,P,1\n"})
    assert res.status_code == 400 and "expected 4 fields" in res.json()["detail"]


def test_run_folder_names_follow_the_request_source(client, tmp_path):
    text = "0,A,1,5\n1,B,3,1\n2,C,2,4\n"
    base = {"config": {"n_floors": 6, "n_cars": 2, "capacity": 4}, "requests": text}
    names = [client.post("/api/simulate", json={**base, **extra}).json()["run_dir"].split("/")[-1]
             for extra in ({"source": "sample", "scenario": "hand_sim"}, {"source": "random"}, {})]
    assert names[0] == "hand_sim_round_robin_e2_c4"
    assert re.fullmatch(r"rnd\d{4}_round_robin_e2_c4", names[1])
    assert re.fullmatch(r"custom\d{4}_round_robin_e2_c4", names[2])
    assert names[1][3:7] == names[2][6:10]            # same requests, same 4 digits


def test_simulate_with_fairness_names_the_run(client):
    body = {"requests": "time,id,source,dest\n0,a,1,9\n1,b,3,1\n", "config": {"n_cars": 2},
            "dispatcher": "least_overall_time", "fairness": 0.05, "source": "sample", "scenario": "fair_check"}
    r = client.post("/api/simulate", json=body)
    assert r.status_code == 200
    assert r.json()["run_dir"].endswith("fair_check_least_overall_time_w0.05_e2_c8")
    assert r.json()["summary"]["run"]["fairness"] == 0.05
    bad = client.post("/api/simulate", json={**body, "dispatcher": "nearest_car"})
    assert bad.status_code == 400
