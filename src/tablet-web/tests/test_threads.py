import time

from control.temperature_monitor import TemperatureMonitor
from control.threads import TemperatureThread
from hardware.sim import RecordingSink, SimLight, SimSwitch, SimTemperatureSensor


def names(sink):
    return [name for name, _ in sink.events]


def test_temperature_thread_publishes_and_stops():
    heater, sink = SimSwitch(), RecordingSink()
    monitor = TemperatureMonitor(heater, SimLight())
    thread = TemperatureThread([SimTemperatureSensor(heater)], monitor, sink, heater, period_s=0.01)
    thread.start()
    time.sleep(0.1)
    thread.stop()
    thread.join(timeout=1)
    assert not thread.is_alive()
    assert "temperature_changed" in names(sink)


class BrokenSensor:
    def read_f(self):
        raise OSError("I2C read failed")


def test_temperature_thread_sensor_failure_turns_heater_off():
    heater, sink = SimSwitch(), RecordingSink()
    heater.on()
    monitor = TemperatureMonitor(heater, SimLight())
    thread = TemperatureThread([BrokenSensor()], monitor, sink, heater, period_s=0.01)
    thread.start()
    thread.join(timeout=1)
    assert heater.is_on is False
    assert "error" in names(sink)


class BrokenLight:
    def __init__(self):
        self.calls = 0

    def show(self, band):
        self.calls += 1
        if self.calls >= 2:
            raise RuntimeError("PWM error")


def test_temperature_thread_any_failure_turns_heater_off():
    heater, sink = SimSwitch(), RecordingSink()
    monitor = TemperatureMonitor(heater, BrokenLight())
    thread = TemperatureThread([SimTemperatureSensor(heater)], monitor, sink, heater, period_s=0.01)
    thread.start()
    thread.join(timeout=1)
    assert not thread.is_alive()
    assert heater.is_on is False
    assert "error" in names(sink)
