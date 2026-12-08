"""Seeded traffic generators for the sweeps: a traffic pattern (where people go) at a traffic intensity (how many come).

Arrivals are a Poisson process: gaps between requests are random (exponential) with `rate` requests per tick on average.
The same (pattern, rate, horizon, floors, seed) always gives the same requests, so every dispatcher in a sweep sees
exactly the same passengers.
"""

from __future__ import annotations

import random

from .model import Request

LOBBY = 1
MAIN_SHARE = 0.85    # in up-peak / down-peak, the share of people in the rush; the rest ("the few") go anywhere

PATTERNS = ("uniform", "up_peak", "down_peak")


def _any_trip(rng: random.Random, floors: int) -> tuple[int, int]:
    s = rng.randint(1, floors)
    d = rng.randint(1, floors - 1)
    return s, (d if d < s else d + 1)               # any floor except s


def trip(pattern: str, rng: random.Random, floors: int) -> tuple[int, int]:
    """One (source, dest) pair for the pattern."""
    in_rush = rng.random() < MAIN_SHARE
    if pattern == "up_peak" and in_rush:
        return LOBBY, rng.randint(2, floors)        # morning: lobby -> an upper floor
    if pattern == "down_peak" and in_rush:
        return rng.randint(2, floors), LOBBY        # evening: an upper floor -> lobby
    if pattern not in PATTERNS:
        raise ValueError(f"unknown pattern {pattern!r}; choose from {', '.join(PATTERNS)}")
    return _any_trip(rng, floors)


def traffic(pattern: str, rate: float, horizon: int, floors: int, seed: int | str = 0) -> list[Request]:
    """Requests arriving at `rate` per tick (on average) from t=0 to `horizon`, trips drawn from `pattern`."""
    if rate <= 0:
        raise ValueError("rate must be positive")
    if floors < 2:
        raise ValueError("need at least 2 floors")
    rng = random.Random(seed)
    reqs: list[Request] = []
    t = 0.0
    while (t := t + rng.expovariate(rate)) <= horizon:
        s, d = trip(pattern, rng, floors)
        reqs.append(Request(int(t), f"p{len(reqs) + 1}", s, d))
    return reqs


def is_rush(pattern: str, source: int, dest: int) -> bool:
    """True if this trip is one the rush would make (lobby -> up in up-peak, down -> lobby in down-peak).
    A few of "the few" make the same trip by chance; that blurs the split by a percent or so, which is fine for charts."""
    if pattern == "up_peak":
        return source == LOBBY
    if pattern == "down_peak":
        return dest == LOBBY
    return False
