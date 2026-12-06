"""Capacity checks: "does this car have room for this passenger?" A Strategy, injected into every dispatcher.

This is the assignment-time check. Mechanics separately enforces capacity at boarding, always.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from .context import DispatchContext
from .model import Car, Passenger


class CapacityPolicy(ABC):
    name: ClassVar[str]

    @abstractmethod
    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool: ...


class NoCheck(CapacityPolicy):
    """Every car always counts as having room. Only useful to show what goes wrong without a check."""

    name = "none"

    def has_room(self, car: Car, p: Passenger, ctx: DispatchContext) -> bool:
        return True
