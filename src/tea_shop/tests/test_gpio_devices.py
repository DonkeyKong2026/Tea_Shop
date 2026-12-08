"""Smoke tests for gpio_devices with a fake RPi.GPIO module (no Pi needed)."""
import sys
import types

import pytest


class FakePwm:
    def __init__(self, pin, freq):
        self.duty = []

    def start(self, duty):
        self.duty.append(duty)

    def ChangeDutyCycle(self, duty):
        self.duty.append(duty)


@pytest.fixture
def gpio(monkeypatch):
    fake = types.SimpleNamespace(BCM="BCM", OUT="OUT", IN="IN", HIGH=1, LOW=0, levels={})
    fake.setwarnings = lambda flag: None
    fake.setmode = lambda mode: None
    fake.cleanup = lambda *a: None
    fake.setup = lambda pin, mode, initial=None: fake.levels.__setitem__(pin, initial)
    fake.output = lambda pin, value: fake.levels.__setitem__(pin, value)
    fake.input = lambda pin: 0   # echo never rises: always a timeout
    fake.PWM = FakePwm
    package = types.ModuleType("RPi")
    package.GPIO = fake
    monkeypatch.setitem(sys.modules, "RPi", package)
    monkeypatch.setitem(sys.modules, "RPi.GPIO", fake)
    monkeypatch.delitem(sys.modules, "hardware.gpio_devices", raising=False)
    import hardware.gpio_devices as devices
    monkeypatch.setattr(devices.time, "sleep", lambda s: None)
    return fake, devices


def coil_history(fake, pins):
    """Record the IN1-IN4 levels after every GPIO write to these pins."""
    history = []
    output = fake.output

    def recording_output(pin, value):
        output(pin, value)
        if pin == pins[-1]:
            history.append(tuple(fake.levels[p] for p in pins))

    fake.output = recording_output
    return history


def test_stepper_walks_the_coil_sequence_then_releases(gpio):
    fake, devices = gpio
    from hardware.drv8833 import FULL_STEPS
    pins = (23, 27, 22, 26)
    history = coil_history(fake, pins)
    assert devices.Stepper(pins, steps=5, step_delay_s=0).rotate_quarter() is True
    assert history[:6] == [FULL_STEPS[k % 4] for k in range(6)]
    assert history[-1] == (0, 0, 0, 0)


def test_reversed_stepper_walks_backwards(gpio):
    fake, devices = gpio
    from hardware.drv8833 import FULL_STEPS
    pins = (20, 21, 16, 13)
    history = coil_history(fake, pins)
    devices.Stepper(pins, steps=3, step_delay_s=0, reversed=True).move()
    assert history[:4] == [FULL_STEPS[0], FULL_STEPS[3], FULL_STEPS[2], FULL_STEPS[1]]


def test_distance_timeout_is_none(gpio):
    _, devices = gpio
    assert devices.DistanceSensor(trig=5, echo=6).distance_m() is None


class FakeOutputs:
    """Records the pin levels the arm writes."""

    def __init__(self):
        self.levels = {}
        self.writes = []

    def write_pins(self, pins, levels):
        self.levels.update(zip(pins, levels))
        self.writes.append(dict(zip(pins, levels)))


ARM_PINS = ((10, 11, 18, 19), (7, 8, 14, 15))


def make_arm(reversed_joints=(False, False)):
    """An arm on fake outputs, with the machine's usual pickup and stand points."""
    from hardware.arm import Arm
    outputs = FakeOutputs()
    return Arm(outputs, 12, ARM_PINS, reversed_joints, (300, -50, 50), (300, 50, 50), 0, 0), outputs


def test_arm_steps_the_base_coils_and_leaves_the_shoulder_alone(gpio):
    from hardware.arm import START, STEPS_PER_DEG
    from hardware.drv8833 import FULL_STEPS
    arm, outputs = make_arm()
    arm._move_to([START[0] + 3 / STEPS_PER_DEG[0], START[1]], 0)
    assert [tuple(w[p] for p in ARM_PINS[0]) for w in outputs.writes] == [FULL_STEPS[1], FULL_STEPS[2], FULL_STEPS[3]]
    assert all(set(w) == set(ARM_PINS[0]) for w in outputs.writes)


def test_reversed_joint_steps_the_other_way(gpio):
    from hardware.arm import START, STEPS_PER_DEG
    from hardware.drv8833 import FULL_STEPS
    arm, outputs = make_arm(reversed_joints=(False, True))
    arm._move_to([START[0], START[1] + 2 / STEPS_PER_DEG[1]], 0)
    assert [tuple(w[p] for p in ARM_PINS[1]) for w in outputs.writes] == [FULL_STEPS[3], FULL_STEPS[2]]


def test_arm_releases_every_coil_after_a_delivery(gpio, monkeypatch):
    from hardware import arm as arm_module
    monkeypatch.setattr(arm_module.time, "sleep", lambda s: None)
    arm, outputs = make_arm()
    assert arm.move() is True
    assert all(level == 0 for level in outputs.levels.values())
    assert set(outputs.levels) == {pin for joint in ARM_PINS for pin in joint}


def test_output_pins_start_low_and_switch(gpio):
    fake, devices = gpio
    pump = devices.OutputPin(17)
    assert fake.levels[17] == 0
    pump.on()
    assert fake.levels[17] == 1
    pump.off()
    assert fake.levels[17] == 0


def test_output_pin_group_writes_only_the_named_pins_and_turns_all_off(gpio):
    fake, devices = gpio
    group = devices.OutputPins((10, 11, 18, 19))
    group.write_pins((10, 18), (1, 1))
    assert [fake.levels[p] for p in (10, 11, 18, 19)] == [1, 0, 1, 0]
    group.all_off()
    assert [fake.levels[p] for p in (10, 11, 18, 19)] == [0, 0, 0, 0]
