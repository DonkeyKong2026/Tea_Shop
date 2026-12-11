"""The guided turn: fast for most of the way, then creep until the cup sensor sees the cup."""
import pytest

from control.guided_turn import GuidedTurn


class FakeStepper:
    def __init__(self):
        self.steps = 0
        self.delays = []
        self.held = self.released = False

    def hold(self):
        self.held = True

    def step(self, delay=None):
        self.steps += 1
        self.delays.append(delay)

    def release(self):
        self.released = True


class CupAt:
    """A cup that comes into the sensor's view once the table has turned `arrive` steps."""

    def __init__(self, stepper, arrive, distance_m=0.05):
        self.stepper = stepper
        self.arrive = arrive
        self.distance = distance_m

    def distance_m(self):
        return self.distance if self.stepper.steps >= self.arrive else 0.40


def turn(arrive, **kw):
    stepper = FakeStepper()
    guided = GuidedTurn(stepper, CupAt(stepper, arrive), target_m=0.05, tolerance_m=0.02,
                        fast_steps=40, max_steps=65, readings=2, log=lambda _: None, **kw)
    return guided, stepper


def test_stops_as_soon_as_the_cup_is_seen_twice():
    guided, stepper = turn(arrive=48)
    assert guided.rotate_quarter() is True
    assert stepper.steps == 49                          # seen at 48 and 49, then stop
    assert guided.last_steps == 49
    assert stepper.held and stepper.released


def test_fast_then_creep():
    guided, stepper = turn(arrive=45)
    guided.rotate_quarter()
    assert stepper.delays[:40] == [None] * 40          # full speed for the first 40 steps
    assert set(stepper.delays[40:]) == {0.06}          # then one ping per creeping step


def test_never_stops_before_the_fast_steps():
    guided, stepper = turn(arrive=0)                    # cup "visible" from the start
    guided.rotate_quarter()
    assert stepper.steps == 42                           # 40 fast, then 2 good pings


def test_extra_steps_centre_the_cup():
    guided, stepper = turn(arrive=48, extra_steps=3)
    guided.rotate_quarter()
    assert stepper.steps == 52


def test_no_cup_stops_at_max_steps_and_releases():
    guided, stepper = turn(arrive=999)
    with pytest.raises(RuntimeError, match="no cup at the boba station"):
        guided.rotate_quarter()
    assert stepper.steps == 65 and stepper.released


def test_one_good_reading_is_not_enough():
    stepper = FakeStepper()
    readings = iter([0.05, 0.40, 0.05, 0.05])
    sensor = type("S", (), {"distance_m": lambda self: next(readings)})()
    guided = GuidedTurn(stepper, sensor, 0.05, 0.02, fast_steps=0, max_steps=10, readings=2,
                        log=lambda _: None)
    guided.rotate_quarter()
    assert stepper.steps == 4
