"""The only place names ("round_robin", "conservative", "look") become objects. CLI and web both build through here."""

from __future__ import annotations

from collections.abc import Iterable

# Importing the packages runs their @register decorators (dispatchers/ also registers the capacity checks).
from . import controllers as _controllers  # noqa: F401
from . import dispatchers as _dispatchers  # noqa: F401
from .config import SimConfig
from .model import Request
from .registry import CAPACITY_CHECKS, CONTROLLERS, DISPATCHERS
from .simulation import Listener, Simulation

DEFAULTS = {"dispatcher": "round_robin", "capacity_check": "projected", "controller": "look"}


def build_simulation(
    cfg: SimConfig,
    requests: Iterable[Request],
    dispatcher: str = DEFAULTS["dispatcher"],
    capacity_check: str = DEFAULTS["capacity_check"],
    controller: str = DEFAULTS["controller"],
    listeners: Iterable[Listener] = (),
    fairness: float = 0.0,
) -> Simulation:
    capacity_cls = _lookup(CAPACITY_CHECKS, capacity_check, "capacity check")
    dispatcher_cls = _lookup(DISPATCHERS, dispatcher, "dispatcher")
    controller_cls = _lookup(CONTROLLERS, controller, "controller")
    if dispatcher_cls.has_fairness:
        chosen = dispatcher_cls(capacity_cls(), fairness=fairness)
    elif fairness:
        fair = ", ".join(name for name, cls in DISPATCHERS.items() if cls.has_fairness)
        raise ValueError(f"fairness only applies to {fair}, not {dispatcher}")
    else:
        chosen = dispatcher_cls(capacity_cls())
    return Simulation(cfg, requests, chosen, controller_cls(), listeners=listeners)


def options() -> dict:
    """Everything a UI needs to offer choices; new registrations appear here automatically."""
    def describe(table: dict) -> list[dict]:
        return [{"name": name, "description": cls.description} for name, cls in table.items()]
    return {
        "dispatchers": [{**d, "has_fairness": DISPATCHERS[d["name"]].has_fairness} for d in describe(DISPATCHERS)],
        "capacity_checks": describe(CAPACITY_CHECKS),
        "controllers": describe(CONTROLLERS),
        "defaults": DEFAULTS,
    }


def _lookup(table: dict, name: str, kind: str) -> type:
    try:
        return table[name]
    except KeyError:
        raise ValueError(f"unknown {kind} {name!r}; choose from {', '.join(table)}") from None
