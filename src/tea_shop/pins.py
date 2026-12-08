"""Every pin in the tea machine, declared in one place.

Run this file once after wiring:  python3 pins.py
It prints the pin table, warns about any pin used twice, and checks that the
MCP9808 temperature sensor (0x18) answers on I2C. It does not switch anything on.

Every part is wired straight to the Pi; pin numbers are BCM numbers. All 26
usable pins (GPIO 2-27) are taken except GPIO 4. GPIO 0 and 1 stay free for the
HAT ID chip.

While the Pi boots, GPIO 2-8 float high and GPIO 9-27 float low. So the pumps
and the LED sit on pins that start low (nothing switches on at boot), and each stepper coil's two
inputs start at the same level (both low = off, both high = brake), so no coil
is powered before the program starts.
"""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Pin:
    name: str
    owner: str
    purpose: str
    number: int


I2C_SDA = 2                       # header 3
I2C_SCL = 3                       # header 5
MCP9808_ADDR = 0x18

# Every stepper is on a DRV8833: four pins each, IN1, IN2 (coil A), IN3, IN4 (coil B).
TURNTABLE_PINS = (23, 27, 22, 26)      # header 16, 13, 15, 37
SCREW_PINS = (20, 21, 16, 13)          # header 38, 40, 36, 33
ARM_BASE_PINS = (10, 11, 18, 19)       # header 19, 23, 12, 35
ARM_SHOULDER_PINS = (7, 8, 14, 15)     # header 26, 24, 8, 10

WAKE_TRIG = 5                     # header 29: HC-SR04 trigger
WAKE_ECHO = 6                     # header 31: HC-SR04 echo, through a voltage divider

# A second HC-SR04 just for card taps needs two free pins, and only GPIO 4 is
# left, so the wake sensor also reads card taps.
CARD_SENSOR_PINS = None

ARM_SERVO = 12                    # header 32: claw servo signal (hardware PWM pin)

PUMP_PINS = (17, 24, 25)          # header 11, 18, 22: drink pumps 1-3 (menu order)
TEMPERATURE_LED_PIN = 9           # header 21: LED, on while the MCP9808 reads above room temperature

SPARE_PINS = (4,)                 # header 7


def _driver_pins(name, owner, part, numbers):
    """Pin rows for one DRV8833's IN1-IN4."""
    return [Pin(f"{name}_IN{k + 1}", owner, f"{part} DRV8833 IN{k + 1}", n) for k, n in enumerate(numbers)]


PINS = [
    Pin("SDA", "i2c", "I2C data (MCP9808 temperature)", I2C_SDA),
    Pin("SCL", "i2c", "I2C clock (MCP9808 temperature)", I2C_SCL),
    Pin("WAKE_TRIG", "wake sensor", "HC-SR04 trigger (wake + card tap)", WAKE_TRIG),
    Pin("WAKE_ECHO", "wake sensor", "HC-SR04 echo (voltage divider!)", WAKE_ECHO),
    Pin("ARM_SERVO", "arm", "claw servo signal", ARM_SERVO),
    *_driver_pins("TT", "turntable", "turntable", TURNTABLE_PINS),
    *_driver_pins("SCREW", "screw", "cup screw", SCREW_PINS),
    *_driver_pins("BASE", "arm", "arm base (yaw)", ARM_BASE_PINS),
    *_driver_pins("SHLD", "arm", "arm shoulder", ARM_SHOULDER_PINS),
    *[Pin(f"PUMP_{i + 1}", "pumps", f"drink {i + 1} pump enable", pin) for i, pin in enumerate(PUMP_PINS)],
    Pin("TEMP_LED", "temperature", "LED: on above room temperature", TEMPERATURE_LED_PIN),
    *[Pin(f"SPARE_{n}", "spare", "free", n) for n in SPARE_PINS],
]


def find_duplicates(pins):
    """Return every pin number that more than one pin row uses."""
    counts = Counter(p.number for p in pins)
    return [number for number, n in counts.items() if n > 1]


def main():
    """Print the pin table, report duplicate pins, and check the temperature sensor answers on I2C."""
    print(f"{'NAME':<11}{'OWNER':<13}{'GPIO':<6}PURPOSE")
    for pin in PINS:
        print(f"{pin.name:<11}{pin.owner:<13}{pin.number:<6}{pin.purpose}")
    print()

    dupes = find_duplicates(PINS)
    if dupes:
        for number in dupes:
            print(f"WARNING: GPIO {number} is used more than once")
    else:
        print("No duplicate pins")

    try:
        import smbus2
    except ImportError:
        print("smbus2 not available, skipping I2C check")
        return
    try:
        bus = smbus2.SMBus(1)
    except OSError:
        print("I2C bus 1 not found - enable I2C with sudo raspi-config (Interface Options)")
        return
    try:
        bus.read_byte(MCP9808_ADDR)
        print(f"MCP9808 found at 0x{MCP9808_ADDR:02X}")
    except OSError:
        print(f"MCP9808 NOT FOUND at 0x{MCP9808_ADDR:02X} - check wiring, run i2cdetect -y 1")


if __name__ == "__main__":
    main()
