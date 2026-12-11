"""3-axis arm with a claw: takes the finished cup off the turntable and hands it out.

The motion comes from the team's claw script (src/arm/cup_grab.py on the main branch).
It keeps that script's arm geometry, joint limits and half-ellipse paths, wrapped in a
class for the machine. The joints run through DRV8833s on the MCP23017, not STEP/DIR
drivers.

One delivery:
    1. Start at the START pose with the jaws open.
    2. Move to the cup along a half ellipse that leaves straight up and comes down
       straight over the cup, ending with the jaws around the rim.
    3. Close the claw and lift the cup straight up (lift_mm).
    4. Turn the base right (turn_deg) to hand the cup out.
    5. Wait hand_wait_s, then open the claw.
    6. Go back to START.

Every move eases in and out (minimum jerk: speed and acceleration are zero at both
ends), so the cup is not jolted. All paths are worked out before anything moves. A cup
position that is out of reach, or needs a joint past its limits, raises ValueError when
the Arm is built, so the arm never starts a move it can't finish.

The arm has no limit switches. It counts steps from START, so put it in that pose by
hand before the program starts (settings.ARM_START_DEG: base, shoulder and forearm
angles in degrees). After a delivery the coils stay powered so the arm holds START, and
they are switched off only when the program stops.

Wiring: the base, shoulder and elbow steppers each have a DRV8833 whose IN1-IN4 come
from the MCP23017 (default: base GPA0-GPA3, shoulder GPA4-GPA7, elbow GPB0-GPB3; change
them with python3 pins.py). The claw servo signal is on a Pi pin (ARM_SERVO) because the
MCP has no PWM.

Test it on its own:  python3 arm_test.py
"""
import math
import time

CUP_H = 75            # cup height, mm (the claw takes the rim)
POINTS = 50           # points per path

L1 = 140              # upper arm, mm
L2 = 125              # forearm, mm
SHOULDER_Z = 145      # shoulder height above the surface, mm
SIDE_OFFSET = 15      # the arm plane is this far to the side of the base axis, mm
CUP_AHEAD_OF_W = 60   # the cup is this far past the wrist, mm
RIM_BELOW_W = 76.2    # the rim is this far below the wrist, mm

SHOULDER_MIN_DEG, SHOULDER_MAX_DEG = 20, 95
FOREARM_MIN_DEG, FOREARM_MAX_DEG = 15, 165   # allowed angle between the upper arm and the forearm

STEPS_PER_DEG = [3 * 200 / 360, 4 * 200 / 360, 4 * 200 / 360]   # base 3:1, shoulder and elbow 4:1, full steps
SEQUENCE = [0b0101, 0b0110, 0b1010, 0b1001]                       # IN1-IN4 for each full step

GRIP_OPEN = 25
GRIP_CLOSED = 0


def arm_angles(x, y, rim_z):
    """Joint angles [base, shoulder, forearm], in degrees, that put the jaws at the cup rim.

    x is forward, y is right and rim_z is up, all in mm from the base. Raises
    ValueError if the point is out of reach or needs a joint past its limit.
    """
    X = y          # the arm's own frame: X right, Y ahead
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

    if not SHOULDER_MIN_DEG <= t1 <= SHOULDER_MAX_DEG:
        raise ValueError(f"shoulder angle {t1:.1f} deg is outside {SHOULDER_MIN_DEG} to {SHOULDER_MAX_DEG}")
    if not FOREARM_MIN_DEG <= abs(t1 - t2) <= FOREARM_MAX_DEG:
        raise ValueError(f"upper arm to forearm angle {abs(t1 - t2):.1f} deg is outside "
                         f"{FOREARM_MIN_DEG} to {FOREARM_MAX_DEG}")
    return [base, t1, t2]


def arm_position(angles):
    """The rim position [x, y, z] in mm that these joint angles reach (the inverse of arm_angles)."""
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
    """Minimum-jerk easing from 0 to 1, with zero speed and zero acceleration at both ends."""
    return 10 * u**3 - 15 * u**4 + 6 * u**5


def path(p0, p1, height):
    """Joint angles along a half ellipse from rim position p0 to p1, rising `height` mm above the straight line between them."""
    points = []
    for k in range(POINTS + 1):
        phi = math.pi * smooth(k / POINTS)
        f = (1 - math.cos(phi)) / 2
        x = p0[0] + (p1[0] - p0[0]) * f
        y = p0[1] + (p1[1] - p0[1]) * f
        z = p0[2] + (p1[2] - p0[2]) * f + height * math.sin(phi)
        points.append(arm_angles(x, y, z))
    return points


def joint_path(a, b):
    """Eased joint angles going straight from `a` to `b`."""
    return [[a[i] + (b[i] - a[i]) * smooth(k / POINTS) for i in range(3)] for k in range(POINTS + 1)]


def plan_paths(pickup_mm, lift_mm, turn_deg, start_deg):
    """Work out every path of one delivery up front, so the arm never starts a move it can't finish.

    pickup_mm is (x forward, y right, z surface) where the cup stands, in mm from the
    base. lift_mm is how high the claw arcs on the way in and how far it lifts the cup.
    Raises ValueError if any point is out of reach or past a joint limit.
    """
    home = arm_position(start_deg)
    cup = [pickup_mm[0], pickup_mm[1], pickup_mm[2] + CUP_H]
    above = [cup[0], cup[1], cup[2] + lift_mm]
    lift = path(cup, above, 0)
    lifted = lift[-1]
    turned = [lifted[0] - turn_deg, lifted[1], lifted[2]]
    start = list(start_deg)
    return {
        "rest": start,
        "approach": path(home, cup, lift_mm),
        "lift": lift,
        "turn": joint_path(lifted, turned),
        "home": joint_path(turned, start),
    }


class Arm:
    """Drives the three joint steppers through DRV8833s on the MCP23017, and the claw servo from the Pi."""

    def __init__(self, mcp, servo_pin, coil_pins, pickup_mm, lift_mm, turn_deg, start_deg,
                 approach_s, lift_s, turn_s, home_s, hand_wait_s):
        """coil_pins holds base, shoulder and elbow, each as the four MCP pins (0-15) wired to IN1-IN4 of its DRV8833."""
        import RPi.GPIO as GPIO

        self.paths = plan_paths(pickup_mm, lift_mm, turn_deg, start_deg)
        self.mcp = mcp
        self.coil_pins = [tuple(pins) for pins in coil_pins]
        self.times = {"approach": approach_s, "lift": lift_s, "turn": turn_s, "home": home_s}
        self.hand_wait_s = hand_wait_s
        GPIO.setup(servo_pin, GPIO.OUT)
        self.servo = GPIO.PWM(servo_pin, 50)
        self.servo.start(self._duty(GRIP_OPEN))
        # Joints turn opposite to their motors.
        self.steps = [round(-self.paths["rest"][i] * STEPS_PER_DEG[i]) for i in range(3)]

    def move(self):
        """Grab the cup at the boba station, lift it, turn and hand it out, then go back to START."""
        self._set_coils()
        self._set_grip(GRIP_OPEN)
        self._follow("approach")
        self._set_grip(GRIP_CLOSED)
        self._follow("lift")
        self._follow("turn")
        time.sleep(self.hand_wait_s)
        self._set_grip(GRIP_OPEN)
        self._follow("home")
        return True

    def release(self):
        """Switch every joint's coils off, so the arm goes limp."""
        self.mcp.all_off()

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

    def coil_word(self):
        """The 16 MCP output bits for every joint's current step (bit n is MCP pin n)."""
        word = 0
        for i, pins in enumerate(self.coil_pins):
            levels = SEQUENCE[self.steps[i] % 4]
            for bit, pin in enumerate(pins):
                if levels >> bit & 1:
                    word |= 1 << pin
        return word

    def _set_coils(self):
        self.mcp.write_all(self.coil_word())

    def _follow(self, name):
        """Step through a planned path, taking the path's move time in total."""
        for target in self.paths[name][1:]:
            self._move_to(target, self.times[name] / POINTS)

    def _move_to(self, target, seconds):
        """Move all three joints to the `target` angles together, finishing in `seconds`."""
        moves = []
        dirs = []
        for i in range(3):
            n = round(-target[i] * STEPS_PER_DEG[i]) - self.steps[i]
            dirs.append(1 if n > 0 else -1)
            moves.append(abs(n))

        total = max(moves)
        start = time.perf_counter()
        for k in range(total):
            for i in range(3):
                if (k + 1) * moves[i] // total > k * moves[i] // total:
                    self.steps[i] += dirs[i]
            self._set_coils()
            wait = start + (k + 1) * seconds / total - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        if total == 0:
            time.sleep(seconds)
