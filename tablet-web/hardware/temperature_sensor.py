"""MCP9808 temperature sensor, read at its full 0.0625 C resolution and returned in F.

The lab driver only gives whole degrees, which makes the wait estimate jumpy, so
this reads the temperature register directly.
"""
REG_TEMPERATURE = 0x05
REG_MANUFACTURER = 0x06


def _swap(word):
    """SMBus reads words low byte first; the MCP9808 sends the high byte first."""
    return ((word & 0xFF) << 8) | (word >> 8)


class Mcp9808Sensor:
    def __init__(self, bus, addr):
        self.bus = bus
        self.addr = addr
        if _swap(bus.read_word(addr, REG_MANUFACTURER)) != 0x0054:
            raise RuntimeError(f"The device at 0x{addr:02X} is not an MCP9808")

    def read_f(self):
        raw = _swap(self.bus.read_word(self.addr, REG_TEMPERATURE))
        celsius = (raw & 0x0FFF) / 16
        if raw & 0x1000:
            celsius -= 256
        return celsius * 9 / 5 + 32
