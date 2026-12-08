"""Parts wired to the Pi's GPIO pins.

Call setup() once before creating any of these, and cleanup() once at exit.
Every function that moves something returns True when it has finished.
Pin numbers are passed in by main.py from pins.py (run `python3 pins.py` for the table).
"""
import time

import RPi.GPIO as GPIO

from hardware.drv8833 import OFF, coil_levels

HOLD_BEFORE_MOVE_S = 0.05


def setup():
    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)


def cleanup():
    GPIO.cleanup()


class OutputPins:
    """A group of Pi pins used as outputs, starting low. The arm drives its joint coils through one."""

    def __init__(self, pins):
        self.pins = tuple(pins)
        for pin in self.pins:
            GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

    def write_pins(self, pins, levels):
        """Set each of these pins to its level, leaving the others as they are."""
        for pin, level in zip(pins, levels):
            GPIO.output(pin, level)

    def all_off(self):
        """Set every pin in the group low."""
        self.write_pins(self.pins, [0] * len(self.pins))


class OutputPin:
    """One Pi pin used as an on/off switch, starting off. Each pump's MOSFET or relay board is on one."""

    def __init__(self, pin):
        self.pin = pin
        GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

    def on(self):
        """Drive the pin high."""
        GPIO.output(self.pin, GPIO.HIGH)

    def off(self):
        """Drive the pin low."""
        GPIO.output(self.pin, GPIO.LOW)


class Stepper:
    """A stepper on a DRV8833 driven by four Pi pins, in full steps. Used for the turntable and the cup screw.

    Each move turns `steps` full steps (200 per motor revolution), then lets
    the coils go so the motor and driver don't heat up while waiting. Set
    `reversed` if the motor turns the wrong way.
    """

    def __init__(self, pins, steps, step_delay_s, reversed=False):
        self.pins = pins
        self.steps = steps
        self.step_delay_s = step_delay_s
        self.direction = -1 if reversed else 1
        self.phase = 0
        for pin in pins:
            GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

    def _set_coils(self, levels):
        """Put IN1-IN4 at these levels."""
        for pin, value in zip(self.pins, levels):
            GPIO.output(pin, value)

    def move(self):
        """Turn the configured number of steps, then release the coils."""
        self._set_coils(coil_levels(self.phase))
        time.sleep(HOLD_BEFORE_MOVE_S)
        for _ in range(self.steps):
            self.phase += self.direction
            self._set_coils(coil_levels(self.phase))
            time.sleep(self.step_delay_s)
        self.release()
        return True

    def rotate_quarter(self):
        """Turn the turntable one station on (steps must be set to a quarter turn)."""
        return self.move()

    def release(self):
        """Switch both coils off."""
        self._set_coils(OFF)


class DistanceSensor:
    """HC-SR04 ultrasonic range finder. One measurement per distance_m() call."""

    SPEED_OF_SOUND = 343.0   # m/s

    def __init__(self, trig, echo, timeout_s=0.03):
        self.trig = trig
        self.echo = echo
        self.timeout_s = timeout_s
        GPIO.setup(trig, GPIO.OUT, initial=GPIO.LOW)
        GPIO.setup(echo, GPIO.IN)

    def _wait_for(self, level):
        deadline = time.perf_counter() + self.timeout_s
        while GPIO.input(self.echo) != level:
            if time.perf_counter() > deadline:
                return None
        return time.perf_counter()

    def distance_m(self):
        """Distance in metres, or None if no echo came back in time."""
        GPIO.output(self.trig, True)   # 10 us pulse starts a measurement
        time.sleep(10e-6)
        GPIO.output(self.trig, False)
        start = self._wait_for(GPIO.HIGH)
        if start is None:
            return None
        end = self._wait_for(GPIO.LOW)
        if end is None:
            return None
        return (end - start) * self.SPEED_OF_SOUND / 2
