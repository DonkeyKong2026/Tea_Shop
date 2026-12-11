from control.temperature_monitor import TemperatureMonitor
from hardware.sim import SimLight, SimSwitch
from interfaces import Band


def make():
    heater, light = SimSwitch(), SimLight()
    return TemperatureMonitor(heater, light), heater, light


def test_bands():
    monitor, _, _ = make()
    cases = [(49.9, Band.RED), (50.0, Band.YELLOW), (89.9, Band.YELLOW),
             (90.0, Band.GREEN), (100.0, Band.GREEN), (120.0, Band.GREEN)]
    for i, (temp, band) in enumerate(cases):
        assert monitor.update(temp, float(i)).band is band


def test_led_is_on_from_room_temperature_up():
    monitor, _, led = make()
    for i, (temp, on) in enumerate([(60.0, False), (73.3, False), (73.4, True), (95.0, True), (70.0, False)]):
        monitor.update(temp, float(i))
        assert led.is_on is on, temp


def test_heater_hysteresis():
    monitor, heater, _ = make()
    expected = [(80, True), (95, True), (100, False), (95, False), (89.9, True)]
    for i, (temp, on) in enumerate(expected):
        reading = monitor.update(temp, float(i))
        assert heater.is_on is on, temp
        assert reading.heater_on is on


def test_estimate_after_full_window():
    monitor, _, _ = make()
    monitor.update(70.0, 0.0)
    assert monitor.update(72.0, 60.0).minutes_left == 9


def test_estimate_none_before_window():
    monitor, _, _ = make()
    monitor.update(70.0, 0.0)
    assert monitor.update(71.0, 30.0).minutes_left is None


def test_estimate_none_when_falling():
    monitor, _, _ = make()
    monitor.update(72.0, 0.0)
    assert monitor.update(70.0, 60.0).minutes_left is None


def test_estimate_none_when_green():
    monitor, _, _ = make()
    monitor.update(85.0, 0.0)
    assert monitor.update(91.0, 60.0).minutes_left is None


# the thread
import time  # noqa: E402

from control.threads import TemperatureThread  # noqa: E402
from hardware.sim import RecordingSink, SimThermometer  # noqa: E402


def test_thread_warms_the_tea_and_publishes():
    heater, light, sink = SimSwitch(), SimLight(), RecordingSink()
    thread = TemperatureThread(SimThermometer(heater, 60.0), TemperatureMonitor(heater, light), sink, heater, 0.01)
    thread.start()
    time.sleep(0.15)
    thread.stop()
    thread.join(timeout=1)
    readings = [args[0] for name, args in sink.events if name == "temperature_changed"]
    assert readings and readings[-1].temp_f > readings[0].temp_f    # heater on, tea warming
    assert heater.is_on and light.is_on is False       # 60 F tea: below room temperature


class BrokenSensor:
    def read_f(self):
        raise OSError("I2C read failed")


def test_sensor_failure_turns_heater_off_and_reports():
    heater, sink = SimSwitch(), RecordingSink()
    heater.on()
    thread = TemperatureThread(BrokenSensor(), TemperatureMonitor(heater, SimLight()), sink, heater, 0.01)
    thread.start()
    thread.join(timeout=1)
    assert not thread.is_alive() and heater.is_on is False
    assert ("drink_failed", ("Temperature control failed - please call staff",)) in sink.events
