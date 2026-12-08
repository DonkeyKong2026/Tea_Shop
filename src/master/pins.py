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

STEPPER_PINS = (23, 27, 22, 26)   # DRV8833 AIN1, AIN2, BIN1, BIN2 (BIN2 moved from 17: touch IRQ)

WAKE_TRIG = 5                     # HC-SR04 trigger (moved from 25: LCD reset)
WAKE_ECHO = 6                     # HC-SR04 echo, voltage divider! (moved from 24: LCD data/command)

# The wake sensor also reads card taps. For a second HC-SR04 just for card
# taps, set this to (4, 19): trigger, echo (voltage divider on the echo).
CARD_SENSOR_PINS = None

SCREW_STEP = 20                   # cup screw stepper driver STEP
SCREW_DIR = 21                    # cup screw stepper driver DIR

ARM_SERVO = 12                    # 3-axis arm gripper servo (src/arm/cup_grab.py)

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
MCP_PUMPS = (0, 1, 2)             # GPA0-GPA2: drink pumps 1-3 (menu order)
MCP_MILK = 3                      # GPA3: milk pump
MCP_ARM_STEP = (8, 9, 10)         # GPB0-GPB2: 3-axis arm base, shoulder, elbow STEP
MCP_ARM_DIR = (11, 12, 13)        # GPB3-GPB5: 3-axis arm base, shoulder, elbow DIR

# ---- I2C addresses -------------------------------------------------------
MCP23017_ADDR = 0x20


PINS = [
    Pin("SDA", "i2c", "I2C data (MCP23017)", "PI", I2C_SDA),
    Pin("SCL", "i2c", "I2C clock (MCP23017)", "PI", I2C_SCL),
    Pin("AIN1", "stepper", "turntable coil A+", "PI", STEPPER_PINS[0]),
    Pin("AIN2", "stepper", "turntable coil A-", "PI", STEPPER_PINS[1]),
    Pin("BIN1", "stepper", "turntable coil B+", "PI", STEPPER_PINS[2]),
    Pin("BIN2", "stepper", "turntable coil B-", "PI", STEPPER_PINS[3]),
    Pin("WAKE_TRIG", "wake sensor", "HC-SR04 trigger (wake + card tap)", "PI", WAKE_TRIG),
    Pin("WAKE_ECHO", "wake sensor", "HC-SR04 echo (voltage divider!)", "PI", WAKE_ECHO),
    Pin("SPARE_4", "spare", "optional card-tap HC-SR04 trigger", "PI", 4),
    Pin("SPARE_19", "spare", "optional card-tap HC-SR04 echo", "PI", 19),
    Pin("SCREW_STEP", "screw", "cup screw driver STEP", "PI", SCREW_STEP),
    Pin("SCREW_DIR", "screw", "cup screw driver DIR", "PI", SCREW_DIR),
    Pin("ARM_SERVO", "3-axis arm", "gripper servo", "PI", ARM_SERVO),
    Pin("PUMP_1", "pumps", "drink 1 pump enable", "MCP", MCP_PUMPS[0]),
    Pin("PUMP_2", "pumps", "drink 2 pump enable", "MCP", MCP_PUMPS[1]),
    Pin("PUMP_3", "pumps", "drink 3 pump enable", "MCP", MCP_PUMPS[2]),
    Pin("MILK", "pumps", "milk pump enable", "MCP", MCP_MILK),
    Pin("ARM_STEP_B", "3-axis arm", "base DRV8825 STEP", "MCP", MCP_ARM_STEP[0]),
    Pin("ARM_STEP_S", "3-axis arm", "shoulder DRV8825 STEP", "MCP", MCP_ARM_STEP[1]),
    Pin("ARM_STEP_E", "3-axis arm", "elbow DRV8825 STEP", "MCP", MCP_ARM_STEP[2]),
    Pin("ARM_DIR_B", "3-axis arm", "base DRV8825 DIR", "MCP", MCP_ARM_DIR[0]),
    Pin("ARM_DIR_S", "3-axis arm", "shoulder DRV8825 DIR", "MCP", MCP_ARM_DIR[1]),
    Pin("ARM_DIR_E", "3-axis arm", "elbow DRV8825 DIR", "MCP", MCP_ARM_DIR[2]),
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
