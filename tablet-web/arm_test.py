"""Run one claw delivery with the arm on its own, to test and calibrate it.

Put the arm in its START pose (settings.ARM_START_DEG) with the jaws open and a cup at the boba station, then:
    python3 arm_test.py
The cup position, lift, turn and move times come from settings.py.
"""
import RPi.GPIO as GPIO

import settings
from hardware.arm import plan_paths
from hardware.i2c_bus import I2cBus
from hardware.mcp23017 import Mcp23017
from main import build_arm
from pins import MCP23017_ADDR


def main():
    """Print the joint angles of each pose, then grab, lift, turn and hand out one cup."""
    paths = plan_paths(settings.ARM_PICKUP_MM, settings.ARM_LIFT_MM, settings.ARM_TURN_DEG, settings.ARM_START_DEG)
    for name, p in [("start", paths["rest"]), ("grab", paths["approach"][-1]), ("lifted", paths["lift"][-1]),
                    ("turned", paths["turn"][-1])]:
        print(f"{name}: base {p[0]:.1f}, shoulder {p[1]:.1f}, forearm {p[2]:.1f}")
    GPIO.setmode(GPIO.BCM)
    mcp = Mcp23017(I2cBus(), MCP23017_ADDR)
    arm = build_arm(mcp)
    try:
        input("Arm at START with jaws open, cup at the boba station: press Enter")
        arm.move()
        input("Arm home, press Enter to turn the motors off (the arm will go limp)")
    finally:
        arm.stop()
        GPIO.cleanup()


if __name__ == "__main__":
    main()
