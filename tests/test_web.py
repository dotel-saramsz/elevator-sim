"""The web API is a thin edge over the runner: same results, same run folder."""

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
    assert opts["defaults"] == {"dispatcher": "round_robin", "capacity_check": "committed", "controller": "look"}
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
