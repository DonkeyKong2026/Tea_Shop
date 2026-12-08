"""2-axis arm that carries the finished cup from the turntable to the stand.

Joints: the base turns the arm left and right (yaw) and the shoulder lifts it.
The elbow has no motor: it is fixed at ELBOW_DEG, so the upper arm and forearm
move as one rigid piece. That means the jaws can only reach points at one
distance from the shoulder (reach_mm()); the pickup point and the stand must
both sit at that distance, and plan_paths() refuses any point that doesn't.

Motion: every move eases in and out (a minimum-jerk profile, zero speed and
zero acceleration at both ends) in joint space, and the shoulder lifts by an
extra few degrees in the middle of the move so the cup clears the turntable
and the stand.

The arm must be in its START pose when the program starts: it counts steps
from there and has no limit switches.

Wiring: each joint's stepper is on its own DRV8833, whose IN1-IN4 come straight
from the Pi (see pins.py). The claw servo signal is on a Pi PWM pin.

The motors run in full steps (200 per motor revolution). Their coils are
powered for the whole delivery and released when the arm is home again.

The pickup and stand positions, move times, pins and each joint's direction
are passed in (main.py takes them from settings.py and pins.py). The arm's own
shape (link lengths, gearing, the fixed elbow angle, joint limits) is fixed here.

Test the arm on its own from src/tea_shop:  python3 arm_test.py
"""
import math
import time

from hardware.drv8833 import coil_levels

CUP_H = 75
POINTS = 50

L1 = 140
L2 = 125
SHOULDER_Z = 145
SIDE_OFFSET = 15
CUP_AHEAD_OF_W = 60
RIM_BELOW_W = 76.2

ELBOW_DEG = -38.6
REACH_TOLERANCE_MM = 5.0

SHOULDER_MIN_DEG = 20
SHOULDER_MAX_DEG = 95
LIFT_DEG = 8
CARRY_LIFT_DEG = 10

FULL_STEPS_PER_REV = 200
GEAR_RATIOS = [3, 4]
STEPS_PER_DEG = [ratio * FULL_STEPS_PER_REV / 360 for ratio in GEAR_RATIOS]

GRIP_CLOSED = 0
GRIP_OPEN = 25

START = [0, 60]


def _rigid_arm():
    """Length (mm) of the shoulder-to-wrist line, and its angle (radians) below the upper arm."""
    elbow = math.radians(ELBOW_DEG)
    along = L1 + L2 * math.cos(elbow)
    across = L2 * math.sin(elbow)
    return math.hypot(along, across), math.atan2(across, along)


def reach_mm():
    """The only distance from the shoulder to the wrist that the arm can reach, in mm."""
    return _rigid_arm()[0]


def check_shoulder(shoulder_deg):
    """Raise ValueError if a shoulder angle is outside the joint's limits."""
    if not SHOULDER_MIN_DEG <= shoulder_deg <= SHOULDER_MAX_DEG:
        raise ValueError(f"shoulder angle {shoulder_deg:.1f} deg is outside "
                         f"{SHOULDER_MIN_DEG} to {SHOULDER_MAX_DEG}")


def arm_angles(x, y, rim_z):
    """Joint angles [base, shoulder] in degrees that put the jaws at the cup rim.

    Raises ValueError if the point is not at the arm's one reach distance (within
    REACH_TOLERANCE_MM), or needs the shoulder past its limits.
    """
    X = y
    Y = x
    d = math.sqrt(X**2 + Y**2 - SIDE_OFFSET**2)
    base = math.degrees(math.atan2(Y, X) - math.atan2(d, SIDE_OFFSET))

    w = d - CUP_AHEAD_OF_W
    v = rim_z + RIM_BELOW_W - SHOULDER_Z
    distance = math.hypot(w, v)
    reach, droop = _rigid_arm()
    if abs(distance - reach) > REACH_TOLERANCE_MM:
        raise ValueError(f"point is {distance:.1f} mm from the shoulder, but with the elbow fixed at "
                         f"{ELBOW_DEG} deg the arm only reaches {reach:.1f} mm")

    shoulder = math.degrees(math.atan2(v, w) - droop)
    check_shoulder(shoulder)
    return [base, shoulder]


def arm_position(angles):
    """The rim position [x, y, z] in mm that the given joint angles reach (inverse of arm_angles)."""
    base = math.radians(angles[0])
    upper = math.radians(angles[1])
    fore = upper + math.radians(ELBOW_DEG)
    w = L1 * math.cos(upper) + L2 * math.cos(fore)
    v = L1 * math.sin(upper) + L2 * math.sin(fore)
    d = w + CUP_AHEAD_OF_W
    X = -d * math.sin(base) + SIDE_OFFSET * math.cos(base)
    Y = d * math.cos(base) + SIDE_OFFSET * math.sin(base)
    return [Y, X, v + SHOULDER_Z - RIM_BELOW_W]


def smooth(u):
    """Minimum-jerk easing from 0 to 1: zero speed and zero acceleration at both ends."""
    return 10 * u**3 - 15 * u**4 + 6 * u**5


def path(start, end, lift_deg):
    """Joint angles from `start` to `end`, eased, with the shoulder `lift_deg` higher in the middle.

    Raises ValueError if the lift takes the shoulder past its limits.
    """
    points = []
    for k in range(POINTS + 1):
        phase = math.pi * smooth(k / POINTS)
        fraction = (1 - math.cos(phase)) / 2
        base = start[0] + (end[0] - start[0]) * fraction
        shoulder = start[1] + (end[1] - start[1]) * fraction + lift_deg * math.sin(phase)
        check_shoulder(shoulder)
        points.append([base, shoulder])
    return points


def plan_paths(pickup_mm, stand_mm):
    """Every path of one delivery, worked out up front so the arm never starts a move it can't finish.

    pickup_mm and stand_mm are (x forward, y right, z surface) in mm. Raises
    ValueError if either is out of reach.
    """
    pickup = arm_angles(pickup_mm[0], pickup_mm[1], pickup_mm[2] + CUP_H)
    stand = arm_angles(stand_mm[0], stand_mm[1], stand_mm[2] + CUP_H)
    return {
        "to_pickup": path(START, pickup, LIFT_DEG),
        "carry": path(pickup, stand, CARRY_LIFT_DEG),
        "to_home": path(stand, START, LIFT_DEG),
    }


class Arm:
    """Drives the base and shoulder steppers through their DRV8833s, and the claw servo, all on the Pi.

    `outputs` sets several pins at once (write_pins). A positive change in a
    joint angle turns that motor forwards through the coil sequence;
    `reversed_joints` flips any joint whose motor is wired the other way round.
    Angles follow arm_angles: base positive = to the left seen from above,
    shoulder positive = up.
    """

    def __init__(self, outputs, servo_pin, joint_pins, reversed_joints, pickup_mm, stand_mm, move_s, carry_s):
        """joint_pins: base, shoulder, each the four Pi pins on IN1-IN4 of its DRV8833."""
        import RPi.GPIO as GPIO

        self.paths = plan_paths(pickup_mm, stand_mm)
        self.outputs = outputs
        self.joint_pins = [tuple(pins) for pins in joint_pins]
        self.directions = [-1 if flipped else 1 for flipped in reversed_joints]
        self.move_s = move_s
        self.carry_s = carry_s
        GPIO.setup(servo_pin, GPIO.OUT)
        self.servo = GPIO.PWM(servo_pin, 50)
        self.servo.start(self._duty(GRIP_CLOSED))
        self.steps = [round(START[i] * STEPS_PER_DEG[i]) for i in range(len(START))]
        self.phases = [0] * len(START)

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
        self.outputs.write_pins(pins, [0] * len(pins))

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
        self.outputs.write_pins(pins, levels)

    def _follow(self, points, seconds):
        """Step through a planned path, spending `seconds` on it in total."""
        for target in points[1:]:
            self._move_to(target, seconds / POINTS)

    def _move_to(self, target, seconds):
        """Move every joint to `target` angles together, finishing in `seconds`."""
        moves = []
        signs = []
        for i in range(len(self.joint_pins)):
            new_steps = round(target[i] * STEPS_PER_DEG[i])
            n = new_steps - self.steps[i]
            self.steps[i] = new_steps
            moves.append(abs(n))
            signs.append((1 if n > 0 else -1) * self.directions[i])

        total = max(moves)
        start = time.perf_counter()
        for k in range(total):
            pins, levels = [], []
            for i in range(len(self.joint_pins)):
                if (k + 1) * moves[i] // total > k * moves[i] // total:
                    self.phases[i] += signs[i]
                    pins.extend(self.joint_pins[i])
                    levels.extend(coil_levels(self.phases[i]))
            self.outputs.write_pins(pins, levels)
            wait = start + (k + 1) * seconds / total - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        if total == 0:
            time.sleep(seconds)
