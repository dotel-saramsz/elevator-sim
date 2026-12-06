"""The request feed: the only way the simulation learns about requests.

The simulation never holds the request list. It can only ask `pop_due(t)` for the requests whose time has come,
so "no peeking ahead" holds by construction, not by discipline.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable

from .config import SimConfig
from .model import Request


class RequestFeed:
    def __init__(self, requests: Iterable[Request], cfg: SimConfig):
        reqs = list(requests)
        validate_requests(reqs, cfg)
        # Stable sort: requests with the same time keep their input order.
        self._pending: deque[Request] = deque(sorted(reqs, key=lambda r: r.time))
        self._last_t = -1

    def pop_due(self, t: int) -> list[Request]:
        """Requests whose time is exactly t. Time must move forward one tick at a time."""
        if t != self._last_t + 1:
            raise RuntimeError(f"feed asked for t={t} after t={self._last_t}; time must advance one tick at a time")
        self._last_t = t
        due = []
        while self._pending and self._pending[0].time == t:
            due.append(self._pending.popleft())
        return due

    @property
    def exhausted(self) -> bool:
        return not self._pending

    def __len__(self) -> int:
        return len(self._pending)


def validate_requests(reqs: list[Request], cfg: SimConfig) -> None:
    seen: set[str] = set()
    for r in reqs:
        if r.time < 0:
            raise ValueError(f"{r.id}: time must be >= 0 (got {r.time})")
        if not (1 <= r.source <= cfg.n_floors and 1 <= r.dest <= cfg.n_floors):
            raise ValueError(f"{r.id}: floors must be within 1..{cfg.n_floors} (got {r.source}->{r.dest})")
        if r.source == r.dest:
            raise ValueError(f"{r.id}: source and dest are the same floor ({r.source})")
        if r.id in seen:
            raise ValueError(f"duplicate passenger id: {r.id}")
        seen.add(r.id)
