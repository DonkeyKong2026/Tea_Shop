"""One shared I2C bus for the MCP9808 and the MCP23017.

The temperature thread and the drink thread both use the bus, so every access
holds a lock so their messages never get mixed up.
"""
import threading


class I2cBus:
    def __init__(self, bus=None):
        if bus is None:
            import smbus2
            bus = smbus2.SMBus(1)
        self.bus = bus
        self.lock = threading.Lock()

    def read_word(self, addr, reg):
        with self.lock:
            return self.bus.read_word_data(addr, reg)

    def write_byte(self, addr, reg, value):
        with self.lock:
            self.bus.write_byte_data(addr, reg, value)
