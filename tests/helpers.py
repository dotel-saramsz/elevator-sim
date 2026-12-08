from __future__ import annotations

from elevator_sim.config import SimConfig
from elevator_sim.factory import build_simulation
from elevator_sim.model import Request
from elevator_sim.simulation import Simulation


def simulate(reqs: list[Request], dispatcher: str = "least_overall_time", **cfg) -> Simulation:
    """Build and run a simulation. With one car (the default) the dispatcher has no choice to make."""
    s = build_simulation(SimConfig(**cfg), reqs, dispatcher)
    s.run()
    return s


def by_id(sim: Simulation) -> dict:
    return {p.id: p for p in sim.passengers}
