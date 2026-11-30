import time
import RPi.GPIO as GPIO

# pins (placeholders)
STEP_PIN = 0  # TODO: step pin
DIR_PIN = 0   # TODO: direction pin
EN_PIN = 0    # TODO: enable pin

# motor settings (placeholders)
STEPS_PER_REV = 200   # full steps per motor revolution
MICROSTEPS = 8        # TODO: match M0-M2 jumpers on the DRV8825
GEAR_RATIO = 3        # TODO: belt or gear reduction
STEP_DELAY = 0.001    # TODO: seconds between steps

# positions in degrees (placeholders)
POS_A = 0     # TODO: first position
POS_B = 90    # TODO: second position

steps_per_deg = STEPS_PER_REV * MICROSTEPS * GEAR_RATIO / 360

GPIO.setmode(GPIO.BCM)
GPIO.setup(STEP_PIN, GPIO.OUT)
GPIO.setup(DIR_PIN, GPIO.OUT)
GPIO.setup(EN_PIN, GPIO.OUT)
GPIO.output(EN_PIN, GPIO.LOW)

current_step = 0


def move_to(angle):
    global current_step
    target = round(angle * steps_per_deg)
    steps = target - current_step
    GPIO.output(DIR_PIN, GPIO.HIGH if steps > 0 else GPIO.LOW)
    for _ in range(abs(steps)):
        GPIO.output(STEP_PIN, GPIO.HIGH)
        time.sleep(STEP_DELAY / 2)
        GPIO.output(STEP_PIN, GPIO.LOW)
        time.sleep(STEP_DELAY / 2)
    current_step = target


# TODO: home the motor here before moving

try:
    while True:
        move_to(POS_A)
        time.sleep(1)
        move_to(POS_B)
        time.sleep(1)
except KeyboardInterrupt:
    pass

GPIO.output(EN_PIN, GPIO.HIGH)
GPIO.cleanup()
