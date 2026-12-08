"""What a dispatch decision is allowed to read."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..config import SimConfig

if TYPE_CHECKING:
    from ..controllers.base import CarController


@dataclass(frozen=True)
class DispatchContext:
    t: int                          # current tick
    cfg: SimConfig
    controller: CarController       # so dispatchers can walk a car's planned stops
