"""Plain data: what the simulation is made of.

Nothing in here decides anything or moves anything. Decisions live in controllers/ and dispatchers/,
state changes live in mechanics.py and simulation.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum


class Direction(IntEnum):
    DOWN = -1
    IDLE = 0
    UP = 1          # floor += direction is the whole "move" rule

    @property
    def label(self) -> str:
        return self.name


@dataclass(frozen=True)
class Request:
    """One input row. Immutable, so the input can never be changed by accident."""

    time: int
    id: str
    source: int
    dest: int

    @property
    def direction(self) -> Direction:
        return Direction.UP if self.dest > self.source else Direction.DOWN


class PassengerState(Enum):
    WAITING = "WAITING"
    RIDING = "RIDING"
    DONE = "DONE"


@dataclass(eq=False)
class Passenger:
    """Runtime record of one request. Only three timestamps (plus a flag) are stored; every stat is derived."""

    request: Request
    car_id: int | None = None        # set once, by Simulation, at assignment (final under Destination Dispatch)
    board_time: int | None = None    # when the doors opened at the source and they got on
    alight_time: int | None = None   # when the doors opened at the destination
    overflowed: bool = False         # every car was fully booked when they requested

    # Convenience views of the request
    @property
    def id(self) -> str:
        return self.request.id

    @property
    def source(self) -> int:
        return self.request.source

    @property
    def dest(self) -> int:
        return self.request.dest

    @property
    def request_time(self) -> int:
        return self.request.time

    @property
    def direction(self) -> Direction:
        return self.request.direction

    @property
    def state(self) -> PassengerState:
        if self.alight_time is not None:
            return PassengerState.DONE
        if self.board_time is not None:
            return PassengerState.RIDING
        return PassengerState.WAITING

    # Derived times (None until the relevant event has happened)
    @property
    def wait(self) -> int | None:
        return None if self.board_time is None else self.board_time - self.request_time

    @property
    def travel(self) -> int | None:
        if self.alight_time is None or self.board_time is None:
            return None
        return self.alight_time - self.board_time

    @property
    def total(self) -> int | None:
        return None if self.alight_time is None else self.alight_time - self.request_time

    def ideal_total(self, stop_ticks: int) -> int:
        """Total on a private car already waiting at the source: board, then ride straight there."""
        return abs(self.dest - self.source) + stop_ticks


@dataclass(eq=False)
class Car:
    id: int                                   # 0-based internally; shown as E1, E2, ...
    floor: int
    direction: Direction = Direction.IDLE
    riders: list[Passenger] = field(default_factory=list)     # on board
    assigned: list[Passenger] = field(default_factory=list)   # assigned to this car, still waiting at their floor
    dwell_left: int = 0                       # extra ticks the doors stay open (only when stop_ticks > 1)

    @property
    def name(self) -> str:
        return car_name(self.id)

    @property
    def load(self) -> int:
        return len(self.riders)

    @property
    def committed(self) -> int:
        """Everyone this car has promised to carry: on board plus assigned-and-waiting."""
        return len(self.riders) + len(self.assigned)


def car_name(car_id: int) -> str:
    return f"E{car_id + 1}"


@dataclass(frozen=True)
class Stop:
    """Where LOOK plans to open the doors next, and which way the car will face when it does."""

    floor: int
    direction: Direction    # may differ from the direction of travel: that's a turnaround


class ActionKind(Enum):
    IDLE = "IDLE"     # nothing to do
    MOVE = "MOVE"     # move one floor in `direction`
    STOP = "STOP"     # open the doors here (alight, then board)
    DWELL = "DWELL"   # doors still open from a stop (only when stop_ticks > 1)


@dataclass(frozen=True)
class Action:
    """One car's decision for one tick. A plain value, so it can be logged and shown before it happens."""

    kind: ActionKind
    direction: Direction

    @staticmethod
    def idle() -> Action:
        return Action(ActionKind.IDLE, Direction.IDLE)
