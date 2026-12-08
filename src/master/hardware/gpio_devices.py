"""Parts wired to the Pi's GPIO pins.

Call setup() once before creating any of these, and cleanup() once at exit.
Every function that moves something returns True when it has finished.
Wiring: see pins.py (run `python3 pins.py` for the table).
"""
import time

import RPi.GPIO as GPIO

from pins import STEPPER_PINS, WAKE_ECHO, WAKE_TRIG


def setup():
    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)


def cleanup():
    GPIO.cleanup()


class Stepper:
    """NEMA 17 turntable through a DRV8833, full steps"""

    # One row per full step: (AIN1, AIN2, BIN1, BIN2)
    SEQUENCE = [(1, 0, 1, 0),   # A+ B+
                (0, 1, 1, 0),   # A- B+
                (0, 1, 0, 1),   # A- B-
                (1, 0, 0, 1)]   # A+ B-

    def __init__(self, pins=STEPPER_PINS, steps=50, rpm=30, steps_per_rev=200):
        self.pins = pins
        self.steps = steps                        # 50 full steps = 90 degrees
        self.delay = 60 / (steps_per_rev * rpm)   # seconds per step
        self.state = 0
        for pin in pins:
            GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

    def _set_coils(self, row):
        for pin, value in zip(self.pins, row):
            GPIO.output(pin, value)

    def rotate_quarter(self):
        self._set_coils(self.SEQUENCE[self.state])   # hold the current position first
        time.sleep(0.05)
        for _ in range(self.steps):
            self.state = (self.state + 1) % 4
            self._set_coils(self.SEQUENCE[self.state])
            time.sleep(self.delay)
        self.release()
        return True

    def release(self):
        self._set_coils((0, 0, 0, 0))


class StepDirStepper:
    """A stepper on a STEP/DIR driver (DRV8825 or A4988), used for the cup screw."""

    def __init__(self, step_pin, dir_pin, steps, step_delay_s=0.002, forward=True):
        self.step_pin = step_pin
        self.dir_pin = dir_pin
        self.steps = steps
        self.step_delay_s = step_delay_s
        self.forward = forward
        GPIO.setup(step_pin, GPIO.OUT, initial=GPIO.LOW)
        GPIO.setup(dir_pin, GPIO.OUT, initial=GPIO.LOW)

    def move(self):
        """Turn the configured number of steps in the forward direction."""
        GPIO.output(self.dir_pin, GPIO.HIGH if self.forward else GPIO.LOW)
        for _ in range(self.steps):
            GPIO.output(self.step_pin, GPIO.HIGH)
            time.sleep(self.step_delay_s / 2)
            GPIO.output(self.step_pin, GPIO.LOW)
            time.sleep(self.step_delay_s / 2)
        return True


class DistanceSensor:
    """HC-SR04 ultrasonic range finder. One measurement per distance_m() call."""

    SPEED_OF_SOUND = 343.0   # m/s

    def __init__(self, trig=WAKE_TRIG, echo=WAKE_ECHO, timeout_s=0.03):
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
