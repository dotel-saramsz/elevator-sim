"""Name -> class tables for everything swappable. Fed by @register decorators; read by the factory, CLI and web app.

Adding an algorithm = write the class, decorate it, import its module in its package's __init__. Nothing else changes:
it shows up in `--dispatcher` choices and in the web dropdowns automatically.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T", bound=type)

DISPATCHERS: dict[str, type] = {}
CAPACITY_CHECKS: dict[str, type] = {}
CONTROLLERS: dict[str, type] = {}


def _register(table: dict[str, type]) -> Callable[[T], T]:
    def deco(cls: T) -> T:
        name = cls.name
        if name in table:
            raise ValueError(f"duplicate registration: {name}")
        table[name] = cls
        return cls
    return deco


register_dispatcher = _register(DISPATCHERS)
register_capacity_check = _register(CAPACITY_CHECKS)
register_controller = _register(CONTROLLERS)
