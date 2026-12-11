"""Every pin in the tea machine, declared in one place. Run this file to edit them.

Run it to see or change the pin layout:

    python3 pins.py                          interactive editor (type "help")
    python3 pins.py --show                   print the table and the checks, change nothing
    python3 pins.py --set AIN1=23 PUMP=13    change pins and save
    python3 pins.py --load 3                 make snapshot 3 (see --history) the active layout
    python3 pins.py --load old_layout.csv    ... or any CSV file
    python3 pins.py --history                list the saved snapshots
    python3 pins.py --check                  also look for the I2C chips (MCP23017, MCP9808)

The active layout is the CSV file pin_layout.csv next to this file (you can edit it
in a spreadsheet too). Every run of this file also saves a snapshot of the active
layout to pinouts/pinout_<date>_<time>.csv, so old layouts can be loaded again.
A pin left blank is "not wired yet": the editor allows it, and the machine only
refuses to start a real part whose pins are blank, clash, or are out of range.

Pin numbers on the Pi are BCM numbers (GPIO 2-27). Pins on the MCP23017 are 0-15:
GPA0-GPA7 are 0-7 and GPB0-GPB7 are 8-15. Nothing here switches anything on.

The rest of the program only reads the constants below (STEPPER_PINS, PUMP, ...),
which are filled in from the active layout when this module is imported.
"""
import csv
import datetime
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYOUT_FILE = Path(os.environ.get("TEA_PIN_LAYOUT") or HERE / "pin_layout.csv")
HISTORY_DIR = Path(os.environ.get("TEA_PIN_HISTORY") or HERE / "pinouts")

CSV_COLUMNS = ["name", "owner", "where", "number", "header_pin", "purpose"]
PI_PINS = range(2, 28)            # GPIO 0 and 1 stay free for the HAT ID chip
MCP_PINS = range(0, 16)
BOOT_HIGH = range(2, 9)           # while the Pi boots, GPIO 2-8 float high and 9-27 float low
PWM_PINS = (12, 13, 18, 19)
UART_PINS = (14, 15)
I2C_ADDRESSES = range(0x08, 0x78)

# BCM number -> physical header pin
HEADER = {2: 3, 3: 5, 4: 7, 5: 29, 6: 31, 7: 26, 8: 24, 9: 21, 10: 19, 11: 23, 12: 32, 13: 33, 14: 8,
          15: 10, 16: 36, 17: 11, 18: 12, 19: 35, 20: 38, 21: 40, 22: 15, 23: 16, 24: 18, 25: 22,
          26: 37, 27: 13}

# The 3.5-inch SPI touchscreen's pins. The tablet replaced it, so they are free; they stay
# listed ("display") only while nothing else has taken them.
DISPLAY_PINS = {
    8: "SPI0 CE0 (LCD chip select)",
    9: "SPI0 MISO",
    10: "SPI0 MOSI",
    11: "SPI0 SCLK",
}


class PinLayoutError(ValueError):
    """The pin layout can't be read, or a value isn't allowed."""


@dataclass(frozen=True)
class Pin:
    name: str
    owner: str      # which part of the machine uses it
    purpose: str
    where: str      # "PI" or "MCP"
    number: int


@dataclass(frozen=True)
class Slot:
    """One wire: a pin on the Pi or the MCP23017 that a part is connected to."""

    name: str
    owner: str
    purpose: str
    where: str                  # "PI" or "MCP"
    default: "int | None"       # None = not wired / unassigned
    fixed: bool = False         # can't be moved (the Pi's I2C pins)
    starts_off: bool = False    # must be off while the Pi boots


@dataclass(frozen=True)
class Option:
    """A wiring setting that isn't a pin number."""

    name: str
    purpose: str
    default: object
    kind: str                   # "bool" or "addr"


SLOTS = (
    Slot("SDA", "i2c", "I2C data (MCP23017, MCP9808)", "PI", 2, fixed=True),
    Slot("SCL", "i2c", "I2C clock (MCP23017, MCP9808)", "PI", 3, fixed=True),
    Slot("AIN1", "stepper", "turntable coil A+", "PI", 23),
    Slot("AIN2", "stepper", "turntable coil A-", "PI", 27),
    Slot("BIN1", "stepper", "turntable coil B+", "PI", 22),
    Slot("BIN2", "stepper", "turntable coil B-", "PI", 26),
    Slot("WAKE_TRIG", "wake sensor", "HC-SR04 trigger (wake + card tap)", "PI", 5),
    Slot("WAKE_ECHO", "wake sensor", "HC-SR04 echo (voltage divider!)", "PI", 6),
    Slot("CUP_TRIG", "cup sensor", "boba-station HC-SR04 trigger (stops the turntable)", "PI", 4),
    Slot("CUP_ECHO", "cup sensor", "boba-station HC-SR04 echo (voltage divider!)", "PI", 17),
    Slot("CARD_TRIG", "card sensor", "optional separate card-tap HC-SR04 trigger; blank = wake sensor does both", "PI", None),
    Slot("CARD_ECHO", "card sensor", "optional separate card-tap HC-SR04 echo (voltage divider!)", "PI", None),
    Slot("BOBA_AIN1", "boba", "boba dispenser coil A+", "PI", 20),
    Slot("BOBA_AIN2", "boba", "boba dispenser coil A-", "PI", 21),
    Slot("BOBA_BIN1", "boba", "boba dispenser coil B+", "PI", 24),
    Slot("BOBA_BIN2", "boba", "boba dispenser coil B-", "PI", 25),
    Slot("ARM_SERVO", "arm", "claw servo", "PI", 12),
    Slot("HEATER", "heater", "heating pad MOSFET gate", "PI", 18, starts_off=True),
    Slot("TEMP_LED", "light", "red LED: on from room temperature up", "PI", 16, starts_off=True),
    Slot("PUMP", "pump", "drink pump (IRL640A gate)", "PI", 7, starts_off=True),
    Slot("BASE_AIN1", "arm", "base DRV8833 AIN1", "MCP", 0),
    Slot("BASE_AIN2", "arm", "base DRV8833 AIN2", "MCP", 1),
    Slot("BASE_BIN1", "arm", "base DRV8833 BIN1", "MCP", 2),
    Slot("BASE_BIN2", "arm", "base DRV8833 BIN2", "MCP", 3),
    Slot("SHLD_AIN1", "arm", "shoulder DRV8833 AIN1", "MCP", 4),
    Slot("SHLD_AIN2", "arm", "shoulder DRV8833 AIN2", "MCP", 5),
    Slot("SHLD_BIN1", "arm", "shoulder DRV8833 BIN1", "MCP", 6),
    Slot("SHLD_BIN2", "arm", "shoulder DRV8833 BIN2", "MCP", 7),
    Slot("ELBW_AIN1", "arm", "elbow DRV8833 AIN1", "MCP", 8),
    Slot("ELBW_AIN2", "arm", "elbow DRV8833 AIN2", "MCP", 9),
    Slot("ELBW_BIN1", "arm", "elbow DRV8833 BIN1", "MCP", 10),
    Slot("ELBW_BIN2", "arm", "elbow DRV8833 BIN2", "MCP", 11),
)

OPTIONS = (
    Option("HEATER_ACTIVE_HIGH", "True: GPIO high turns the heating pad on. Flip if it's reversed.", True, "bool"),
    Option("MCP23017_ADDR", "I2C address of the pin extender", 0x20, "addr"),
    Option("MCP9808_ADDR", "I2C address of the temperature sensor (A0-A2 to GND)", 0x18, "addr"),
)

SLOT_BY_NAME = {s.name: s for s in SLOTS}
OPTION_BY_NAME = {o.name: o for o in OPTIONS}
OPTIONAL_BLANK = {"CARD_TRIG", "CARD_ECHO"}      # blank is normal for these
STEPPER_COILS = (("AIN1", "AIN2"), ("BIN1", "BIN2"), ("BOBA_AIN1", "BOBA_AIN2"), ("BOBA_BIN1", "BOBA_BIN2"))

# Which parts of the machine use which owners (for starting only some real parts).
PART_OWNERS = {
    "range": {"wake sensor", "card sensor"},
    "temp": {"light", "heater", "i2c"},
    "cup": {"cup sensor"},
    "pump": {"pump"},
    "turntable": {"stepper"},
    "boba": {"boba"},
    "arm": {"arm", "i2c"},
}


# values
def default_values():
    """The layout as written in the code above: every slot and option at its default."""
    values = {s.name: s.default for s in SLOTS}
    values.update({o.name: o.default for o in OPTIONS})
    return values


def parse_value(name, text):
    """Turn what a person typed (or a CSV cell held) into a value for `name`. Raises PinLayoutError."""
    text = str(text).strip()
    if name in OPTION_BY_NAME:
        option = OPTION_BY_NAME[name]
        if option.kind == "bool":
            if text.lower() in ("true", "yes", "on", "1", "high"):
                return True
            if text.lower() in ("false", "no", "off", "0", "low"):
                return False
            raise PinLayoutError(f"{name} must be true or false, not '{text}'")
        try:
            value = int(text, 0)
        except ValueError:
            raise PinLayoutError(f"{name} must be an I2C address like 0x20, not '{text}'") from None
        if value not in I2C_ADDRESSES:
            raise PinLayoutError(f"{name}: 0x{value:02X} is not a usable I2C address (0x08-0x77)")
        return value
    if name not in SLOT_BY_NAME:
        raise PinLayoutError(f"unknown pin '{name}' (type list to see every name)")
    slot = SLOT_BY_NAME[name]
    if text.lower() in ("", "-", "none", "blank", "unassigned"):
        if slot.fixed:
            raise PinLayoutError(f"{name} can't be blank: it is the Pi's I2C pin")
        return None
    cleaned = text.lower().removeprefix("gpio").removeprefix("gp").strip()
    try:
        value = int(cleaned, 0)
    except ValueError:
        raise PinLayoutError(f"{name} must be a pin number or blank, not '{text}'") from None
    valid = PI_PINS if slot.where == "PI" else MCP_PINS
    if value not in valid:
        if slot.where == "PI":
            raise PinLayoutError(f"{name}: GPIO {value} is not usable (GPIO 2-27; GPIO 0 and 1 are the HAT ID chip)")
        raise PinLayoutError(f"{name}: MCP23017 pins are 0-15 (GPA0-7 = 0-7, GPB0-7 = 8-15), not {value}")
    if slot.fixed and value != slot.default:
        raise PinLayoutError(f"{name} can't move: it is the Pi's I2C pin (GPIO {slot.default})")
    return value


def format_value(name, value):
    """The text for a value, as written in the CSV."""
    if name in OPTION_BY_NAME:
        if OPTION_BY_NAME[name].kind == "bool":
            return "true" if value else "false"
        return f"0x{value:02X}"
    return "" if value is None else str(value)


def header_pin(slot, value):
    """Physical header pin for a Pi slot, '' otherwise."""
    return str(HEADER[value]) if slot.where == "PI" and value in HEADER else ""


# checks
def users(values):
    """(where, number) -> the slot names that use it."""
    users = {}
    for slot in SLOTS:
        if values[slot.name] is not None:
            users.setdefault((slot.where, values[slot.name]), []).append(slot.name)
    return users


def clashes(values):
    """Names of every slot that shares its pin with another slot."""
    return {name for names in users(values).values() if len(names) > 1 for name in names}


def validate(values):
    """Return (errors, warnings) for a layout. Errors stop the machine from starting, and warnings are just advice."""
    errors, warnings = [], []
    for (where, number), names in users(values).items():
        if len(names) > 1:
            pin = f"GPIO {number}" if where == "PI" else f"MCP pin {number}"
            errors.append(f"{pin} is used by {' and '.join(names)}")
    for slot in SLOTS:
        value = values[slot.name]
        if value is None:
            continue
        valid = PI_PINS if slot.where == "PI" else MCP_PINS
        if value not in valid:
            errors.append(f"{slot.name}: {value} is out of range")
    card = [values["CARD_TRIG"], values["CARD_ECHO"]]
    if (card[0] is None) != (card[1] is None):
        errors.append("CARD_TRIG and CARD_ECHO must both be set, or both blank")

    blank = [s.name for s in SLOTS if values[s.name] is None and s.name not in OPTIONAL_BLANK]
    if blank:
        warnings.append(f"{len(blank)} pin(s) are blank (not wired yet): {', '.join(blank)}")

    active_high = values["HEATER_ACTIVE_HIGH"]
    for slot in SLOTS:
        value = values[slot.name]
        if value is None or slot.where != "PI":
            continue
        if slot.starts_off:
            boots_high = value in BOOT_HIGH
            if slot.name == "HEATER" and not active_high:
                if not boots_high:
                    warnings.append(f"HEATER: GPIO {value} floats low while the Pi boots, which turns an active-low heater ON")
            elif boots_high:
                warnings.append(f"{slot.name}: GPIO {value} floats high while the Pi boots, so the {slot.owner} "
                                "may switch on before the program starts (GPIO 9-27 start low)")
        if slot.name == "ARM_SERVO" and value not in PWM_PINS:
            warnings.append(f"ARM_SERVO: GPIO {value} is not a hardware PWM pin ({', '.join(map(str, PWM_PINS))})")
        if value in UART_PINS:
            warnings.append(f"{slot.name}: GPIO {value} is the Pi's serial port; turn the serial console off in raspi-config")
    for first, second in STEPPER_COILS:
        a, b = values[first], values[second]
        if a is not None and b is not None and (a in BOOT_HIGH) != (b in BOOT_HIGH):
            warnings.append(f"{first}/{second} (GPIO {a}/{b}) start at different levels while the Pi boots, "
                            "so a coil could be powered; put both in GPIO 2-8 or both in 9-27")
    return errors, warnings


def build_pins(values):
    """The Pin rows for a layout (assigned slots only, then any display pins nothing else took)."""
    pins = [Pin(s.name, s.owner, s.purpose, s.where, values[s.name]) for s in SLOTS if values[s.name] is not None]
    taken = {p.number for p in pins if p.where == "PI"}
    pins += [Pin(f"LCD_{n}", "display", purpose, "PI", n) for n, purpose in DISPLAY_PINS.items() if n not in taken]
    return pins


def find_duplicates(pins):
    """Return every (where, number) that more than one pin uses."""
    counts = Counter((p.where, p.number) for p in pins)
    return [key for key, n in counts.items() if n > 1]


# CSV
def csv_rows(values):
    rows = []
    for slot in SLOTS:
        value = values[slot.name]
        rows.append([slot.name, slot.owner, slot.where, format_value(slot.name, value),
                     header_pin(slot, value), slot.purpose])
    for option in OPTIONS:
        rows.append([option.name, "option", "", format_value(option.name, values[option.name]), "", option.purpose])
    return rows


def write_csv(values, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        writer.writerows(csv_rows(values))


def read_csv(path):
    """Read a layout CSV into {name: value}. Names missing from the file are left out (they keep their defaults)."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
    except OSError as exc:
        raise PinLayoutError(f"can't read {path}: {exc}") from exc
    if not rows or "name" not in rows[0] or "number" not in rows[0]:
        raise PinLayoutError(f"{path} isn't a pin layout CSV (it needs name and number columns)")
    found = {}
    for line, row in enumerate(rows, start=2):
        name = (row["name"] or "").strip()
        if not name:
            continue
        try:
            found[name] = parse_value(name, row["number"] or "")
        except PinLayoutError as exc:
            raise PinLayoutError(f"{path} line {line}: {exc}") from exc
    return found


def snapshot(values, directory=None, now=None):
    """Save the layout as pinout_<date>_<time>.csv in the history folder and return its path."""
    directory = Path(directory or HISTORY_DIR)
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d_%H%M%S")
    path = directory / f"pinout_{stamp}.csv"
    n = 2
    while path.exists():
        path = directory / f"pinout_{stamp}_{n}.csv"
        n += 1
    write_csv(values, path)
    return path


def history(directory=None):
    """The saved snapshots, oldest first."""
    directory = Path(directory or HISTORY_DIR)
    return sorted(directory.glob("pinout_*.csv")) if directory.is_dir() else []


# the active layout, as the rest of the program sees it
def _load_active():
    values = default_values()
    try:
        if LAYOUT_FILE.exists():
            values.update(read_csv(LAYOUT_FILE))
    except PinLayoutError as exc:
        return default_values(), str(exc)
    return values, None


_VALUES, LAYOUT_LOAD_ERROR = _load_active()


def _get(*names):
    return tuple(_VALUES[n] for n in names)


I2C_SDA, I2C_SCL = _get("SDA", "SCL")
STEPPER_PINS = _get("AIN1", "AIN2", "BIN1", "BIN2")        # turntable DRV8833 AIN1, AIN2, BIN1, BIN2
WAKE_TRIG, WAKE_ECHO = _get("WAKE_TRIG", "WAKE_ECHO")
CUP_TRIG, CUP_ECHO = _get("CUP_TRIG", "CUP_ECHO")           # boba-station sensor that stops the turntable
# The wake sensor also reads card taps unless a separate card sensor has both of its pins set.
CARD_SENSOR_PINS = (_VALUES["CARD_TRIG"], _VALUES["CARD_ECHO"]) if _VALUES["CARD_TRIG"] is not None else None
BOBA_PINS = _get("BOBA_AIN1", "BOBA_AIN2", "BOBA_BIN1", "BOBA_BIN2")
ARM_SERVO, HEATER, TEMP_LED, PUMP = _get("ARM_SERVO", "HEATER", "TEMP_LED", "PUMP")
HEATER_ACTIVE_HIGH = _VALUES["HEATER_ACTIVE_HIGH"]
MCP_ARM_BASE = _get("BASE_AIN1", "BASE_AIN2", "BASE_BIN1", "BASE_BIN2")
MCP_ARM_SHOULDER = _get("SHLD_AIN1", "SHLD_AIN2", "SHLD_BIN1", "SHLD_BIN2")
MCP_ARM_ELBOW = _get("ELBW_AIN1", "ELBW_AIN2", "ELBW_BIN1", "ELBW_BIN2")
MCP_ARM_COILS = (MCP_ARM_BASE, MCP_ARM_SHOULDER, MCP_ARM_ELBOW)
MCP23017_ADDR, MCP9808_ADDR = _get("MCP23017_ADDR", "MCP9808_ADDR")

PINS = build_pins(_VALUES)


def require_valid_layout(parts=None):
    """Raise PinLayoutError unless the active layout can run these real parts (all of them if None).

    No pins can clash or be out of range, and every pin of the parts being started
    has to be set. `parts` are names from PART_OWNERS.
    """
    fix = "Run  python3 pins.py  to fix the pin layout."
    if LAYOUT_LOAD_ERROR:
        raise PinLayoutError(f"{LAYOUT_LOAD_ERROR}. {fix}")
    errors, _ = validate(_VALUES)
    owners = set().union(*(PART_OWNERS[p] for p in (parts if parts is not None else PART_OWNERS)))
    blank = [s.name for s in SLOTS if s.owner in owners and _VALUES[s.name] is None and s.name not in OPTIONAL_BLANK]
    if errors or blank:
        lines = errors + ([f"these pins are blank: {', '.join(blank)}"] if blank else [])
        raise PinLayoutError("; ".join(lines) + f". {fix}")


if __name__ == "__main__":
    # `python3 pins.py` just launches the editor (pin_editor.py). It is run, not imported,
    # so this file still depends on nothing else and the machine never loads the editor.
    import runpy
    runpy.run_module("pin_editor", run_name="__main__")
