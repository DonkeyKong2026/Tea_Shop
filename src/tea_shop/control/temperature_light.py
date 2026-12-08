"""The temperature LED: on while the room is warmer than the threshold, off otherwise."""
import logging

LOG = logging.getLogger("tea_shop")


class TemperatureLight:
    """Reads a temperature sensor and switches an LED on above `threshold_c`, off at or below it.

    If the sensor can't be read, the LED is switched off so it never shows a
    stale warm reading.
    """

    def __init__(self, sensor, led, threshold_c):
        self.sensor = sensor
        self.led = led
        self.threshold_c = threshold_c
        self.is_on = None
        self.last_c = None

    def update(self):
        """Take one reading and set the LED. Returns the reading in degC, or None if it failed."""
        try:
            celsius = self.sensor.temperature_c()
        except OSError:
            if self.last_c is not None or self.is_on is None:
                LOG.warning("Temperature sensor not answering; temperature LED off")
            self.last_c = None
            self._set(False)
            return None
        self.last_c = celsius
        self._set(celsius > self.threshold_c)
        return celsius

    def _set(self, should_be_on):
        """Switch the LED only when its state changes."""
        if should_be_on == self.is_on:
            return
        if should_be_on:
            self.led.on()
        else:
            self.led.off()
        self.is_on = should_be_on
