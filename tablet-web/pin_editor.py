"""The pin layout editor: what `python3 pins.py` runs.

Shows the layout, changes pins, loads old layouts, and saves a CSV snapshot every run.
pins.py holds the layout itself (the slots, the checks, the CSV files) and is all the
machine needs. This module is the tool people use on top of it, and the machine never loads it.
"""
import argparse
import sys
from pathlib import Path

from pins import (
    DISPLAY_PINS,
    HEADER,
    HISTORY_DIR,
    LAYOUT_FILE,
    MCP_PINS,
    OPTIONS,
    PI_PINS,
    SLOTS,
    SLOT_BY_NAME,
    UART_PINS,
    PinLayoutError,
    clashes,
    default_values,
    format_value,
    header_pin,
    history,
    parse_value,
    read_csv,
    snapshot,
    users,
    validate,
    write_csv,
)


def location(slot, value):
    if value is None:
        return "(blank)"
    if slot.where == "MCP":
        return f"MCP GP{'A' if value < 8 else 'B'}{value % 8}"
    return f"PI {value}"


# display
def table(values):
    """The whole layout as text, with a '!' on any pin that clashes with another."""
    clash = clashes(values)
    lines = [f"  {'NAME':<11}{'OWNER':<13}{'LOCATION':<13}{'HDR':<5}PURPOSE"]
    for slot in SLOTS:
        value = values[slot.name]
        mark = "!" if slot.name in clash else " "
        lines.append(f"{mark} {slot.name:<11}{slot.owner:<13}{location(slot, value):<13}"
                     f"{header_pin(slot, value):<5}{slot.purpose}")
    lines.append("")
    for option in OPTIONS:
        lines.append(f"  {option.name:<24}{format_value(option.name, values[option.name]):<7}{option.purpose}")
    return "\n".join(lines)


def free_pins(values):
    """Text listing the Pi and MCP pins nothing uses."""
    used = users(values)
    pi = [n for n in PI_PINS if ("PI", n) not in used]
    mcp = [n for n in MCP_PINS if ("MCP", n) not in used]
    notes = []
    for n in pi:
        if n in DISPLAY_PINS:
            notes.append(f"{n} (header {HEADER[n]}, was the LCD: {DISPLAY_PINS[n]})")
        elif n in UART_PINS:
            notes.append(f"{n} (header {HEADER[n]}, serial port: turn the serial console off to use it)")
        else:
            notes.append(f"{n} (header {HEADER[n]})")
    return ("Free Pi GPIO: " + (", ".join(notes) if notes else "none")
            + "\nFree MCP23017 pins: " + (", ".join(map(str, mcp)) if mcp else "none"))


def problems_text(values):
    errors, warnings = validate(values)
    lines = [f"ERROR: {e}" for e in errors] + [f"warning: {w}" for w in warnings]
    return "\n".join(lines) if lines else "No problems found."


def i2c_check(values, say=print):
    """Look for the MCP23017 and MCP9808 on the I2C bus."""
    try:
        import smbus2
    except ImportError:
        say("smbus2 not available, skipping I2C check")
        return
    try:
        bus = smbus2.SMBus(1)
    except OSError:
        say("I2C bus 1 not found - enable I2C with sudo raspi-config (Interface Options)")
        return
    for name in ("MCP23017_ADDR", "MCP9808_ADDR"):
        addr = values[name]
        label = name.replace("_ADDR", "")
        try:
            bus.read_byte(addr)
            say(f"{label} found at 0x{addr:02X}")
        except OSError:
            say(f"{label} NOT FOUND at 0x{addr:02X} - check wiring, run i2cdetect -y 1")


# the editor
HELP = """Commands:
  list                      show every pin and the checks
  set NAME VALUE ...        move pins, e.g.  set PUMP 13   or   set AIN1=23 AIN2=27   (blank = not wired)
  swap A B                  swap the pins of two names
  walk [PART]               go through every pin (or only those whose part contains PART) one by one;
                            Enter keeps it, - makes it blank, q stops
  free                      show the pins nothing uses
  history                   list the saved snapshots
  load N | FILE.csv         load snapshot N (from history) or a CSV file (use save to make it active)
  reset [NAME]              put one pin, or everything, back to the code's defaults
  revert                    throw away changes made since the last save
  check                     look for the MCP23017 and MCP9808 on the I2C bus
  save                      make this layout the active one (refused while pins clash)
  quit                      leave (asks about unsaved changes)
Values: GPIO numbers 2-27 for the Pi, 0-15 for the MCP23017, - or blank for 'not wired',
true/false for HEATER_ACTIVE_HIGH, 0x20 style for I2C addresses."""


class Editor:
    """The interactive pin editor. `ask` reads a line and `say` prints one, and tests can fake both."""

    def __init__(self, values, ask=input, say=print, layout_file=None, history_dir=None):
        self.values = dict(values)
        self.saved = dict(values)
        self.ask = ask
        self.say = say
        self.layout_file = Path(layout_file or LAYOUT_FILE)
        self.history_dir = Path(history_dir or HISTORY_DIR)

    # helpers
    def show(self):
        self.say(table(self.values))
        self.say("")
        self.say(problems_text(self.values))
        if self.values != self.saved:
            self.say("(unsaved changes: type save)")

    def set_many(self, tokens):
        pairs = []
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if "=" in token:
                name, _, text = token.partition("=")
                index += 1
            elif index + 1 < len(tokens):
                name, text = token, tokens[index + 1]
                index += 2
            else:
                raise PinLayoutError(f"'{token}' needs a value, e.g.  set {token} 13")
            pairs.append((name.strip().upper(), text))
        parsed = [(name, parse_value(name, text)) for name, text in pairs]
        for name, value in parsed:
            self.values[name] = value

    def swap(self, first, second):
        first, second = first.upper(), second.upper()
        for name in (first, second):
            if name not in SLOT_BY_NAME:
                raise PinLayoutError(f"unknown pin '{name}'")
            if SLOT_BY_NAME[name].fixed:
                raise PinLayoutError(f"{name} can't move")
        if SLOT_BY_NAME[first].where != SLOT_BY_NAME[second].where:
            raise PinLayoutError("one is on the Pi and the other on the MCP23017; they can't swap")
        self.values[first], self.values[second] = self.values[second], self.values[first]

    def walk(self, part=None):
        for slot in SLOTS:
            if slot.fixed or (part and part.lower() not in slot.owner.lower() and part.lower() not in slot.name.lower()):
                continue
            while True:
                current = location(slot, self.values[slot.name])
                answer = self.ask(f"{slot.name} ({slot.owner}: {slot.purpose}) [{current}]: ").strip()
                if answer.lower() == "q":
                    return
                if answer == "":
                    break
                try:
                    self.values[slot.name] = parse_value(slot.name, answer)
                    break
                except PinLayoutError as exc:
                    self.say(f"  {exc}")

    def save(self):
        errors, _ = validate(self.values)
        if errors:
            raise PinLayoutError("not saved, fix these first: " + "; ".join(errors))
        write_csv(self.values, self.layout_file)
        self.saved = dict(self.values)
        self.say(f"Saved {self.layout_file}")

    def list_history(self):
        files = history(self.history_dir)
        if not files:
            self.say("No snapshots yet (one is saved every time pins.py finishes).")
        for number, path in enumerate(files, start=1):
            self.say(f"  {number:>3}  {path.name}")
        return files

    def load(self, where):
        files = history(self.history_dir)
        if where.isdigit():
            number = int(where)
            if not 1 <= number <= len(files):
                raise PinLayoutError(f"no snapshot {number}; type history to see the list")
            path = files[number - 1]
        else:
            path = Path(where)
            if not path.exists() and (self.history_dir / where).exists():
                path = self.history_dir / where
        loaded = default_values()
        loaded.update(read_csv(path))
        self.values = loaded
        self.say(f"Loaded {path.name}. Type save to make it the active layout.")

    def reset(self, name=None):
        defaults = default_values()
        if name is None:
            self.values = defaults
            return
        name = name.upper()
        if name not in defaults:
            raise PinLayoutError(f"unknown pin '{name}'")
        self.values[name] = defaults[name]

    # the loop
    def run(self):
        self.say("Tea machine pin layout editor. Type help for the commands.")
        self.show()
        while True:
            try:
                line = self.ask("pins> ")
            except (EOFError, KeyboardInterrupt):
                self.say("")
                line = "quit"
            words = line.split()
            command = words[0].lower() if words else "list"
            args = words[1:]
            try:
                if command in ("quit", "q", "exit"):
                    if self.values != self.saved:
                        try:
                            answer = self.ask("Unsaved changes. Save them? [y/n] ").strip().lower()
                        except (EOFError, KeyboardInterrupt):
                            answer = "n"
                        if answer.startswith("y"):
                            self.save()
                    return self.saved
                if command in ("help", "h", "?"):
                    self.say(HELP)
                elif command in ("list", "l", "show"):
                    self.show()
                elif command == "set":
                    self.set_many(args)
                    self.show()
                elif command == "swap" and len(args) == 2:
                    self.swap(*args)
                    self.show()
                elif command == "walk":
                    self.walk(args[0] if args else None)
                    self.show()
                elif command == "free":
                    self.say(free_pins(self.values))
                elif command == "history":
                    self.list_history()
                elif command == "load" and args:
                    self.load(" ".join(args))
                    self.show()
                elif command == "reset":
                    self.reset(args[0] if args else None)
                    self.show()
                elif command == "revert":
                    self.values = dict(self.saved)
                    self.show()
                elif command == "check":
                    i2c_check(self.values, self.say)
                elif command == "save":
                    self.save()
                else:
                    self.say(f"Unknown command '{line.strip()}'. Type help.")
            except PinLayoutError as exc:
                self.say(f"  {exc}")


def main(argv=None, ask=input, say=print, layout_file=None, history_dir=None, exit_on_error=False):
    """Run the pin tool. It always finishes by saving a snapshot of the active layout, and returns that file's path."""
    parser = argparse.ArgumentParser(description="Show or change the tea machine's pin layout")
    parser.add_argument("--show", action="store_true", help="print the table and checks, change nothing")
    parser.add_argument("--set", nargs="+", metavar="NAME=VALUE", help="change pins and save")
    parser.add_argument("--load", metavar="N|FILE", help="make snapshot N (see --history) or a CSV file the active layout")
    parser.add_argument("--history", action="store_true", help="list the saved snapshots")
    parser.add_argument("--reset", action="store_true", help="put every pin back to the code's defaults and save")
    parser.add_argument("--check", action="store_true", help="also look for the I2C chips")
    args = parser.parse_args(argv)

    layout_file = Path(layout_file or LAYOUT_FILE)
    history_dir = Path(history_dir or HISTORY_DIR)
    values = default_values()
    try:
        if layout_file.exists():
            values.update(read_csv(layout_file))
    except PinLayoutError as exc:
        say(f"Note: {exc}\nStarting from the defaults; saving will replace that file.")
        values = default_values()
    editor = Editor(values, ask, say, layout_file, history_dir)
    failed = False
    try:
        if args.history:
            editor.list_history()
        elif args.reset or args.set or args.load:
            if args.reset:
                editor.reset()
            if args.load:
                editor.load(args.load)
            if args.set:
                editor.set_many(args.set)
            editor.save()
            say(problems_text(editor.saved))
        elif args.show or args.check:
            say(table(values))
            say("")
            say(problems_text(values))
            if args.check:
                i2c_check(values, say)
        else:
            editor.run()
    except PinLayoutError as exc:
        say(f"ERROR: {exc}")
        failed = True
    finally:
        path = snapshot(editor.saved, history_dir)
        if not layout_file.exists():
            write_csv(editor.saved, layout_file)
        say(f"Saved a snapshot of the pin layout: {path}")
    if failed and exit_on_error:
        sys.exit(1)
    return path


if __name__ == "__main__":
    main(exit_on_error=True)
