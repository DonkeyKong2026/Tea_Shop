"""Parts wired to the Pi's GPIO pins.

Call setup() once before creating any of these and cleanup() once at exit.
Anything that moves returns True when it's finished. main.py passes in the pin
numbers from pins.py (run `python3 pins.py` to see the table).
"""
import time

import RPi.GPIO as GPIO


def setup():
    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)


def cleanup():
    GPIO.cleanup()


class Stepper:
    """A stepper on a DRV8833, full steps. It drives the turntable (50 steps = 90 degrees)
        and the boba dispenser (BOBA_STEPS per serving). The coils are released after each move.
    """

    # One row per full step: (AIN1, AIN2, BIN1, BIN2)
    SEQUENCE = [(1, 0, 1, 0),   # A+ B+
                (0, 1, 1, 0),   # A- B+
                (0, 1, 0, 1),   # A- B-
                (1, 0, 0, 1)]   # A+ B-

    def __init__(self, pins, steps=50, rpm=30, steps_per_rev=200):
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
        """The turntable's 90-degree turn."""
        return self.move()

    def move(self):
        """Run `steps` full steps, then switch the coils off. Returns True."""
        self.hold()
        for _ in range(self.steps):
            self.step()
        self.release()
        return True

    def hold(self):
        """Power the coils at the current position (do this before stepping)."""
        self._set_coils(self.SEQUENCE[self.state])
        time.sleep(0.05)

    def step(self, delay=None):
        """One full step forward, then wait `delay` seconds (default: the rpm's step time)."""
        self.state = (self.state + 1) % 4
        self._set_coils(self.SEQUENCE[self.state])
        time.sleep(self.delay if delay is None else delay)

    def release(self):
        self._set_coils((0, 0, 0, 0))


class StepDirStepper:
    """A stepper on a STEP/DIR driver (DRV8825 or A4988), used for the boba dispenser."""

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
    """HC-SR04 ultrasonic range finder. Each distance_m() call takes one measurement."""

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


class Heater:
    """Heating pad on its MOSFET. Plain on/off, and it starts off."""

    def __init__(self, pin, active_high=True):
        self.pin = pin
        self.on_level = GPIO.HIGH if active_high else GPIO.LOW
        self.off_level = GPIO.LOW if active_high else GPIO.HIGH
        GPIO.setup(pin, GPIO.OUT, initial=self.off_level)

    def on(self):
        GPIO.output(self.pin, self.on_level)

    def off(self):
        GPIO.output(self.pin, self.off_level)


class OutputPin:
    """One plain on/off output, like a pump's MOSFET gate. Starts off."""

    def __init__(self, pin, active_high=True):
        self.pin = pin
        self.on_level = GPIO.HIGH if active_high else GPIO.LOW
        self.off_level = GPIO.LOW if active_high else GPIO.HIGH
        GPIO.setup(pin, GPIO.OUT, initial=self.off_level)

    def on(self):
        GPIO.output(self.pin, self.on_level)

    def off(self):
        GPIO.output(self.pin, self.off_level)
