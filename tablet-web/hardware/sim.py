"""Simulated devices for `python3 main.py --sim` and the tests. No Pi needed."""
import time


class SimRange:
    """Range finder for --sim: nobody there, someone at 30 cm, or a card tap at 3 cm."""

    def __init__(self, distance_m=None):
        self.distance_m_value = distance_m
        self.tap_readings_left = 0

    def toggle_person(self):
        """Walk up to the machine, or walk away."""
        self.distance_m_value = None if self.distance_m_value is not None else 0.3

    def tap(self, readings=5):
        """Hold a card at the sensor for the next few readings."""
        self.tap_readings_left = readings

    def distance_m(self):
        if self.tap_readings_left > 0:
            self.tap_readings_left -= 1
            return 0.03
        return self.distance_m_value


class SimSwitch:
    """A heater that just remembers whether it's on."""

    def __init__(self):
        self.is_on = False

    def on(self):
        self.is_on = True

    def off(self):
        self.is_on = False


class SimLight(SimSwitch):
    """The red LED in --sim. It just remembers whether it's on."""


class SimThermometer:
    """Tea that warms 0.5 F per reading while the heater is on and cools 0.1 F while it's off."""

    def __init__(self, heater, start_f=60.0):
        self.heater = heater
        self.temp_f = start_f

    def read_f(self):
        self.temp_f += 0.5 if self.heater.is_on else -0.1
        return self.temp_f


class SimRotator:
    def __init__(self, delay_s=0.3):
        self.delay_s = delay_s
        self.turns = 0

    def rotate_quarter(self):
        time.sleep(self.delay_s)
        self.turns += 1
        return True

    def release(self):
        pass


class SimMover:
    def __init__(self, delay_s=0.5):
        self.delay_s = delay_s
        self.moves = 0

    def move(self):
        time.sleep(self.delay_s)
        self.moves += 1
        return True


class RecordingSink:
    """EventSink that records every call as (method_name, args)."""

    def __init__(self):
        self.events = []

    def presence_changed(self, awake):
        self.events.append(("presence_changed", (awake,)))

    def step_started(self, event):
        self.events.append(("step_started", (event,)))

    def drink_ready(self):
        self.events.append(("drink_ready", ()))

    def drink_cancelled(self):
        self.events.append(("drink_cancelled", ()))

    def drink_failed(self, message):
        self.events.append(("drink_failed", (message,)))

    def temperature_changed(self, reading):
        self.events.append(("temperature_changed", (reading,)))
