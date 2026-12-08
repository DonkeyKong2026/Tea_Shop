import pytest

from hardware.i2c_bus import I2cBus
from hardware.mcp23017 import Mcp23017
from hardware.temperature_sensor import Mcp9808Sensor


class FakeSmbus:
    """Stands in for smbus2.SMBus: words to read, and a list of byte writes."""

    def __init__(self, words=None):
        self.words = words or {}
        self.writes = []

    def read_word_data(self, addr, reg):
        return self.words[(addr, reg)]

    def write_byte_data(self, addr, reg, value):
        self.writes.append((addr, reg, value))


MCP9808_ID = {(0x18, 0x06): 0x5400}   # 0x0054 after the byte swap


def test_mcp23017_init_sets_all_outputs_low():
    fake = FakeSmbus()
    Mcp23017(I2cBus(bus=fake))
    for write in [(0x20, 0x00, 0x00), (0x20, 0x01, 0x00), (0x20, 0x14, 0x00), (0x20, 0x15, 0x00)]:
        assert write in fake.writes


def test_mcp23017_set_pin_writes_latch():
    fake = FakeSmbus()
    mcp = Mcp23017(I2cBus(bus=fake))
    mcp.set(1, True)
    assert fake.writes[-1] == (0x20, 0x14, 0b10)
    mcp.set(9, True)
    assert fake.writes[-1] == (0x20, 0x15, 0b10)
    mcp.all_off()
    assert (0x20, 0x14, 0) in fake.writes[-2:] and (0x20, 0x15, 0) in fake.writes[-2:]


def test_mcp23017_output_is_a_switch():
    fake = FakeSmbus()
    pour = Mcp23017(I2cBus(bus=fake)).output(0)
    pour.on()
    assert fake.writes[-1] == (0x20, 0x14, 0b1)
    pour.off()
    assert fake.writes[-1] == (0x20, 0x14, 0)


def test_mcp9808_converts_to_fahrenheit():
    fake = FakeSmbus({**MCP9808_ID, (0x18, 0x05): 0x9001})   # device bytes 0x01 0x90 = 25.0 C
    assert Mcp9808Sensor(I2cBus(bus=fake)).read_f() == pytest.approx(77.0)


def test_mcp9808_negative():
    fake = FakeSmbus({**MCP9808_ID, (0x18, 0x05): 0x601F})   # device bytes 0x1F 0x60 = -10.0 C
    assert Mcp9808Sensor(I2cBus(bus=fake)).read_f() == pytest.approx(14.0)


def test_mcp9808_wrong_chip_raises():
    fake = FakeSmbus({(0x18, 0x06): 0x1234})
    with pytest.raises(RuntimeError):
        Mcp9808Sensor(I2cBus(bus=fake))
