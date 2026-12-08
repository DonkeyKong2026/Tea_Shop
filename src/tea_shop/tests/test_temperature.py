"""The MCP9808 reading and the temperature LED, checked without any hardware."""
import pytest

from control.temperature_light import TemperatureLight
from hardware.mcp9808 import Mcp9808, decode_celsius
from hardware.sim import SimSwitch, SimTemperature


class FakeBus:
    """Stands in for smbus2.SMBus: returns fixed register bytes and records each read."""

    def __init__(self, register_bytes):
        self.register_bytes = register_bytes
        self.reads = []

    def read_i2c_block_data(self, addr, register, length):
        self.reads.append((addr, register, length))
        return list(self.register_bytes)


class BrokenSensor:
    def temperature_c(self):
        raise OSError("no answer")


@pytest.mark.parametrize("upper_byte, lower_byte, celsius", [
    (0x01, 0x90, 25.0),
    (0x01, 0x71, 23.0625),
    (0xC1, 0x90, 25.0),
    (0x00, 0x00, 0.0),
    (0x1F, 0xF0, -1.0),
])
def test_register_bytes_decode_to_celsius(upper_byte, lower_byte, celsius):
    assert decode_celsius(upper_byte, lower_byte) == pytest.approx(celsius)


def test_sensor_reads_the_ambient_temperature_register():
    bus = FakeBus((0x01, 0x90))
    assert Mcp9808(0x18, bus).temperature_c() == pytest.approx(25.0)
    assert bus.reads == [(0x18, 0x05, 2)]


def test_led_is_on_only_above_room_temperature():
    sensor = SimTemperature(22.0)
    led = SimSwitch()
    light = TemperatureLight(sensor, led, threshold_c=23.0)
    light.update()
    assert led.is_on is False
    sensor.celsius = 23.0
    light.update()
    assert led.is_on is False
    sensor.celsius = 23.1
    light.update()
    assert led.is_on is True
    sensor.celsius = 22.9
    light.update()
    assert led.is_on is False


def test_led_goes_off_when_the_sensor_stops_answering():
    led = SimSwitch()
    light = TemperatureLight(SimTemperature(30.0), led, threshold_c=23.0)
    light.update()
    assert led.is_on is True
    light.sensor = BrokenSensor()
    assert light.update() is None
    assert led.is_on is False


def test_sim_warm_key_crosses_room_temperature():
    sensor = SimTemperature(22.0)
    sensor.toggle_warm()
    assert sensor.temperature_c() == pytest.approx(24.0)
    sensor.toggle_warm()
    assert sensor.temperature_c() == pytest.approx(22.0)
