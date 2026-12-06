"""The tick loop. The only owner of mutable state.

One tick (Simulation.step):
    1. ARRIVE    requests with time == t arrive; the dispatcher decides a car for each; Simulation applies it
    2. SNAPSHOT  remember every car's floor at the start of t   (the positions.csv row for t)
    3. ACT       each car: controller decides an Action; mechanics executes it (move / stop / idle)
    4. CHECK     invariants (capacity, one floor per tick, ...)
    5. PUBLISH   a TickRecord goes to the trace and to any listeners
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from . import mechanics
from .config import SimConfig
from .context import DispatchContext
from .controllers.base import CarController
from .dispatchers.base import Dispatcher
from .events import CarFrame, Event, EventKind, TickRecord
from .feed import RequestFeed
from .invariants import check_tick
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
        events: list[Event] = []

        # 1. ARRIVE: decide (dispatcher, pure) then apply (here)
        ctx = DispatchContext(t=t, cfg=self.cfg, controller=self.controller)
        for r in self.feed.pop_due(t):
            p = Passenger(r)
            a = self.dispatcher.assign(p, self.cars, ctx)
            p.car_id = a.car.id
            p.overflowed = a.overflowed
            a.car.assigned.append(p)
            self.passengers.append(p)
            detail = f"({p.source}->{p.dest})" + ("  overflow: every car was fully booked" if a.overflowed else "")
            events.append(Event(t, EventKind.ASSIGN, a.car.id, a.car.floor, p.id, detail))

        # 2. SNAPSHOT: positions at the start of t
        floors_before = [car.floor for car in self.cars]

        # 3. ACT: decide (controller, pure) then execute (mechanics)
        actions = []
        for car in self.cars:
            action = self.controller.decide(car, self.cfg)
            actions.append(action)
            car_events = mechanics.execute_tick(car, action, t, self.cfg)
            self.delivered += sum(1 for e in car_events if e.kind is EventKind.ALIGHT)
            events.extend(car_events)

        # 4. CHECK
        if self.check_invariants:
            check_tick(self.cars, floors_before, t, self.cfg)

        # 5. PUBLISH
        record = TickRecord(
            t=t,
            cars=[
                CarFrame(
                    car_id=car.id,
                    floor=before,
                    action=action.kind.value,
                    direction=car.direction.label,
                    load=car.load,
                )
                for car, before, action in zip(self.cars, floors_before, actions)
            ],
            events=events,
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
