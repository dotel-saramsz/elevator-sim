"""What happened, tick by tick. The simulation's only output; every file and the web player are built from these."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum

from .model import car_name


class EventKind(Enum):
    ASSIGN = "ASSIGN"       # a new request was given a car
    BOARD = "BOARD"         # doors opened at the source and the passenger got on
    ALIGHT = "ALIGHT"       # doors opened at the destination
    CAR_FULL = "CAR_FULL"   # doors opened at their floor but there was no seat; they wait for the next pass
    PASS = "PASS"           # the car left a floor where one of its own passengers is still waiting


@dataclass(frozen=True)
class Event:
    t: int
    kind: EventKind
    car_id: int
    floor: int
    passenger_id: str
    detail: str = ""

    def to_line(self) -> str:
        return (
            f"t={self.t:<5} {car_name(self.car_id):<4} @{self.floor:<4} "
            f"{self.kind.value:<9} {self.passenger_id}  {self.detail}"
        ).rstrip()

    def to_dict(self) -> dict:
        d = asdict(self)
        d["kind"] = self.kind.value
        d["car"] = car_name(self.car_id)
        return d


@dataclass(frozen=True)
class CarFrame:
    """One car during one tick: where it was when the tick started, and what it did."""

    car_id: int
    floor: int              # position at the START of tick t (this is the positions.csv value)
    action: str             # IDLE / MOVE / STOP / DWELL during tick t
    direction: str          # direction after the tick's decision (UP / DOWN / IDLE)
    load: int               # riders after the tick (after alighting/boarding)


@dataclass
class TickRecord:
    """Everything about tick t. Car positions are as of the start of t; loads are as of the end of t.

    Who is waiting or riding at tick t isn't stored per tick (that would be O(passengers) every tick). It is derived
    from each passenger's timestamps: waiting if request_time <= t < board_time, riding if board_time <= t < alight_time.
    """

    t: int
    cars: list[CarFrame]
    events: list[Event] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "t": self.t,
            "cars": [{**asdict(c), "car": car_name(c.car_id)} for c in self.cars],
            "events": [e.to_dict() for e in self.events],
        }
