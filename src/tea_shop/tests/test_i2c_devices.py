from hardware.i2c_bus import I2cBus
from hardware.mcp23017 import Mcp23017


class FakeSmbus:
    """Stands in for smbus2.SMBus: records every byte write."""

    def __init__(self):
        self.writes = []

    def write_byte_data(self, addr, reg, value):
        self.writes.append((addr, reg, value))


def test_mcp23017_init_sets_all_outputs_low():
    fake = FakeSmbus()
    Mcp23017(I2cBus(bus=fake), 0x20)
    for write in [(0x20, 0x00, 0x00), (0x20, 0x01, 0x00), (0x20, 0x14, 0x00), (0x20, 0x15, 0x00)]:
        assert write in fake.writes


def test_mcp23017_set_pin_writes_latch():
    fake = FakeSmbus()
    mcp = Mcp23017(I2cBus(bus=fake), 0x20)
    mcp.set(1, True)
    assert fake.writes[-1] == (0x20, 0x14, 0b10)
    mcp.set(9, True)
    assert fake.writes[-1] == (0x20, 0x15, 0b10)
    mcp.all_off()
    assert (0x20, 0x14, 0) in fake.writes[-2:] and (0x20, 0x15, 0) in fake.writes[-2:]


def test_mcp23017_write_pins_changes_only_those_pins():
    fake = FakeSmbus()
    mcp = Mcp23017(I2cBus(bus=fake), 0x20)
    mcp.set(12, True)
    fake.writes.clear()
    mcp.write_pins((8, 9, 10, 11), (1, 0, 1, 0))
    assert fake.writes == [(0x20, 0x15, 0b00010101)]
    mcp.write_pins((2, 3, 8), (1, 1, 0))
    assert fake.writes[-2:] == [(0x20, 0x14, 0b1100), (0x20, 0x15, 0b00010100)]


def test_mcp23017_output_is_a_switch():
    fake = FakeSmbus()
    pour = Mcp23017(I2cBus(bus=fake), 0x20).output(0)
    pour.on()
    assert fake.writes[-1] == (0x20, 0x14, 0b1)
    pour.off()
    assert fake.writes[-1] == (0x20, 0x14, 0)
