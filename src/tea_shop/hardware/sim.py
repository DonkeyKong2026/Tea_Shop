"""Simulated devices for `python3 main.py --sim` and for the tests. No Pi needed."""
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


class SimTemperature:
    """Temperature sensor for --sim: a fixed room temperature that H nudges up or down."""

    def __init__(self, celsius=22.0, step_c=2.0):
        self.celsius = celsius
        self.step_c = step_c
        self.is_warmed = False

    def toggle_warm(self):
        """Warm the room by step_c, or cool it back."""
        self.celsius += -self.step_c if self.is_warmed else self.step_c
        self.is_warmed = not self.is_warmed

    def temperature_c(self):
        return self.celsius


class SimSwitch:
    """An on/off output for --sim that remembers whether it is on."""

    def __init__(self):
        self.is_on = False

    def on(self):
        self.is_on = True

    def off(self):
        self.is_on = False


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
