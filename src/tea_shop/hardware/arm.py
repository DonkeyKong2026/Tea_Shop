"""3-axis arm that carries the finished cup from the turntable to the stand.

Motion: every move follows a half ellipse that leaves straight up and lands
straight down, so the jaws come down over the cup and the cup is set down
straight. Every move starts and stops with zero speed and zero acceleration (a
minimum-jerk profile), so the cup is not jolted.

The arm must be in its START pose when the program starts: it counts steps
from there and has no limit switches.

Wiring: each joint's stepper is on its own DRV8833, whose IN1-IN4 come from
the MCP23017 (see pins.py):

    Base (yaw)  GPA0-GPA3 (chip pins 21-24)
    Shoulder    GPA4-GPA7 (chip pins 25-28)
    Elbow       GPB0-GPB3 (chip pins 1-4)
    Claw servo  signal GPIO 12 (Pi header pin 32). The extender has no PWM,
                so the servo has to be on the Pi.

The motors run in full steps (200 per motor revolution). Their coils are
powered for the whole delivery and released when the arm is home again.

The pickup and stand positions, move times, pins and each joint's direction
are passed in (main.py takes them from settings.py and pins.py). The arm's own
shape (link lengths, gearing, joint limits) is fixed here.

Test the arm on its own from src/tea_shop:  python3 arm_test.py
"""
import math
import time

from hardware.drv8833 import coil_levels

CUP_H = 75
LIFT = 30
ARC_HEIGHT = 40
POINTS = 50

L1 = 140
L2 = 125
SHOULDER_Z = 145
SIDE_OFFSET = 15
CUP_AHEAD_OF_W = 60
RIM_BELOW_W = 76.2

FULL_STEPS_PER_REV = 200
GEAR_RATIOS = [3, 4, 4]
STEPS_PER_DEG = [ratio * FULL_STEPS_PER_REV / 360 for ratio in GEAR_RATIOS]

GRIP_CLOSED = 0
GRIP_OPEN = 25

START = [0, 60, 0]


def arm_angles(x, y, rim_z):
    """Joint angles [base, shoulder, forearm] in degrees that put the jaws at the cup rim.

    Raises ValueError if the point is out of reach or needs a joint past its limits.
    """
    # doc frame: X right, Y ahead
    X = y
    Y = x
    d = math.sqrt(X**2 + Y**2 - SIDE_OFFSET**2)
    base = math.degrees(math.atan2(Y, X) - math.atan2(d, SIDE_OFFSET))

    w = d - CUP_AHEAD_OF_W
    v = rim_z + RIM_BELOW_W - SHOULDER_Z
    D = math.sqrt(w**2 + v**2)
    if D > L1 + L2:
        raise ValueError(f"out of reach: D = {D:.1f} mm, max {L1 + L2} mm")

    t1 = math.atan2(v, w) + math.acos((L1**2 + D**2 - L2**2) / (2 * L1 * D))
    t2 = math.atan2(v - L1 * math.sin(t1), w - L1 * math.cos(t1))
    t1 = math.degrees(t1)
    t2 = math.degrees(t2)

    if not 20 <= t1 <= 95:
        raise ValueError(f"shoulder angle {t1:.1f} deg is outside 20 to 95")
    if not 15 <= abs(t1 - t2) <= 165:
        raise ValueError(f"upper arm to forearm angle {abs(t1 - t2):.1f} deg is outside 15 to 165")

    return [base, t1, t2]


def arm_position(angles):
    """The rim position [x, y, z] in mm that the given joint angles reach (inverse of arm_angles)."""
    base = math.radians(angles[0])
    t1 = math.radians(angles[1])
    t2 = math.radians(angles[2])
    w = L1 * math.cos(t1) + L2 * math.cos(t2)
    v = L1 * math.sin(t1) + L2 * math.sin(t2)
    d = w + CUP_AHEAD_OF_W
    X = -d * math.sin(base) + SIDE_OFFSET * math.cos(base)
    Y = d * math.cos(base) + SIDE_OFFSET * math.sin(base)
    return [Y, X, v + SHOULDER_Z - RIM_BELOW_W]


def smooth(u):
    """Minimum-jerk easing from 0 to 1: zero speed and zero acceleration at both ends."""
    return 10 * u**3 - 15 * u**4 + 6 * u**5


def path(p0, p1, height):
    """Joint angles along a half ellipse from p0 to p1 that rises `height` mm above the line between them."""
    points = []
    for k in range(POINTS + 1):
        phi = math.pi * smooth(k / POINTS)
        f = (1 - math.cos(phi)) / 2
        x = p0[0] + (p1[0] - p0[0]) * f
        y = p0[1] + (p1[1] - p0[1]) * f
        z = p0[2] + (p1[2] - p0[2]) * f + height * math.sin(phi)
        points.append(arm_angles(x, y, z))
    return points


def plan_paths(pickup_mm, stand_mm):
    """Every path of one delivery, worked out up front so the arm never starts a move it can't finish.

    pickup_mm and stand_mm are (x forward, y right, z surface) in mm. Raises
    ValueError if either is out of reach.
    """
    home = arm_position(START)
    pickup = [pickup_mm[0], pickup_mm[1], pickup_mm[2] + CUP_H]
    stand = [stand_mm[0], stand_mm[1], stand_mm[2] + CUP_H]
    return {
        "to_pickup": path(home, pickup, LIFT),
        "carry": path(pickup, stand, ARC_HEIGHT),
        "to_home": path(stand, home, LIFT),
    }


class Arm:
    """Drives the three joint steppers through their DRV8833s on the MCP23017, and the claw servo on the Pi.

    A positive change in a joint angle turns that motor forwards through the
    coil sequence; `reversed_joints` flips any joint whose motor is wired the
    other way round. Angles follow arm_angles: base positive = to the left
    seen from above, shoulder and forearm positive = up.
    """

    def __init__(self, mcp, servo_pin, joint_pins, reversed_joints, pickup_mm, stand_mm, move_s, carry_s):
        """joint_pins: base, shoulder, elbow, each the four MCP23017 pins on IN1-IN4 of its DRV8833."""
        import RPi.GPIO as GPIO

        self.paths = plan_paths(pickup_mm, stand_mm)
        self.mcp = mcp
        self.joint_pins = [tuple(pins) for pins in joint_pins]
        self.directions = [-1 if flipped else 1 for flipped in reversed_joints]
        self.move_s = move_s
        self.carry_s = carry_s
        GPIO.setup(servo_pin, GPIO.OUT)
        self.servo = GPIO.PWM(servo_pin, 50)
        self.servo.start(self._duty(GRIP_CLOSED))
        self.steps = [round(START[i] * STEPS_PER_DEG[i]) for i in range(3)]
        self.phases = [0, 0, 0]

    def move(self):
        """Pick the cup up at the pickup point, set it down on the stand, and return home."""
        try:
            self._hold()
            self._set_grip(GRIP_OPEN)
            self._follow(self.paths["to_pickup"], self.move_s)
            self._set_grip(GRIP_CLOSED)
            self._follow(self.paths["carry"], self.carry_s)
            self._set_grip(GRIP_OPEN)
            self._follow(self.paths["to_home"], self.move_s)
            self._set_grip(GRIP_CLOSED)
        finally:
            self.release()
        return True

    def release(self):
        """Switch every joint's coils off."""
        pins = [pin for joint in self.joint_pins for pin in joint]
        self.mcp.write_pins(pins, [0] * len(pins))

    def stop(self):
        """Release the joints and stop the servo signal."""
        self.release()
        self.servo.stop()

    @staticmethod
    def _duty(angle):
        """Servo duty cycle (percent) for a claw angle in degrees."""
        return 2.5 + angle / 18

    def _set_grip(self, angle):
        """Move the claw and give the servo time to get there."""
        self.servo.ChangeDutyCycle(self._duty(angle))
        time.sleep(0.5)

    def _hold(self):
        """Power every joint's coils at its current phase, so the arm is held before it moves."""
        pins, levels = [], []
        for i, joint in enumerate(self.joint_pins):
            pins.extend(joint)
            levels.extend(coil_levels(self.phases[i]))
        self.mcp.write_pins(pins, levels)

    def _follow(self, points, seconds):
        """Step through a planned path, spending `seconds` on it in total."""
        for target in points[1:]:
            self._move_to(target, seconds / POINTS)

    def _move_to(self, target, seconds):
        """Move all three joints to `target` angles together, finishing in `seconds`."""
        moves = []
        signs = []
        for i in range(3):
            new_steps = round(target[i] * STEPS_PER_DEG[i])
            n = new_steps - self.steps[i]
            self.steps[i] = new_steps
            moves.append(abs(n))
            signs.append((1 if n > 0 else -1) * self.directions[i])

        total = max(moves)
        start = time.perf_counter()
        for k in range(total):
            pins, levels = [], []
            for i in range(3):
                if (k + 1) * moves[i] // total > k * moves[i] // total:
                    self.phases[i] += signs[i]
                    pins.extend(self.joint_pins[i])
                    levels.extend(coil_levels(self.phases[i]))
            self.mcp.write_pins(pins, levels)
            wait = start + (k + 1) * seconds / total - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        if total == 0:
            time.sleep(seconds)
