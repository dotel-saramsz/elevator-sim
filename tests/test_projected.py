"""Projected capacity check: room iff, with you added, nobody is left at their floor because the car is full."""

import pytest

from elevator_sim.config import SimConfig
from elevator_sim.controllers import LookController
from elevator_sim.dispatchers import Conservative, DispatchContext, Projected
from elevator_sim.factory import options
from elevator_sim.model import Car, Direction, Passenger, Request

from .helpers import random_requests, sim


def ctx(t, floors=10, capacity=2):
    return DispatchContext(t=t, cfg=SimConfig(n_floors=floors, capacity=capacity), controller=LookController())


def rider(pid, source, dest):
    return Passenger(Request(0, pid, source, dest), car_id=0, board_time=0)


def waiting(pid, source, dest):
    return Passenger(Request(0, pid, source, dest), car_id=0)


def test_three_algos_at_t4():
    """E1 at floor 4 heading up, P2 riding to 4, P1 waiting at 7. Conservative: 2 of 2 seats booked. But P2 leaves at 4
    and P1 boards at 7, after P3 (4 -> 6) is gone, so no leg ever carries more than 2."""
    car = Car(0, 4, Direction.UP)
    car.riders = [rider("P2", 3, 4)]
    car.assigned = [waiting("P1", 7, 3)]
    p3 = Passenger(Request(4, "P3", 4, 6))
    assert not Conservative().has_room(car, p3, ctx(4, floors=8))
    assert Projected().has_room(car, p3, ctx(4, floors=8))


def test_a_later_request_cannot_take_a_promised_seat():
    """Capacity 1. Ann was promised 3 -> 8. Bob asks 2 -> 6: his ride overlaps hers (3..6), so if he boards first,
    the leg 3 -> 6 would carry 2. No room for Bob, even though the car is empty right now."""
    car = Car(0, 1, Direction.IDLE)
    car.assigned = [waiting("Ann", 3, 8)]
    bob = Passenger(Request(0, "Bob", 2, 6))
    assert not Projected().has_room(car, bob, ctx(0, capacity=1))


def test_back_to_back_rides_share_one_seat():
    """Capacity 1. Ann 3 -> 8 is promised; Cat asks 1 -> 3. Cat gets off at 3 before Ann boards there: room."""
    car = Car(0, 1, Direction.IDLE)
    car.assigned = [waiting("Ann", 3, 8)]
    cat = Passenger(Request(0, "Cat", 1, 3))
    assert Projected().has_room(car, cat, ctx(0, capacity=1))


def test_full_car_bumps_the_new_passenger():
    """Capacity 2, both riders go to 9. A passenger at 5 going up can't fit when the car passes."""
    car = Car(0, 2, Direction.UP)
    car.riders = [rider("a", 1, 9), rider("b", 1, 9)]
    assert not Projected().has_room(car, Passenger(Request(0, "p", 5, 7)), ctx(0))


def test_projected_is_registered_with_no_tag():
    checks = {c["name"] for c in options()["capacity_checks"]}
    assert "projected" in checks
    assert Projected.tag == ""


@pytest.mark.parametrize("dispatcher", ["round_robin", "nearest_car"])
@pytest.mark.parametrize("n_cars", [1, 2, 4])
@pytest.mark.parametrize("seed", range(6))
def test_projected_delivers_everyone(dispatcher, n_cars, seed):
    reqs = random_requests(seed, n=80, floors=20, horizon=100)
    s = sim(reqs, dispatcher=dispatcher, capacity_check="projected", n_floors=20, n_cars=n_cars,
            capacity=1 + seed % 5)
    s.run()
    assert all(p.total is not None for p in s.passengers)
