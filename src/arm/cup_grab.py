"""
Picks up a cup with the 3-axis arm and puts it back.

Motion: moves between places follow a half ellipse that leaves straight up and
lands straight down, so the jaws come down over the cup. Every move starts and
stops with zero speed and zero acceleration (a minimum-jerk profile), so the
cup is not jolted. Lifting and lowering the cup are straight up and down with
the same gentle start and stop.

Wiring:

    The stepper drivers run from the MCP23017 GPIO extender at 0x20, the same
    one in src/master/pins.py. Bank B is free there (bank A has pour, boba
    and arm on GPA0-GPA2).

    Base driver      STEP  GPB0 (chip pin 1)   DIR  GPB3 (chip pin 4)
    Shoulder driver  STEP  GPB1 (chip pin 2)   DIR  GPB4 (chip pin 5)
    Elbow driver     STEP  GPB2 (chip pin 3)   DIR  GPB5 (chip pin 6)

    Claw servo       signal GPIO 12 (Pi header pin 32), ARM_SERVO in
                     pins.py. The extender has no PWM, so the servo has to be
                     on the Pi.

    MCP23017: SDA to GPIO 2 (pin 3), SCL to GPIO 3 (pin 5), VDD and RESET to
    3.3 V, VSS and A0-A2 to ground.

DRV8825 drivers: M2 to 3.3 V with M0 and M1 to ground for 1/16 stepping,
RESET and SLEEP to 3.3 V, and the driver ground tied to a Pi ground.
Servo: power from 5 V, ground shared with the Pi.
"""
import math
import time
import RPi.GPIO as GPIO
import smbus2

# cup position in mm: x forward, y right, z up
CUP_X = 300
CUP_Y = -50
CUP_Z = 50
CUP_H = 75
LIFT = 30

# seconds per move
MOVE_TIME = 4
CARRY_TIME = 4
POINTS = 50

L1 = 140
L2 = 125
SHOULDER_Z = 145
SIDE_OFFSET = 15
CUP_AHEAD_OF_W = 60
RIM_BELOW_W = 76.2

MCP_ADDR = 0x20
IODIRB = 0x01
OLATB = 0x15

# base, shoulder, elbow: bits on bank B
STEP_BITS = [0, 1, 2]
DIR_BITS = [3, 4, 5]
STEPS_PER_DEG = [3 * 3200 / 360, 4 * 3200 / 360, 4 * 3200 / 360]

SERVO_PIN = 12
GRIP_CLOSED = 0
GRIP_OPEN = 25

START = [0, 60, 0]


def arm_angles(x, y, rim_z):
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
    # zero speed and zero acceleration at both ends
    return 10 * u**3 - 15 * u**4 + 6 * u**5


def path(p0, p1, height):
    # half ellipse from p0 to p1 that rises height above the line between them
    points = []
    for k in range(POINTS + 1):
        phi = math.pi * smooth(k / POINTS)
        f = (1 - math.cos(phi)) / 2
        x = p0[0] + (p1[0] - p0[0]) * f
        y = p0[1] + (p1[1] - p0[1]) * f
        z = p0[2] + (p1[2] - p0[2]) * f + height * math.sin(phi)
        points.append(arm_angles(x, y, z))
    return points


def follow(points, seconds):
    for target in points[1:]:
        move_to(target, seconds / POINTS)


def move_to(target, seconds):
    moves = []
    dirs = 0
    for i in range(3):
        # joints turn opposite to their motors
        new_pos = round(-target[i] * STEPS_PER_DEG[i])
        n = new_pos - pos[i]
        pos[i] = new_pos
        if n > 0:
            dirs |= 1 << DIR_BITS[i]
        moves.append(abs(n))
    bus.write_byte_data(MCP_ADDR, OLATB, dirs)

    total = max(moves)
    start = time.perf_counter()
    for k in range(total):
        steps = 0
        for i in range(3):
            if (k + 1) * moves[i] // total > k * moves[i] // total:
                steps |= 1 << STEP_BITS[i]
        bus.write_byte_data(MCP_ADDR, OLATB, dirs | steps)
        bus.write_byte_data(MCP_ADDR, OLATB, dirs)
        wait = start + (k + 1) * seconds / total - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
    if total == 0:
        time.sleep(seconds)


def set_grip(angle):
    servo.ChangeDutyCycle(2.5 + angle / 18)
    time.sleep(0.5)


home = arm_position(START)
cup = [CUP_X, CUP_Y, CUP_Z + CUP_H]
above = [CUP_X, CUP_Y, CUP_Z + CUP_H + LIFT]

# work out every path first so the arm never starts a move it can't finish
to_cup = path(home, cup, LIFT)
lift = path(cup, above, 0)
lower = path(above, cup, 0)
to_home = path(cup, home, LIFT)
grab = to_cup[-1]
print(f"grab: base {grab[0]:.1f}, shoulder {grab[1]:.1f}, forearm {grab[2]:.1f}")

bus = smbus2.SMBus(1)
# GPB0-GPB5 outputs, GPB6-GPB7 left as inputs
bus.write_byte_data(MCP_ADDR, IODIRB, 0b11000000)
bus.write_byte_data(MCP_ADDR, OLATB, 0)

GPIO.setmode(GPIO.BCM)
GPIO.setup(SERVO_PIN, GPIO.OUT)
servo = GPIO.PWM(SERVO_PIN, 50)
servo.start(2.5 + GRIP_CLOSED / 18)
pos = [round(-START[i] * STEPS_PER_DEG[i]) for i in range(3)]

# pick up the cup
set_grip(GRIP_OPEN)
follow(to_cup, MOVE_TIME)
set_grip(GRIP_CLOSED)
follow(lift, CARRY_TIME)

input("Press Enter to put the cup back")

# put it back and go home
follow(lower, CARRY_TIME)
set_grip(GRIP_OPEN)
follow(to_home, MOVE_TIME)
set_grip(GRIP_CLOSED)

servo.stop()
GPIO.cleanup()
bus.write_byte_data(MCP_ADDR, OLATB, 0)
bus.close()
