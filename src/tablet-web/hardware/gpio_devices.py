"""Parts wired straight to the Pi's own GPIO pins (RPi.GPIO, BCM numbering).

Call setup() once before creating any of these, and cleanup() once at exit.
Every function that moves something returns True when it has finished.
Wiring: see pins.py (run `python3 pins.py` for the table).
"""
import time

import RPi.GPIO as GPIO

from interfaces import Band
from pins import HEATER, HEATER_ACTIVE_HIGH, RGB, SHAKER_SERVO, STEPPER_PINS, WAKE_ECHO, WAKE_TRIG


def setup():
    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)


def cleanup():
    GPIO.cleanup()


class Heater:
    """Heating pads through the driver board. Plain on/off."""

    def __init__(self, pin=HEATER, active_high=HEATER_ACTIVE_HIGH):
        self.pin = pin
        self.on_level = GPIO.HIGH if active_high else GPIO.LOW
        self.off_level = GPIO.LOW if active_high else GPIO.HIGH
        GPIO.setup(pin, GPIO.OUT, initial=self.off_level)

    def on(self):
        GPIO.output(self.pin, self.on_level)

    def off(self):
        GPIO.output(self.pin, self.off_level)


class RgbLight:
    """4-prong RGB LED with software PWM, like src/temperature/rgb.py."""

    COLORS = {
        Band.RED: (255, 0, 0),
        Band.YELLOW: (255, 255, 0),
        Band.GREEN: (0, 255, 0),
    }

    def __init__(self, pins=RGB, freq=100):
        self.pwm = []
        for pin in pins:
            GPIO.setup(pin, GPIO.OUT)
            channel = GPIO.PWM(pin, freq)
            channel.start(0)
            self.pwm.append(channel)

    def color(self, r, g, b):
        for channel, value in zip(self.pwm, (r, g, b)):
            channel.ChangeDutyCycle(value / 255 * 100)

    def show(self, band):
        self.color(*self.COLORS[band])

    def off(self):
        self.color(0, 0, 0)


class Stepper:
    """NEMA 17 turntable through a DRV8833, full steps (same table as stepper_rotate.py)."""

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


class Shaker:
    """Sugar shaker servo, same motion as src/Shaker/Shaker_move.py."""

    def __init__(self, pin=SHAKER_SERVO):
        GPIO.setup(pin, GPIO.OUT)
        self.pwm = GPIO.PWM(pin, 50)   # 50 Hz servo signal
        self.pwm.start(0)

    def move(self):
        self.pwm.ChangeDutyCycle(7.5)    # centre
        time.sleep(1)
        self.pwm.ChangeDutyCycle(12.0)   # about 80 degrees clockwise
        time.sleep(2)
        self.pwm.ChangeDutyCycle(7.5)    # back to centre
        time.sleep(1)
        self.pwm.ChangeDutyCycle(0)      # stop sending pulses so it doesn't jitter
        return True


class DistanceSensor:
    """HC-SR04 used to wake the screen. One reading per is_close() call."""

    SPEED_OF_SOUND = 343.0   # m/s

    def __init__(self, trig=WAKE_TRIG, echo=WAKE_ECHO, limit_m=1.0, timeout_s=0.03):
        self.trig = trig
        self.echo = echo
        self.limit_m = limit_m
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

    def is_close(self):
        distance = self.distance_m()
        return distance is not None and distance < self.limit_m
