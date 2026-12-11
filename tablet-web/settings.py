"""Every value to tune on the real machine, in one place.

Only main.py (and the arm's own test entry point) reads this module; it passes
the values into the parts it builds. Pins live in pins.py.
"""

# Range finder
WAKE_DISTANCE_M = 0.50
WAKE_READINGS = 5
SLEEP_AFTER_S = 60.0
RANGE_PERIOD_S = 0.06

# Tea temperature (degrees F). The red LED is on from ROOM_F up (23 C, same as the team's
# Final-Demo). The heater turns on below SERVE_F and off at HEAT_OFF_F (no clicking in
# between). The tablet shows red below COLD_F, yellow below SERVE_F, green from SERVE_F.
ROOM_F = 73.4
COLD_F = 50.0
SERVE_F = 90.0
HEAT_OFF_F = 100.0
TEMP_PERIOD_S = 1.0

# Card-tap payment
TAP_DISTANCE_M = 0.05
TAP_READINGS = 3
PAY_TIMEOUT_S = 60.0

# Boba dispenser (stepper screw)
BOBA_STEPS = 200      # full steps per serving (200 = one turn of a 1.8-degree stepper)
BOBA_RPM = 30

# Guided turn: the second HC-SR04 looks at the boba station. The table turns TURN_FAST_STEPS
# at full speed, then one step at a time until the sensor reads CUP_TARGET_M +/- CUP_TOLERANCE_M
# for CUP_READINGS pings in a row, then TURN_EXTRA_STEPS more to centre the cup. No cup by
# TURN_MAX_STEPS: the table stops and the drink fails. 50 steps = 90 degrees.
# Measure the real distance with `python3 bench.py cup` (cup sitting at the boba station).
CUP_TARGET_M = 0.05
CUP_TOLERANCE_M = 0.02
CUP_READINGS = 2
TURN_FAST_STEPS = 40      # 72 degrees
TURN_MAX_STEPS = 65       # 117 degrees
TURN_EXTRA_STEPS = 0
TURN_CREEP_S = 0.06       # per step while creeping (one sensor ping per step)

# The drink pump: how long it runs per order (every drink pours the same thing)
PUMP_SECONDS = 3.0

# Arm (claw): grabs the cup at the boba station, lifts it, turns right to hand it out.
# ARM_PICKUP_MM is where the cup stands, in mm from the arm's base: x forward, y right,
# z = the surface it stands on. Measure it on the real machine (python3 arm_test.py prints the joint angles).
ARM_PICKUP_MM = (300, -50, 50)
ARM_START_DEG = (0.0, 65.7, -70.2)   # base, shoulder, forearm angles of the pose you home the arm to by hand
ARM_LIFT_MM = 30          # the claw arcs this high on the way in, and lifts the cup this far before turning
ARM_TURN_DEG = 90         # base turns this far right to hand the cup out
ARM_APPROACH_S = 4.0      # seconds for each move
ARM_LIFT_S = 1.5
ARM_TURN_S = 3.0
ARM_HOME_S = 4.0
ARM_HAND_WAIT_S = 3.0     # holds the cup out this long before opening the claw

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
SIM_START_F = 60.0     # simulated tea warms 0.5 F per reading while the heater is on

# Command to power the display on at start, or None.
# Example (Raspberry Pi OS Bookworm): ["wlr-randr", "--output", "HDMI-A-1", "--on"]
SCREEN_ON_CMD = None
