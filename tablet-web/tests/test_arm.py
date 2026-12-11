"""The claw arm's paths and coil outputs, checked without any hardware."""
import sys
import types

import pytest

import settings
from hardware import arm

PICKUP = settings.ARM_PICKUP_MM
START = settings.ARM_START_DEG


def plan(**changes):
    args = dict(pickup_mm=PICKUP, lift_mm=settings.ARM_LIFT_MM, turn_deg=settings.ARM_TURN_DEG, start_deg=START)
    args.update(changes)
    return arm.plan_paths(**args)


def test_angles_and_position_are_inverses():
    for point in ([300, -50, 125], [300, 50, 125], [280, 0, 140]):
        assert arm.arm_position(arm.arm_angles(*point)) == pytest.approx(point, abs=1e-6)


def test_out_of_reach_raises():
    with pytest.raises(ValueError, match="out of reach"):
        arm.arm_angles(500, 0, 100)


def test_shoulder_limits_are_enforced():
    with pytest.raises(ValueError, match="shoulder"):
        arm.arm_angles(150, 0, 250)


def test_delivery_grabs_the_cup_lifts_turns_and_goes_home():
    paths = plan()
    cup_rim = [PICKUP[0], PICKUP[1], PICKUP[2] + arm.CUP_H]
    assert paths["approach"][0] == pytest.approx(paths["rest"], abs=1e-6)
    assert paths["approach"][-1] == pytest.approx(arm.arm_angles(*cup_rim))
    above = [cup_rim[0], cup_rim[1], cup_rim[2] + settings.ARM_LIFT_MM]
    assert paths["lift"][-1] == pytest.approx(arm.arm_angles(*above))
    lifted, turned = paths["turn"][0], paths["turn"][-1]
    assert turned[0] == pytest.approx(lifted[0] - settings.ARM_TURN_DEG) and turned[1:] == pytest.approx(lifted[1:])
    assert paths["home"][0] == pytest.approx(turned)
    assert paths["home"][-1] == pytest.approx(paths["rest"])


def test_the_way_in_arcs_over_the_straight_line():
    straight = arm.arm_position(START)
    paths = plan()
    heights = [arm.arm_position(p)[2] for p in paths["approach"]]
    cup_z = PICKUP[2] + arm.CUP_H
    line_mid = (straight[2] + cup_z) / 2
    assert max(heights[len(heights) // 2 - 2:len(heights) // 2 + 3]) > line_mid + settings.ARM_LIFT_MM * 0.9


def test_moves_start_and_stop_gently():
    paths = plan()["approach"]
    first, second = [abs(b - a) for a, b in zip(paths[0], paths[1])], [abs(b - a) for a, b in zip(paths[1], paths[2])]
    middle = [abs(b - a) for a, b in zip(paths[25], paths[26])]
    assert max(first) < max(middle) / 10 and max(second) < max(middle)


def test_a_cup_position_out_of_reach_is_refused_before_anything_moves():
    with pytest.raises(ValueError):
        plan(pickup_mm=(600, 0, 50))


class FakeMcp:
    def __init__(self):
        self.words = []

    def write_all(self, word):
        self.words.append(word)

    def all_off(self):
        self.words.append(0)


@pytest.fixture
def fake_gpio(monkeypatch):
    gpio = types.SimpleNamespace(OUT=0, setup=lambda *a: None,
                                 PWM=lambda pin, hz: types.SimpleNamespace(start=lambda d: None,
                                                                           ChangeDutyCycle=lambda d: None,
                                                                           stop=lambda: None))
    rpi = types.ModuleType("RPi")
    rpi.GPIO = gpio
    monkeypatch.setitem(sys.modules, "RPi", rpi)
    monkeypatch.setitem(sys.modules, "RPi.GPIO", gpio)
    monkeypatch.setattr(arm.time, "sleep", lambda s: None)


COILS = ((0, 1, 2, 3), (4, 5, 6, 7), (8, 9, 10, 11))


def test_coil_word_puts_each_joint_on_its_own_pins(fake_gpio):
    a = arm.Arm(FakeMcp(), 12, COILS, PICKUP, 30, 90, START, 0, 0, 0, 0, 0)
    a.steps = [0, 1, 2]
    assert a.coil_word() == 0b1010_0110_0101


def test_a_delivery_returns_to_start_and_keeps_holding(fake_gpio):
    mcp = FakeMcp()
    a = arm.Arm(mcp, 12, COILS, PICKUP, 30, 90, START, 0, 0, 0, 0, 0)
    start = list(a.steps)
    assert a.move() is True
    assert a.steps == start
    assert len(mcp.words) > 100 and mcp.words[-1] != 0
    a.stop()
    assert mcp.words[-1] == 0
