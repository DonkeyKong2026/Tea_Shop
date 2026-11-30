"""Master controller for the Tea Shop boba machine.

Run on the Pi:       python3 main.py
Run anywhere (demo): python3 main.py --sim     (press P to walk up / walk away)
Esc quits and turns everything off.

This is the only file that builds real (or simulated) devices and connects them
to the controller. Everything else only knows the interfaces in interfaces.py.
"""
import argparse
import signal
import sys
from dataclasses import dataclass
from typing import Callable

from control.drink_sequence import DrinkSequence, build_default_steps
from control.presence_tracker import PresenceTracker
from control.temperature_monitor import TemperatureMonitor
from control.threads import PresenceThread, SequenceThread, TemperatureThread
from gui.menu import MENU
from hardware.placeholders import PlaceholderMover

DRINKS = MENU          # the teas (name, kanji, colours, one-liner) live in gui/menu.py

# Commands to power the display on at start. The idle screen is now an attract
# loop, so SCREEN_OFF_CMD is kept for later but not used.
# Example (Raspberry Pi OS Bookworm): ["wlr-randr", "--output", "HDMI-A-1", "--off"]
SCREEN_ON_CMD = None
SCREEN_OFF_CMD = None
SIM_SCALE = 2          # --sim shows the 480x320 screen at x2

# How long the placeholder parts "run" (seconds)
POUR_SECONDS = 3.0
BOBA_SECONDS = 2.0
ARM_SECONDS = 3.0


def run_all(actions):
    """Try every action even if some fail, so one broken part can't stop the rest
    from being switched off."""
    for action in actions:
        try:
            action()
        except Exception as exc:
            print(f"Shutdown step failed: {exc}", file=sys.stderr)


def install_signal_handlers(quit_app):
    """Ctrl+C and `kill`/systemctl stop go through the normal shutdown (heater off etc.)."""
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *args: quit_app())


@dataclass
class Machine:
    heater: object
    light: object
    sensors: list
    presence: object
    turntable: object
    pour: object
    boba: object
    shaker: object
    arm: object
    safe_stop: Callable[[], None]
    cleanup: Callable[[], None]


def build_sim(sink, delay_s=None):
    from hardware.sim import SimLight, SimMover, SimPresence, SimRotator, SimSwitch, SimTemperatureSensor

    turn_s = 0.3 if delay_s is None else delay_s
    move_s = 0.8 if delay_s is None else delay_s
    heater = SimSwitch()
    light = SimLight()
    turntable = SimRotator(turn_s)

    def safe_stop():
        run_all([heater.off, turntable.release])

    def cleanup():
        run_all([safe_stop, light.off])

    return Machine(heater, light, [SimTemperatureSensor(heater)], SimPresence(), turntable,
                   SimMover(move_s), SimMover(move_s), SimMover(move_s), SimMover(move_s),
                   safe_stop, cleanup)


def build_real(sink):
    from hardware import gpio_devices
    from hardware.i2c_bus import I2cBus
    from hardware.mcp23017 import Mcp23017
    from hardware.temperature_sensor import Mcp9808Sensor
    from pins import MCP_ARM, MCP_BOBA, MCP_POUR

    gpio_devices.setup()
    bus = I2cBus()
    mcp = Mcp23017(bus)
    heater = gpio_devices.Heater()
    light = gpio_devices.RgbLight()
    stepper = gpio_devices.Stepper()

    def safe_stop():
        run_all([heater.off, mcp.all_off, stepper.release])

    def cleanup():
        run_all([safe_stop, light.off, gpio_devices.cleanup])

    return Machine(
        heater=heater,
        light=light,
        sensors=[Mcp9808Sensor(bus)],   # add a second Mcp9808Sensor(bus, 0x19) here if needed
        presence=gpio_devices.DistanceSensor(),
        turntable=stepper,
        pour=PlaceholderMover("pour", POUR_SECONDS, mcp.output(MCP_POUR)),
        boba=PlaceholderMover("boba", BOBA_SECONDS, mcp.output(MCP_BOBA)),
        shaker=gpio_devices.Shaker(),
        arm=PlaceholderMover("arm", ARM_SECONDS, mcp.output(MCP_ARM)),
        safe_stop=safe_stop,
        cleanup=cleanup,
    )


@dataclass
class App:
    app: object
    window: object
    machine: Machine
    threads: list
    heartbeat: object

    def shutdown(self):
        for thread in self.threads:
            thread.stop()
        self.threads[0].join(timeout=10)   # a drink stops at the next step boundary
        for thread in self.threads[1:]:
            thread.join(timeout=2)
        self.machine.cleanup()


def build_app(sim):
    """Create the Qt app, the machine, the threads (started) and the window (not shown)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication

    from gui.boba_gui import BobaWindow
    from gui.qt_bridge import QtBridge

    app = QApplication.instance() or QApplication(sys.argv)
    install_signal_handlers(app.quit)
    heartbeat = QTimer()               # lets Python run signal handlers while Qt is busy
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(200)
    bridge = QtBridge()
    machine = build_sim(bridge) if sim else build_real(bridge)

    steps = build_default_steps(machine.turntable, machine.pour, machine.boba,
                                machine.shaker, machine.arm, bridge)
    sequence_thread = SequenceThread(DrinkSequence(steps, bridge), bridge, machine.safe_stop)
    monitor = TemperatureMonitor(machine.heater, machine.light)
    threads = [
        sequence_thread,
        TemperatureThread(machine.sensors, monitor, bridge, machine.heater),
        PresenceThread(machine.presence, PresenceTracker(), bridge,
                       is_busy=lambda: sequence_thread.busy),
    ]

    keys = {}
    if sim:
        def toggle_presence():
            machine.presence.close = not machine.presence.close
        keys[Qt.Key_P] = toggle_presence

    window = BobaWindow(bridge, sequence_thread.submit, DRINKS,
                        SCREEN_ON_CMD, SCREEN_OFF_CMD, keys)
    for thread in threads:
        thread.start()
    return App(app, window, machine, threads, heartbeat)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tea Shop master controller")
    parser.add_argument("--sim", action="store_true", help="run with simulated hardware")
    args = parser.parse_args(argv)

    running = build_app(args.sim)
    if args.sim:
        running.window.resize(480 * SIM_SCALE, 320 * SIM_SCALE)
        running.window.show()
    else:
        running.window.showFullScreen()

    try:
        return running.app.exec()
    finally:
        running.shutdown()


if __name__ == "__main__":
    sys.exit(main())
