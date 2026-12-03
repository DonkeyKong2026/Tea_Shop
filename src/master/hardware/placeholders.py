"""Stand-ins for parts that aren't built yet (pour, boba dispenser, stir arm).

Each one switches its extender pin on (if it has one), waits, switches it off,
and returns True, so the whole sequence runs end to end today. Replace one with
the real part's class later; nothing else needs to change.
"""
import time


class PlaceholderMover:
    def __init__(self, name, seconds, output=None):
        self.name = name
        self.seconds = seconds
        self.output = output

    def move(self):
        if self.output is not None:
            self.output.on()
        time.sleep(self.seconds)
        if self.output is not None:
            self.output.off()
        return True
