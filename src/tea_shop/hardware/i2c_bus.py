"""One shared I2C bus for the MCP23017 pin extender.

Every access holds a lock so messages from different threads never get mixed up.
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
