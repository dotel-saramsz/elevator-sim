"""Car controllers: how a single car chooses where to go. A Strategy, swappable by name."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from ..config import SimConfig
from ..model import Action, ActionKind, Car, Direction, Stop


class CarController(ABC):
    name: ClassVar[str]
    description: ClassVar[str] = ""

    @abstractmethod
    def next_stop(self, car: Car, cfg: SimConfig) -> Stop | None:
        """The next floor where this car should open its doors, given only what's known now. None = nothing to do.

        Must be a pure function of the car's state: it is called every tick by the real run,
        and (from Phase 4) once per stop by the stop walk on a copy of the car.
        """

    def decide(self, car: Car, cfg: SimConfig) -> Action:
        """This tick's action, derived from next_stop. Shared by every controller."""
        if car.dwell_left > 0:
            return Action(ActionKind.DWELL, car.direction)
        stop = self.next_stop(car, cfg)
        if stop is None:
            return Action.idle()
        if stop.floor == car.floor:
            return Action(ActionKind.STOP, stop.direction)
        return Action(ActionKind.MOVE, Direction.UP if stop.floor > car.floor else Direction.DOWN)
