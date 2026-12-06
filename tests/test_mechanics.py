"""Mechanics: given a car and an action, what changes and which events fire."""

import pytest

from elevator_sim import mechanics
from elevator_sim.config import SimConfig
from elevator_sim.events import EventKind
from elevator_sim.model import Action, ActionKind, Car, Direction, Passenger, Request

CFG = SimConfig(n_floors=10, capacity=2)


def waiting(pid, s, d, t=0):
    return Passenger(Request(t, pid, s, d), car_id=0)


def test_move_goes_exactly_one_floor():
    c = Car(id=0, floor=4)
    mechanics.execute_tick(c, Action(ActionKind.MOVE, Direction.UP), 0, CFG)
    assert (c.floor, c.direction) == (5, Direction.UP)


def test_cannot_leave_the_building():
    c = Car(id=0, floor=10)
    with pytest.raises(RuntimeError):
        mechanics.execute_tick(c, Action(ActionKind.MOVE, Direction.UP), 0, CFG)


def test_open_doors_alights_before_boarding_and_respects_capacity():
    c = Car(id=0, floor=3, direction=Direction.UP)
    rider = Passenger(Request(0, "off", 1, 3), car_id=0, board_time=0)
    c.riders = [rider, Passenger(Request(0, "stay", 1, 9), car_id=0, board_time=0)]
    c.assigned = [waiting("new2", 3, 8, t=2), waiting("new1", 3, 7, t=1), waiting("down", 3, 1, t=0)]

    events = mechanics.open_doors(c, 5, CFG)

    assert rider.alight_time == 5
    assert [p.id for p in c.riders] == ["stay", "new1"]          # one seat freed; oldest up-passenger takes it
    assert [p.id for p in c.assigned] == ["new2", "down"]        # no seat / wrong direction
    kinds = [(e.kind, e.passenger_id) for e in events]
    assert kinds == [(EventKind.ALIGHT, "off"), (EventKind.BOARD, "new1"), (EventKind.CAR_FULL, "new2")]


def test_stop_sets_direction_before_boarding():
    c = Car(id=0, floor=6, direction=Direction.UP)
    c.assigned = [waiting("d", 6, 2)]
    mechanics.execute_tick(c, Action(ActionKind.STOP, Direction.DOWN), 4, CFG)
    assert c.direction is Direction.DOWN and [p.id for p in c.riders] == ["d"]


def test_stop_ticks_hold_the_doors_open():
    cfg = SimConfig(n_floors=10, stop_ticks=3)
    c = Car(id=0, floor=2, direction=Direction.UP)
    mechanics.execute_tick(c, Action(ActionKind.STOP, Direction.UP), 0, cfg)
    assert c.dwell_left == 2
    mechanics.execute_tick(c, Action(ActionKind.DWELL, Direction.UP), 1, cfg)
    assert c.dwell_left == 1 and c.floor == 2
