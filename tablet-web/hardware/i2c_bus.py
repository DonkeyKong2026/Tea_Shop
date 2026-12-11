"""One shared I2C bus for the MCP23017 pin extender and the MCP9808 temperature sensor.

Every access holds a lock, so messages from different threads can't get mixed together.
"""
import threading


class I2cBus:
    def __init__(self, bus=None):
        if bus is None:
            import smbus2
            bus = smbus2.SMBus(1)
        self.bus = bus
        self.lock = threading.Lock()

    def write_byte(self, addr, reg, value):
        with self.lock:
            self.bus.write_byte_data(addr, reg, value)

    def write_block(self, addr, reg, values):
        """Write several registers in a row, starting at `reg`, in one message."""
        with self.lock:
            self.bus.write_i2c_block_data(addr, reg, list(values))

    def read_word(self, addr, reg):
        with self.lock:
            return self.bus.read_word_data(addr, reg)
