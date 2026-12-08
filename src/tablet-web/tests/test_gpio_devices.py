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


def test_heater_active_high_levels(gpio):
    fake, devices = gpio
    heater = devices.Heater(pin=18, active_high=True)
    assert fake.levels[18] == 0
    heater.on()
    assert fake.levels[18] == 1


def test_heater_active_low_levels(gpio):
    fake, devices = gpio
    heater = devices.Heater(pin=18, active_high=False)
    assert fake.levels[18] == 1
    heater.on()
    assert fake.levels[18] == 0


def test_stepper_quarter_turn_returns_true_and_releases(gpio):
    fake, devices = gpio
    stepper = devices.Stepper()
    assert stepper.rotate_quarter() is True
    assert all(fake.levels[p] == 0 for p in stepper.pins)
    assert stepper.state == 50 % 4


def test_shaker_returns_true(gpio):
    _, devices = gpio
    assert devices.Shaker().move() is True


def test_distance_timeout_is_not_close(gpio):
    _, devices = gpio
    assert devices.DistanceSensor().is_close() is False
