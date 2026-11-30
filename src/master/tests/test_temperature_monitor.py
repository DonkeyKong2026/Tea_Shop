from control.temperature_monitor import TemperatureMonitor
from hardware.sim import SimLight, SimSwitch
from interfaces import Band


def make():
    heater, light = SimSwitch(), SimLight()
    return TemperatureMonitor(heater, light), heater, light


def test_bands():
    monitor, _, light = make()
    cases = [(49.9, Band.RED), (50.0, Band.YELLOW), (89.9, Band.YELLOW),
             (90.0, Band.GREEN), (100.0, Band.GREEN), (120.0, Band.GREEN)]
    for i, (temp, band) in enumerate(cases):
        assert monitor.update(temp, float(i)).band is band
        assert light.band is band


def test_heater_hysteresis():
    monitor, heater, _ = make()
    expected = [(80, True), (95, True), (100, False), (95, False), (89.9, True)]
    for i, (temp, on) in enumerate(expected):
        reading = monitor.update(temp, float(i))
        assert heater.is_on is on, temp
        assert reading.heater_on is on


def test_orders_open_only_green():
    monitor, _, _ = make()
    assert monitor.update(89.9, 0.0).orders_open is False
    assert monitor.update(90.0, 1.0).orders_open is True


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
