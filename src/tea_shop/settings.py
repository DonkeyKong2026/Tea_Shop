"""Every value to tune on the real machine, in one place.

Only main.py (and the arm's own test entry point) reads this module; it passes
the values into the parts it builds. Pins live in pins.py.
"""

# Range finder
WAKE_DISTANCE_M = 0.50
WAKE_READINGS = 5
SLEEP_AFTER_S = 60.0
RANGE_PERIOD_S = 0.06

# Card-tap payment
TAP_DISTANCE_M = 0.05
TAP_READINGS = 3
PAY_TIMEOUT_S = 60.0

# Steppers. All are on DRV8833 drivers in full steps (200 per motor revolution).
# If a motor turns the wrong way, set its REVERSED value to True.
TURNTABLE_STEPS = 50
TURNTABLE_STEP_DELAY_S = 0.01
TURNTABLE_REVERSED = False

SCREW_STEPS = 400
SCREW_STEP_DELAY_S = 0.005
SCREW_REVERSED = False

# Base (yaw), shoulder, elbow. Not reversed means: base turns left seen from
# above, shoulder and elbow lift, when their angle increases.
ARM_REVERSED = (False, False, False)

# Pumps
PUMP_SECONDS = 3.0
MILK_SECONDS = 2.0

# Arm: where the cup is picked up (on the turntable, at the pump station) and set
# down (on the stand), in mm: x forward, y right, z = the surface the cup stands on.
ARM_PICKUP_MM = (300, -50, 50)
ARM_STAND_MM = (300, 50, 50)
ARM_MOVE_S = 4.0
ARM_CARRY_S = 6.0

# Touchscreen frame rates (active screens, waiting screens). The Pi's 3.5-inch SPI
# screen can't show much more than 12 fps, and drawing less often on the waiting
# screens leaves the CPU free to time the range finder's echoes. On a laptop,
# steady 25 ms frames look smoother than an uneven 60 fps.
PI_FPS = (12, 8)
SIM_FPS = (40, 30)
SIM_SCALE = 2

# Simulated part timings for --sim (seconds)
SIM_TURN_S = 0.3
SIM_MOVE_S = 0.8

# Command to power the display on at start, or None.
# Example (Raspberry Pi OS Bookworm): ["wlr-randr", "--output", "HDMI-A-1", "--on"]
SCREEN_ON_CMD = None
