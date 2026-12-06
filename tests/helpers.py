from __future__ import annotations

import random

from elevator_sim.capacity import NoCheck
from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import OnlyCarDispatcher
from elevator_sim.model import Request
from elevator_sim.simulation import Simulation


def one_car_sim(reqs: list[Request], **cfg) -> Simulation:
    return Simulation(SimConfig(**cfg), reqs, OnlyCarDispatcher(NoCheck()), LookController())


def by_id(sim: Simulation) -> dict:
    return {p.id: p for p in sim.passengers}


def random_requests(seed: int, n: int, floors: int, horizon: int) -> list[Request]:
    rng = random.Random(seed)
    reqs = []
    for i in range(n):
        s = rng.randint(1, floors)
        d = rng.randint(1, floors - 1)
        d = d if d < s else d + 1          # any floor except s
        reqs.append(Request(rng.randint(0, horizon), f"p{i}", s, d))
    return reqs
