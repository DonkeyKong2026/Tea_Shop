"""Pumps switched on and off through MCP23017 pins (MOSFET or relay boards)."""
import time


class Pump:
    """Runs one pump for a fixed time. Calibrate `seconds` for the volume you want."""

    def __init__(self, name, output, seconds):
        self.name = name
        self.output = output
        self.seconds = seconds

    def move(self):
        """Switch the pump on, wait, and switch it off again, even if the wait is interrupted."""
        self.output.on()
        try:
            time.sleep(self.seconds)
        finally:
            self.output.off()
        return True
