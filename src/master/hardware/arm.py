"""3-axis arm that carries the finished cup from the turntable to the stand.

Motion: every move follows a half ellipse that leaves straight up and lands
straight down, so the jaws come down over the cup and the cup is set down
straight. Every move starts and stops with zero speed and zero acceleration (a
minimum-jerk profile), so the cup is not jolted.

The arm must be in its START pose when the program starts: it counts steps
from there and has no limit switches.

Wiring:

    Base driver      STEP  GPB0 (chip pin 1)   DIR  GPB3 (chip pin 4)
    Shoulder driver  STEP  GPB1 (chip pin 2)   DIR  GPB4 (chip pin 5)
    Elbow driver     STEP  GPB2 (chip pin 3)   DIR  GPB5 (chip pin 6)
    Claw servo       signal GPIO 12 (Pi header pin 32). The extender has no
                     PWM, so the servo has to be on the Pi.

DRV8825 drivers: M2 to 3.3 V with M0 and M1 to ground for 1/16 stepping,
RESET and SLEEP to 3.3 V, and the driver ground tied to a Pi ground.
Servo: power from 5 V, ground shared with the Pi.

Test the arm on its own from src/master:  python3 -m hardware.arm
"""
import math
import time

from pins import ARM_SERVO, MCP_ARM_DIR, MCP_ARM_STEP

# Where the cup is picked up (on the turntable, at the pump station) and set
# down (on the stand), in mm: x forward, y right, z = the surface it stands on.
PICKUP = (300, -50, 50)
STAND = (300, 50, 50)
CUP_H = 75
LIFT = 30
ARC_HEIGHT = 40

# seconds per move
MOVE_TIME = 4
CARRY_TIME = 6
POINTS = 50

L1 = 140
L2 = 125
SHOULDER_Z = 145
SIDE_OFFSET = 15
CUP_AHEAD_OF_W = 60
RIM_BELOW_W = 76.2

# base, shoulder, elbow: bits on bank B
STEP_BITS = [pin - 8 for pin in MCP_ARM_STEP]
DIR_BITS = [pin - 8 for pin in MCP_ARM_DIR]
STEPS_PER_DEG = [3 * 3200 / 360, 4 * 3200 / 360, 4 * 3200 / 360]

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


def plan_paths():
    """Every path of one delivery, worked out up front so the arm never starts a move it can't finish."""
    home = arm_position(START)
    pickup = [PICKUP[0], PICKUP[1], PICKUP[2] + CUP_H]
    stand = [STAND[0], STAND[1], STAND[2] + CUP_H]
    return {
        "to_pickup": path(home, pickup, LIFT),
        "carry": path(pickup, stand, ARC_HEIGHT),
        "to_home": path(stand, home, LIFT),
    }


class Arm:
    """Drives the three joint steppers through the MCP23017 and the claw servo on the Pi."""

    def __init__(self, mcp, servo_pin=ARM_SERVO):
        import RPi.GPIO as GPIO

        self.paths = plan_paths()
        self.mcp = mcp
        GPIO.setup(servo_pin, GPIO.OUT)
        self.servo = GPIO.PWM(servo_pin, 50)
        self.servo.start(self._duty(GRIP_CLOSED))
        self.steps = [round(-START[i] * STEPS_PER_DEG[i]) for i in range(3)]

    def move(self):
        """Pick the cup up at PICKUP, set it down at STAND, and return home."""
        self._set_grip(GRIP_OPEN)
        self._follow(self.paths["to_pickup"], MOVE_TIME)
        self._set_grip(GRIP_CLOSED)
        self._follow(self.paths["carry"], CARRY_TIME)
        self._set_grip(GRIP_OPEN)
        self._follow(self.paths["to_home"], MOVE_TIME)
        self._set_grip(GRIP_CLOSED)
        return True

    def stop(self):
        """Stop the servo signal."""
        self.servo.stop()

    @staticmethod
    def _duty(angle):
        """Servo duty cycle (percent) for a claw angle in degrees."""
        return 2.5 + angle / 18

    def _set_grip(self, angle):
        """Move the claw and give the servo time to get there."""
        self.servo.ChangeDutyCycle(self._duty(angle))
        time.sleep(0.5)

    def _follow(self, points, seconds):
        """Step through a planned path, spending `seconds` on it in total."""
        for target in points[1:]:
            self._move_to(target, seconds / POINTS)

    def _move_to(self, target, seconds):
        """Move all three joints to `target` angles together, finishing in `seconds`."""
        moves = []
        dirs = 0
        for i in range(3):
            # The joints turn opposite to their motors.
            new_steps = round(-target[i] * STEPS_PER_DEG[i])
            n = new_steps - self.steps[i]
            self.steps[i] = new_steps
            if n > 0:
                dirs |= 1 << DIR_BITS[i]
            moves.append(abs(n))
        self.mcp.write_bank_b(dirs)

        total = max(moves)
        start = time.perf_counter()
        for k in range(total):
            pulses = 0
            for i in range(3):
                if (k + 1) * moves[i] // total > k * moves[i] // total:
                    pulses |= 1 << STEP_BITS[i]
            self.mcp.write_bank_b(dirs | pulses)
            self.mcp.write_bank_b(dirs)
            wait = start + (k + 1) * seconds / total - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        if total == 0:
            time.sleep(seconds)


def main():
    """Run one delivery on its own, to test and calibrate the arm."""
    import RPi.GPIO as GPIO

    from hardware.i2c_bus import I2cBus
    from hardware.mcp23017 import Mcp23017

    for name, points in plan_paths().items():
        end = points[-1]
        print(f"{name} ends at: base {end[0]:.1f}, shoulder {end[1]:.1f}, forearm {end[2]:.1f}")
    GPIO.setmode(GPIO.BCM)
    mcp = Mcp23017(I2cBus())
    arm = Arm(mcp)
    try:
        input("Put a cup at PICKUP, then press Enter")
        arm.move()
    finally:
        arm.stop()
        mcp.all_off()
        GPIO.cleanup()


if __name__ == "__main__":
    main()
