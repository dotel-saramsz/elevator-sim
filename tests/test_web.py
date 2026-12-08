"""The web API runs the same engine as the CLI and writes the same run folder."""

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import web.server as server  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return TestClient(server.app)


def test_scenarios_are_offered(client):
    names = [s["name"] for s in client.get("/api/scenarios").json()]
    assert names == ["scenario1_selfish_vs_social", "scenario2_morning_rush", "scenario3_evening_rush"]


def test_simulate_returns_the_trace_and_writes_the_run_folder(client, tmp_path):
    body = {"config": {"n_floors": 6, "n_cars": 1}, "requests": "0,A,1,5\n1,B,3,1\n2,C,2,4\n"}
    data = client.post("/api/simulate", json=body).json()
    assert [t["cars"][0]["floor"] for t in data["ticks"]] == [1, 1, 2, 2, 3, 4, 4, 5, 5, 4, 3, 3, 2, 1]
    assert {p["id"]: p["wait"] for p in data["passengers"]} == {"A": 0, "B": 9, "C": 0}
    (run_dir,) = (tmp_path / "runs").iterdir()
    assert (run_dir / "positions.csv").exists()
