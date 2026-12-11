"""MCP23017 pin extender: 16 extra on/off output pins over I2C.

Pins 0-7 are GPA0-GPA7 and pins 8-15 are GPB0-GPB7. There's no PWM and it isn't
fast, so only use it for simple on/off parts.
"""
IODIRA = 0x00   # direction, bank A (0 = output)
IODIRB = 0x01
OLATA = 0x14    # output latch, bank A
OLATB = 0x15


class Mcp23017:
    def __init__(self, bus, addr):
        self.bus = bus
        self.addr = addr
        self.latch = 0   # 16 bits: bit n = pin n
        self.bus.write_byte(addr, IODIRA, 0x00)
        self.bus.write_byte(addr, IODIRB, 0x00)
        self.bus.write_byte(addr, OLATA, 0x00)
        self.bus.write_byte(addr, OLATB, 0x00)

    def set(self, pin, value):
        if value:
            self.latch |= 1 << pin
        else:
            self.latch &= ~(1 << pin)
        if pin < 8:
            self.bus.write_byte(self.addr, OLATA, self.latch & 0xFF)
        else:
            self.bus.write_byte(self.addr, OLATB, (self.latch >> 8) & 0xFF)

    def write_bank_b(self, value):
        """Set all eight GPB pins at once (bit 0 = GPB0), in one I2C write."""
        self.latch = (self.latch & 0x00FF) | ((value & 0xFF) << 8)
        self.bus.write_byte(self.addr, OLATB, value & 0xFF)

    def write_all(self, value):
        """Set all sixteen pins at once (bit n = pin n), in one I2C message."""
        self.latch = value & 0xFFFF
        self.bus.write_block(self.addr, OLATA, [self.latch & 0xFF, self.latch >> 8])

    def all_off(self):
        self.latch = 0
        self.bus.write_byte(self.addr, OLATA, 0x00)
        self.bus.write_byte(self.addr, OLATB, 0x00)

    def output(self, pin):
        return McpOutput(self, pin)


class McpOutput:
    """One extender pin used as an on/off switch."""

    def __init__(self, mcp, pin):
        self.mcp = mcp
        self.pin = pin

    def on(self):
        self.mcp.set(self.pin, True)

    def off(self):
        self.mcp.set(self.pin, False)
