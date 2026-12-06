"""LOOK's next_stop, table-driven: given a car state, where does it plan to open its doors next?"""

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.model import ActionKind, Car, Direction, Passenger, Request, Stop

UP, DOWN, IDLE = Direction.UP, Direction.DOWN, Direction.IDLE
CFG = SimConfig(n_floors=20, capacity=2)
LOOK = LookController()


def car(floor, direction=IDLE, riders=(), waiting=()):
    c = Car(id=0, floor=floor, direction=direction)
    for i, (s, d) in enumerate(riders):
        p = Passenger(Request(0, f"r{i}", s, d), car_id=0, board_time=0)
        c.riders.append(p)
    for i, (s, d) in enumerate(waiting):
        c.assigned.append(Passenger(Request(0, f"w{i}", s, d), car_id=0))
    return c


@pytest.mark.parametrize("state, expected", [
    # nothing to do
    (car(5), None),
    # idle: head to the nearest target; a pickup right here takes the passenger's direction
    (car(5, waiting=[(9, 12)]), Stop(9, UP)),
    (car(5, waiting=[(5, 2)]), Stop(5, DOWN)),
    # moving up: nearest work ahead that fits the sweep (drop-off or up-pickup)
    (car(5, UP, riders=[(1, 12)], waiting=[(8, 15)]), Stop(8, UP)),
    # an up-pickup behind the car waits; the car keeps going up first
    (car(5, UP, riders=[(1, 12)], waiting=[(3, 9)]), Stop(12, UP)),
    # down-pickup ahead and nothing else: go to the farthest one, turn around there
    (car(5, UP, waiting=[(9, 1), (12, 2)]), Stop(12, DOWN)),
    # nothing ahead at all: reverse
    (car(10, UP, waiting=[(3, 1)]), Stop(3, DOWN)),
    # nothing ahead; an up-pickup below: go down to it and turn up there
    (car(10, UP, waiting=[(3, 9)]), Stop(3, UP)),
    # riders' drop-offs come before turning for a pickup
    (car(5, UP, riders=[(1, 7)], waiting=[(9, 1)]), Stop(7, UP)),
])
def test_next_stop(state, expected):
    assert LOOK.next_stop(state, CFG) == expected


def test_full_car_ignores_pickups():
    full = car(5, UP, riders=[(1, 12), (1, 15)], waiting=[(8, 14)])   # capacity 2
    assert LOOK.next_stop(full, CFG) == Stop(12, UP)


def test_decide_derives_the_action_from_next_stop():
    assert LOOK.decide(car(5), CFG).kind is ActionKind.IDLE
    move = LOOK.decide(car(5, waiting=[(9, 12)]), CFG)
    assert (move.kind, move.direction) == (ActionKind.MOVE, UP)
    stop = LOOK.decide(car(5, UP, waiting=[(5, 2)]), CFG)
    assert (stop.kind, stop.direction) == (ActionKind.STOP, DOWN)   # turnaround happens on arrival
