import math
import time

import RPi.GPIO as GPIO
import smbus2

L1 = 140
L2 = 125

# wrist hole at rest, in mm
REST_REACH = 100
REST_HEIGHT = 10

GRAB_FORWARD = 140
GRAB_LEFT = 90
LIFT = 40
TURN_RIGHT = 90
APPROACH_BACK = 80

APPROACH_S = 4.0
LIFT_S = 1.5
TURN_S = 3.0
HOME_S = 4.0
HAND_WAIT_S = 3.0
POINTS = 50

STEPS_PER_DEG = [3 * 200 / 360, 4 * 200 / 360, 4 * 200 / 360]
COIL_SHIFT = [0, 4, 8]
SEQUENCE = [0b0101, 0b0110, 0b1010, 0b1001]

MCP_ADDR = 0x20
IODIRA = 0x00
IODIRB = 0x01
OLATA = 0x14

SERVO_PIN = 12
GRIP_OPEN = 25
GRIP_CLOSED = 0


def angles(forward, left, height):
    base = math.atan2(left, forward)
    w = math.hypot(forward, left)
    v = height
    D = math.hypot(w, v)
    if D > L1 + L2:
        raise ValueError(f"out of reach: {D:.1f} mm")
    t1 = math.atan2(v, w) + math.acos((L1**2 + D**2 - L2**2) / (2 * L1 * D))
    t2 = math.atan2(v - L1 * math.sin(t1), w - L1 * math.cos(t1))
    return [math.degrees(base), math.degrees(t1), math.degrees(t2)]


def smooth(u):
    return 10 * u**3 - 15 * u**4 + 6 * u**5


def joint_path(a, b):
    return [[a[i] + (b[i] - a[i]) * smooth(k / POINTS) for i in range(3)] for k in range(POINTS + 1)]


def set_coils():
    word = 0
    for i in range(3):
        word |= SEQUENCE[steps[i] % 4] << COIL_SHIFT[i]
    bus.write_i2c_block_data(MCP_ADDR, OLATA, [word & 0xFF, word >> 8])


def move_to(target, seconds):
    moves = []
    dirs = []
    for i in range(3):
        n = round(-target[i] * STEPS_PER_DEG[i]) - steps[i]
        dirs.append(1 if n > 0 else -1)
        moves.append(abs(n))

    total = max(moves)
    start = time.perf_counter()
    for k in range(total):
        for i in range(3):
            if (k + 1) * moves[i] // total > k * moves[i] // total:
                steps[i] += dirs[i]
        set_coils()
        wait = start + (k + 1) * seconds / total - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
    if total == 0:
        time.sleep(seconds)


def follow(points, seconds):
    for target in points[1:]:
        move_to(target, seconds / POINTS)


def grip(angle):
    servo.ChangeDutyCycle(2.5 + angle / 18)
    time.sleep(0.5)


# curve to the cup, ending head-on along the arm
grab_f = REST_REACH + GRAB_FORWARD
grab_l = GRAB_LEFT
r = math.hypot(grab_f, grab_l)
ctrl_f = grab_f - APPROACH_BACK * grab_f / r
ctrl_l = grab_l - APPROACH_BACK * grab_l / r

approach = []
for k in range(POINTS + 1):
    s = smooth(k / POINTS)
    f = (1 - s)**2 * REST_REACH + 2 * s * (1 - s) * ctrl_f + s**2 * grab_f
    l = 2 * s * (1 - s) * ctrl_l + s**2 * grab_l
    approach.append(angles(f, l, REST_HEIGHT))

lift = [angles(grab_f, grab_l, REST_HEIGHT + LIFT * smooth(k / POINTS)) for k in range(POINTS + 1)]

lifted = lift[-1]
turned = [lifted[0] - TURN_RIGHT, lifted[1], lifted[2]]
turn = joint_path(lifted, turned)

rest = angles(REST_REACH, 0, REST_HEIGHT)
home = joint_path(turned, rest)

for name, p in [("rest", rest), ("grab", approach[-1]), ("lifted", lifted), ("turned", turned)]:
    print(f"{name}: base {p[0]:.1f}, shoulder {p[1]:.1f}, forearm {p[2]:.1f}")

bus = smbus2.SMBus(1)
bus.write_byte_data(MCP_ADDR, IODIRA, 0x00)
bus.write_byte_data(MCP_ADDR, IODIRB, 0x00)

GPIO.setmode(GPIO.BCM)
GPIO.setup(SERVO_PIN, GPIO.OUT)
servo = GPIO.PWM(SERVO_PIN, 50)
servo.start(2.5 + GRIP_OPEN / 18)

steps = [round(-rest[i] * STEPS_PER_DEG[i]) for i in range(3)]

try:
    input("Arm at rest with jaws open, press Enter")
    set_coils()
    follow(approach, APPROACH_S)
    grip(GRIP_CLOSED)
    follow(lift, LIFT_S)
    follow(turn, TURN_S)
    time.sleep(HAND_WAIT_S)
    grip(GRIP_OPEN)
    follow(home, HOME_S)
    input("Arm home, press Enter to turn the motors off (the arm will go limp)")
finally:
    servo.stop()
    bus.write_i2c_block_data(MCP_ADDR, OLATA, [0x00, 0x00])
    GPIO.cleanup()
