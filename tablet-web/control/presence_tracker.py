"""Turns raw distance readings into "someone is here" or "nobody is here".

It wakes after `needed` close readings in a row. It goes to sleep when there has
been no close reading for `sleep_after_s`, and never while a drink is being made.
"""


class PresenceTracker:
    def __init__(self, needed: int, sleep_after_s: float):
        self.needed = needed
        self.sleep_after_s = sleep_after_s
        self.awake = False
        self.streak = 0
        self.last_close_s = None

    def update(self, close, now_s, busy):
        """Returns True when it wakes, False when it goes to sleep and None when nothing changed."""
        self.streak = self.streak + 1 if close else 0
        if close:
            self.last_close_s = now_s

        if not self.awake:
            if self.streak >= self.needed:
                self.awake = True
                return True
            return None

        if not busy and now_s - self.last_close_s >= self.sleep_after_s:
            self.awake = False
            self.streak = 0
            return False
        return None
