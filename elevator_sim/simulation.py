"""The tick loop. The only owner of mutable state.

One tick (Simulation.step):
    1. ASSIGN    requests with time == t arrive; the dispatcher decides a car for each; Simulation applies it
    2. OPERATE   save each car's start floor, then each car: controller decides an Action, mechanics executes it
                 (move / stop / idle); finally check invariants (capacity, one floor per tick, ...)
    3. PUBLISH   a TickRecord (start floors + actions + events) goes to the trace and to any listeners

Also in this file, the two helpers only the loop uses:
    RequestFeed / validate_requests   how requests reach the loop: one tick at a time, never ahead of time
    check_tick                        rules that must hold after every tick, whatever the algorithms do
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Sequence

from . import mechanics
from .config import SimConfig
from .controllers.base import CarController
from .dispatchers.base import Dispatcher
from .dispatchers.context import DispatchContext
from .events import CarFrame, Event, EventKind, TickRecord
from .model import Car, Passenger, PassengerState, Request

Listener = Callable[[TickRecord], None]


class SimulationError(RuntimeError):
    pass


class Simulation:
    def __init__(
        self,
        cfg: SimConfig,
        requests: Iterable[Request],
        dispatcher: Dispatcher,
        controller: CarController,
        listeners: Iterable[Listener] = (),
        check_invariants: bool = True,
    ):
        self.cfg = cfg
        self.feed = RequestFeed(requests, cfg)
        self.dispatcher = dispatcher
        self.controller = controller
        self.listeners = list(listeners)
        self.check_invariants = check_invariants

        self.cars = [Car(id=i, floor=cfg.start_floor) for i in range(cfg.n_cars)]
        self.passengers: list[Passenger] = []      # everyone who has requested so far, in arrival order
        self.records: list[TickRecord] = []
        self.delivered = 0                          # count of DONE passengers, so `done` is O(1)
        self.t = 0

    # ---- the loop -------------------------------------------------------------------------------------------

    def step(self) -> TickRecord:
        t = self.t
        tick_events: list[Event] = []

        # 1. ASSIGN: each new request gets a car (dispatcher decides, pure; we apply)
        ctx = DispatchContext(t=t, cfg=self.cfg, controller=self.controller)
        for r in self.feed.pop_due(t):
            p = Passenger(r)
            a = self.dispatcher.assign(p, self.cars, ctx)
            p.car_id = a.car.id
            p.overflowed = a.overflowed
            a.car.assigned.append(p)
            self.passengers.append(p)
            detail = f"({p.source}->{p.dest})" + ("  overflow: every car was fully booked" if a.overflowed else "")
            tick_events.append(Event(t, EventKind.ASSIGN, a.car.id, a.car.floor, p.id, detail))

        # 2. OPERATE: every car does one action (controller decides, pure; mechanics execute)
        start_floors = [car.floor for car in self.cars]   # execute_tick moves cars; the record and the check need t's start
        actions = []
        for car in self.cars:
            action = self.controller.decide(car, self.cfg)
            actions.append(action)
            events = mechanics.execute_tick(car, action, t, self.cfg)
            self.delivered += sum(1 for e in events if e.kind is EventKind.GET_OFF)
            tick_events.extend(events)
        if self.check_invariants:                         # sanity check on what this step just did
            check_tick(self.cars, start_floors, t, self.cfg)

        # 3. PUBLISH: record the tick (row t = floor at the start of t + the action during t) and notify listeners
        record = TickRecord(
            t=t,
            cars=[
                CarFrame(
                    car_id=car.id,
                    floor=start,
                    action=action.kind.value,
                    direction=car.direction.label,
                    load=car.load,
                )
                for car, start, action in zip(self.cars, start_floors, actions)
            ],
            events=tick_events,
        )
        self.records.append(record)
        for listener in self.listeners:
            listener(record)

        self.t += 1
        return record

    def run(self) -> list[TickRecord]:
        """Tick until every request has arrived and every passenger is delivered."""
        while True:
            self.step()
            if self.done:
                return self.records
            if self.t > self.cfg.max_ticks:
                stuck = [p.id for p in self.passengers if p.state is not PassengerState.DONE]
                raise SimulationError(
                    f"not finished after {self.cfg.max_ticks} ticks; undelivered: {stuck[:10]}"
                    f"{' ...' if len(stuck) > 10 else ''}"
                )

    @property
    def done(self) -> bool:
        return self.feed.exhausted and self.delivered == len(self.passengers)


# ---- the request feed -----------------------------------------------------------------------------------------
# The only way the loop learns about requests. Simulation never holds the request list: it can only ask
# `pop_due(t)` for the requests whose time has come, so "no peeking ahead" holds by construction, not by discipline.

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


# ---- invariants -----------------------------------------------------------------------------------------------
# Rules that must hold after every tick, whatever the algorithms do. A failure is a bug, never an expected outcome.

class InvariantError(AssertionError):
    pass


def check_tick(cars: Sequence[Car], start_floors: Sequence[int], t: int, cfg: SimConfig) -> None:
    for car, start in zip(cars, start_floors):
        where = f"t={t} {car.name}"
        if not 1 <= car.floor <= cfg.n_floors:
            raise InvariantError(f"{where}: floor {car.floor} outside 1..{cfg.n_floors}")
        if abs(car.floor - start) > 1:
            raise InvariantError(f"{where}: moved {start}->{car.floor}, more than one floor in a tick")
        if car.load > cfg.capacity:
            raise InvariantError(f"{where}: load {car.load} exceeds capacity {cfg.capacity}")
        for p in car.riders:
            if p.car_id != car.id:
                raise InvariantError(f"{where}: {p.id} is riding a car it wasn't assigned to")
            if p.board_time is None or p.board_time < p.request_time:
                raise InvariantError(f"{where}: {p.id} boarded before requesting")
        for p in car.assigned:
            if p.car_id != car.id or p.board_time is not None:
                raise InvariantError(f"{where}: {p.id} is in the wrong waiting list")
