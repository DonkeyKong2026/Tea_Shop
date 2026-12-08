"""Run one delivery with the arm on its own, to test and calibrate it.

Run from src/tea_shop on the Pi, with the arm in its START pose:  python3 arm_test.py
The pickup and stand positions and timings come from settings.py.
"""
import RPi.GPIO as GPIO

import settings
from hardware.arm import Arm, plan_paths
from hardware.i2c_bus import I2cBus
from hardware.mcp23017 import Mcp23017
from pins import ARM_SERVO, MCP23017_ADDR, MCP_ARM_ELBOW, MCP_ARM_SHOULDER, MCP_ARM_YAW


def main():
    """Print where each move ends, then carry one cup from the pickup point to the stand."""
    for name, points in plan_paths(settings.ARM_PICKUP_MM, settings.ARM_STAND_MM).items():
        end = points[-1]
        print(f"{name} ends at: base {end[0]:.1f}, shoulder {end[1]:.1f}, forearm {end[2]:.1f}")
    GPIO.setmode(GPIO.BCM)
    mcp = Mcp23017(I2cBus(), MCP23017_ADDR)
    arm = Arm(mcp, ARM_SERVO, (MCP_ARM_YAW, MCP_ARM_SHOULDER, MCP_ARM_ELBOW), settings.ARM_REVERSED,
              settings.ARM_PICKUP_MM, settings.ARM_STAND_MM, settings.ARM_MOVE_S, settings.ARM_CARRY_S)
    try:
        input("Put a cup at the pickup point, then press Enter")
        arm.move()
    finally:
        arm.stop()
        mcp.all_off()
        GPIO.cleanup()


if __name__ == "__main__":
    main()
