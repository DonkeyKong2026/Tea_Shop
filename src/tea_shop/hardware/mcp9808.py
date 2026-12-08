"""MCP9808 temperature sensor on the Pi's I2C bus (0.0625 degC resolution, about 0.25 degC accuracy)."""

AMBIENT_TEMPERATURE_REGISTER = 0x05
SIGN_BIT = 0x10
INTEGER_BITS = 0x0F
DEGREES_PER_COUNT = 1 / 16


def decode_celsius(upper_byte, lower_byte):
    """Temperature in degC from the two bytes of the ambient temperature register.

    The upper byte's low nibble and the lower byte hold the temperature in
    sixteenths of a degree; bit 4 of the upper byte is the sign. The top three
    bits are alarm flags and are ignored.
    """
    celsius = (upper_byte & INTEGER_BITS) * 16 + lower_byte * DEGREES_PER_COUNT
    if upper_byte & SIGN_BIT:
        celsius -= 256
    return celsius


class Mcp9808:
    """One MCP9808. `bus` is anything with smbus2's read_i2c_block_data; the Pi's bus 1 by default.

    The default bus is opened on the first reading, so a missing sensor or a
    disabled I2C bus only makes readings fail; it never stops the program starting.
    """

    def __init__(self, addr, bus=None):
        self.bus = bus
        self.addr = addr

    def temperature_c(self):
        """One reading in degC. Raises OSError if the bus can't be opened or the sensor doesn't answer."""
        if self.bus is None:
            import smbus2
            self.bus = smbus2.SMBus(1)
        upper_byte, lower_byte = self.bus.read_i2c_block_data(self.addr, AMBIENT_TEMPERATURE_REGISTER, 2)
        return decode_celsius(upper_byte, lower_byte)
