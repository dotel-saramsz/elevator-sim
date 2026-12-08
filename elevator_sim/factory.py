"""The only place names ("least_overall_time", "look") become objects. CLI, web app and sweep all build through here."""

from __future__ import annotations

from collections.abc import Iterable

# Importing the packages runs their @register decorators.
from . import controllers as _controllers  # noqa: F401
from . import dispatchers as _dispatchers  # noqa: F401
from .config import SimConfig
from .model import Request
from .registry import CONTROLLERS, DISPATCHERS
from .simulation import Listener, Simulation

DEFAULTS = {"dispatcher": "least_overall_time", "controller": "look"}


def build_simulation(
    cfg: SimConfig,
    requests: Iterable[Request],
    dispatcher: str = DEFAULTS["dispatcher"],
    controller: str = DEFAULTS["controller"],
    listeners: Iterable[Listener] = (),
    fairness: float = 0.0,
) -> Simulation:
    dispatcher_cls = _lookup(DISPATCHERS, dispatcher, "dispatcher")
    controller_cls = _lookup(CONTROLLERS, controller, "controller")
    if dispatcher_cls.has_fairness:
        chosen = dispatcher_cls(fairness=fairness)
    elif fairness:
        fair = ", ".join(name for name, cls in DISPATCHERS.items() if cls.has_fairness)
        raise ValueError(f"fairness only applies to {fair}, not {dispatcher}")
    else:
        chosen = dispatcher_cls()
    return Simulation(cfg, requests, chosen, controller_cls(), listeners=listeners)


def options() -> dict:
    """Everything a UI needs to offer choices; new registrations appear here automatically."""
    def describe(table: dict) -> list[dict]:
        return [{"name": name, "description": cls.description} for name, cls in table.items()]
    return {
        "dispatchers": [{**d, "has_fairness": DISPATCHERS[d["name"]].has_fairness} for d in describe(DISPATCHERS)],
        "controllers": describe(CONTROLLERS),
        "defaults": DEFAULTS,
    }


def _lookup(table: dict, name: str, kind: str) -> type:
    try:
        return table[name]
    except KeyError:
        raise ValueError(f"unknown {kind} {name!r}; choose from {', '.join(table)}") from None
