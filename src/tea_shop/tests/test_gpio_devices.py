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


def test_stepper_quarter_turn_returns_true_and_releases(gpio):
    fake, devices = gpio
    stepper = devices.Stepper((23, 27, 22, 26))
    assert stepper.rotate_quarter() is True
    assert all(fake.levels[p] == 0 for p in stepper.pins)
    assert stepper.state == 50 % 4


def test_distance_timeout_is_none(gpio):
    _, devices = gpio
    assert devices.DistanceSensor(trig=5, echo=6).distance_m() is None


def test_screw_steps_forward_and_ends_low(gpio):
    fake, devices = gpio
    pulses = []
    output = fake.output
    fake.output = lambda pin, value: (pulses.append(value) if pin == 20 else None, output(pin, value))
    screw = devices.StepDirStepper(step_pin=20, dir_pin=21, steps=7)
    assert screw.move() is True
    assert pulses.count(1) == 7
    assert fake.levels[21] == 1 and fake.levels[20] == 0
