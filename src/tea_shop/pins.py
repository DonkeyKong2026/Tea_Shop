"""Every pin in the tea machine, declared in one place.

Run this file once after wiring:  python3 pins.py
It prints the pin table, warns about any pin used twice, and checks that the
MCP23017 pin extender (0x20) answers on I2C. It does not switch anything on.

Pin numbers on the Pi are BCM numbers. Pins on the MCP23017 are 0-15:
GPA0-GPA7 are 0-7 and GPB0-GPB7 are 8-15.
"""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Pin:
    name: str
    owner: str      # which part of the machine uses it
    purpose: str
    where: str      # "PI" or "MCP"
    number: int


# Pi pins
I2C_SDA = 2
I2C_SCL = 3

# Every stepper is on a DRV8833: four pins each, IN1, IN2 (coil A), IN3, IN4 (coil B).
TURNTABLE_PINS = (23, 27, 22, 26)   # header 16, 13, 15, 37
SCREW_PINS = (20, 21, 16, 13)       # header 38, 40, 36, 33

WAKE_TRIG = 5                     # HC-SR04 trigger (moved from 25: LCD reset)
WAKE_ECHO = 6                     # HC-SR04 echo, voltage divider! (moved from 24: LCD data/command)

# The wake sensor also reads card taps. For a second HC-SR04 just for card
# taps, set this to (4, 19): trigger, echo (voltage divider on the echo).
CARD_SENSOR_PINS = None

ARM_SERVO = 12                    # header 32: claw servo signal (the extender has no PWM)

# 3.5-inch SPI touchscreen (waveshare35a-style). Confirm against the board's back labels.
DISPLAY_PINS = {
    7: "SPI0 CE1 (touch chip select)",
    8: "SPI0 CE0 (LCD chip select)",
    9: "SPI0 MISO",
    10: "SPI0 MOSI",
    11: "SPI0 SCLK",
    17: "touch IRQ",
    24: "LCD data/command",
    25: "LCD reset",
}

# ---- MCP23017 pins (0 = GPA0 ... 15 = GPB7) ------------------------------
MCP_ARM_YAW = (0, 1, 2, 3)        # GPA0-GPA3 (chip pins 21-24): base DRV8833 IN1-IN4
MCP_ARM_SHOULDER = (4, 5, 6, 7)   # GPA4-GPA7 (chip pins 25-28): shoulder DRV8833 IN1-IN4
MCP_ARM_ELBOW = (8, 9, 10, 11)    # GPB0-GPB3 (chip pins 1-4): elbow DRV8833 IN1-IN4
MCP_PUMPS = (12, 13, 14)          # GPB4-GPB6 (chip pins 5-7): drink pumps 1-3 (menu order)
MCP_MILK = 15                     # GPB7 (chip pin 8): milk pump

# ---- I2C addresses -------------------------------------------------------
MCP23017_ADDR = 0x20




def _driver_pins(name, owner, part, where, numbers):
    """Pin rows for one DRV8833's IN1-IN4."""
    return [Pin(f"{name}_IN{k + 1}", owner, f"{part} DRV8833 IN{k + 1}", where, n) for k, n in enumerate(numbers)]


PINS = [
    Pin("SDA", "i2c", "I2C data (MCP23017)", "PI", I2C_SDA),
    Pin("SCL", "i2c", "I2C clock (MCP23017)", "PI", I2C_SCL),
    Pin("WAKE_TRIG", "wake sensor", "HC-SR04 trigger (wake + card tap)", "PI", WAKE_TRIG),
    Pin("WAKE_ECHO", "wake sensor", "HC-SR04 echo (voltage divider!)", "PI", WAKE_ECHO),
    Pin("SPARE_4", "spare", "optional card-tap HC-SR04 trigger", "PI", 4),
    Pin("SPARE_19", "spare", "optional card-tap HC-SR04 echo", "PI", 19),
    Pin("ARM_SERVO", "3-axis arm", "claw servo signal", "PI", ARM_SERVO),
    *_driver_pins("TT", "turntable", "turntable", "PI", TURNTABLE_PINS),
    *_driver_pins("SCREW", "screw", "cup screw", "PI", SCREW_PINS),
    *_driver_pins("YAW", "3-axis arm", "base (yaw)", "MCP", MCP_ARM_YAW),
    *_driver_pins("SHLD", "3-axis arm", "shoulder", "MCP", MCP_ARM_SHOULDER),
    *_driver_pins("ELBW", "3-axis arm", "elbow", "MCP", MCP_ARM_ELBOW),
    *[Pin(f"PUMP_{i + 1}", "pumps", f"drink {i + 1} pump enable", "MCP", pin) for i, pin in enumerate(MCP_PUMPS)],
    Pin("MILK", "pumps", "milk pump enable", "MCP", MCP_MILK),
] + [Pin(f"LCD_{n}", "display", purpose, "PI", n) for n, purpose in DISPLAY_PINS.items()]


def find_duplicates(pins):
    """Return every (where, number) that more than one pin uses."""
    counts = Counter((p.where, p.number) for p in pins)
    return [key for key, n in counts.items() if n > 1]


def location(pin):
    if pin.where == "MCP":
        bank = "A" if pin.number < 8 else "B"
        return f"MCP GP{bank}{pin.number % 8}"
    return f"PI {pin.number}"


def main():
    print(f"{'NAME':<11}{'OWNER':<13}{'LOCATION':<11}PURPOSE")
    for pin in PINS:
        print(f"{pin.name:<11}{pin.owner:<13}{location(pin):<11}{pin.purpose}")
    print()

    dupes = find_duplicates(PINS)
    if dupes:
        for where, number in dupes:
            print(f"WARNING: {where} {number} is used more than once")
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
        bus.read_byte(MCP23017_ADDR)
        print(f"MCP23017 found at 0x{MCP23017_ADDR:02X}")
    except OSError:
        print(f"MCP23017 NOT FOUND at 0x{MCP23017_ADDR:02X} - check wiring, run i2cdetect -y 1")


if __name__ == "__main__":
    main()
