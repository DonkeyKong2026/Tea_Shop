"""The drink pump, switched on and off through its MOSFET (IRL640A) from a Pi pin."""
import time


class Pump:
    """Runs one pump for a fixed time. Calibrate `seconds` to get the volume you want."""

    def __init__(self, name, output, seconds):
        self.name = name
        self.output = output
        self.seconds = seconds

    def move(self):
        """Switch the pump on, wait, then switch it off again, even if the wait gets interrupted."""
        self.output.on()
        try:
            time.sleep(self.seconds)
        finally:
            self.output.off()
        return True
