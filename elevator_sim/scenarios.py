"""Request generators. Seeded, so the same seed always gives the same scenario."""

from __future__ import annotations

import random

from .model import Request


def random_requests(n: int, floors: int, horizon: int, seed: int = 0) -> list[Request]:
    """n passengers with uniformly random source, destination and request time in [0, horizon]."""
    if floors < 2:
        raise ValueError("need at least 2 floors")
    rng = random.Random(seed)
    reqs = []
    for i in range(n):
        s = rng.randint(1, floors)
        d = rng.randint(1, floors - 1)
        d = d if d < s else d + 1               # any floor except s
        reqs.append(Request(rng.randint(0, max(0, horizon)), f"p{i + 1}", s, d))
    reqs.sort(key=lambda r: r.time)
    return reqs


def to_csv(reqs: list[Request]) -> str:
    lines = ["time,id,source,dest"] + [f"{r.time},{r.id},{r.source},{r.dest}" for r in reqs]
    return "\n".join(lines) + "\n"
