"""Temperature rules: the red LED, the heater, the temperature band and the wait estimate.

It knows nothing about real hardware. It's handed a heater and an LED (both
Switches), plus the temperature and the time.
"""
import math
from collections import deque

from interfaces import Band, TemperatureReading


class TemperatureMonitor:
    def __init__(self, heater, led, cold_f=50.0, serve_f=90.0, off_f=100.0, room_f=73.4, window_s=60.0):
        self.heater = heater
        self.led = led
        self.room_f = room_f
        self.cold_f = cold_f
        self.serve_f = serve_f
        self.off_f = off_f
        self.window_s = window_s
        self.heater_on = False
        self.samples = deque()   # (time_s, temp_f)

    def update(self, temp_f, now_s):
        """Set the LED and heater for this reading, and return it with a wait estimate."""
        band = self._band(temp_f)
        # The red LED is on from room temperature up.
        if temp_f >= self.room_f:
            self.led.on()
        else:
            self.led.off()

        # Heater on below serving temperature, off at the top of the green band,
        # unchanged in between (so it doesn't click on and off constantly).
        if temp_f < self.serve_f:
            self.heater_on = True
        elif temp_f >= self.off_f:
            self.heater_on = False
        if self.heater_on:
            self.heater.on()
        else:
            self.heater.off()

        return TemperatureReading(temp_f, band, self._estimate(temp_f, now_s), self.heater_on)

    def _band(self, temp_f):
        if temp_f < self.cold_f:
            return Band.RED
        if temp_f < self.serve_f:
            return Band.YELLOW
        return Band.GREEN

    def _estimate(self, temp_f, now_s):
        """Minutes until serving temperature, based on how fast it heated over the last window."""
        self.samples.append((now_s, temp_f))
        while now_s - self.samples[0][0] > self.window_s + 1.0:
            self.samples.popleft()

        if temp_f >= self.serve_f:
            return None
        t_old, temp_old = self.samples[0]
        if now_s - t_old < self.window_s - 1.0:
            return None   # less than a full window of data
        rate_per_min = (temp_f - temp_old) / ((now_s - t_old) / 60.0)
        if rate_per_min <= 0:
            return None
        return math.ceil((self.serve_f - temp_f) / rate_per_min)
