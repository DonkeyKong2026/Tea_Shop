"""Run one delivery with the arm on its own, to test and calibrate it.

Run from src/tea_shop on the Pi, with the arm in its START pose:  python3 arm_test.py
The pickup and stand positions and timings come from settings.py.
"""
import settings
from hardware import gpio_devices
from hardware.arm import Arm, plan_paths
from pins import ARM_BASE_PINS, ARM_SERVO, ARM_SHOULDER_PINS


def main():
    """Print where each move ends, then carry one cup from the pickup point to the stand."""
    for name, points in plan_paths(settings.ARM_PICKUP_MM, settings.ARM_STAND_MM).items():
        end = points[-1]
        print(f"{name} ends at: base {end[0]:.1f}, shoulder {end[1]:.1f}")
    gpio_devices.setup()
    joint_pins = (ARM_BASE_PINS, ARM_SHOULDER_PINS)
    outputs = gpio_devices.OutputPins(pin for joint in joint_pins for pin in joint)
    arm = Arm(outputs, ARM_SERVO, joint_pins, settings.ARM_REVERSED,
              settings.ARM_PICKUP_MM, settings.ARM_STAND_MM, settings.ARM_MOVE_S, settings.ARM_CARRY_S)
    try:
        input("Put a cup at the pickup point, then press Enter")
        arm.move()
    finally:
        arm.stop()
        outputs.all_off()
        gpio_devices.cleanup()


if __name__ == "__main__":
    main()
