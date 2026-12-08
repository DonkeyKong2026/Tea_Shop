"""Simulated devices for `python3 main.py --sim` and for the tests. No Pi needed."""
import time


class SimPresence:
    def __init__(self, close=False):
        self.close = close

    def is_close(self):
        return self.close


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

    def step_started(self, name):
        self.events.append(("step_started", (name,)))

    def drink_ready(self):
        self.events.append(("drink_ready", ()))

    def drink_failed(self, message):
        self.events.append(("drink_failed", (message,)))
