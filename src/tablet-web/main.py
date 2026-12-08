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
from hardware.placeholders import PlaceholderMover
from menu import DRINK_NAMES

DRINKS = DRINK_NAMES   # the tea list lives in menu.py

# Commands to really power the HDMI output off/on when the screen sleeps.
# Example (Raspberry Pi OS Bookworm): ["wlr-randr", "--output", "HDMI-A-1", "--off"]
SCREEN_ON_CMD = None
SCREEN_OFF_CMD = None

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


def build_threads(machine, sink):
    """The three controller threads. Returns (sequence_thread, all_threads); not started."""
    steps = build_default_steps(machine.turntable, machine.pour, machine.boba,
                                machine.shaker, machine.arm, sink)
    sequence_thread = SequenceThread(DrinkSequence(steps, sink), sink, machine.safe_stop)
    monitor = TemperatureMonitor(machine.heater, machine.light)
    threads = [
        sequence_thread,
        TemperatureThread(machine.sensors, monitor, sink, machine.heater),
        PresenceThread(machine.presence, PresenceTracker(), sink,
                       is_busy=lambda: sequence_thread.busy),
    ]
    return sequence_thread, threads


def stop_threads(threads):
    """Ask every thread to stop; threads[0] is the sequence thread."""
    for thread in threads:
        thread.stop()
    threads[0].join(timeout=10)   # a drink stops at the next step boundary
    for thread in threads[1:]:
        thread.join(timeout=2)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tea Shop master controller")
    parser.add_argument("--sim", action="store_true", help="run with simulated hardware")
    args = parser.parse_args(argv)

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication

    from gui.boba_gui import BobaWindow
    from gui.qt_bridge import QtBridge

    app = QApplication(sys.argv)
    install_signal_handlers(app.quit)
    heartbeat = QTimer()               # lets Python run signal handlers while Qt is busy
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(200)
    bridge = QtBridge()
    machine = build_sim(bridge) if args.sim else build_real(bridge)

    sequence_thread, threads = build_threads(machine, bridge)

    keys = {}
    if args.sim:
        def toggle_presence():
            machine.presence.close = not machine.presence.close
        keys[Qt.Key_P] = toggle_presence

    window = BobaWindow(bridge, sequence_thread.submit, DRINKS,
                        SCREEN_ON_CMD, SCREEN_OFF_CMD, keys)
    for thread in threads:
        thread.start()

    if args.sim:
        window.resize(1024, 600)
        window.show()
    else:
        window.showFullScreen()

    try:
        return app.exec()
    finally:
        stop_threads(threads)
        machine.cleanup()


if __name__ == "__main__":
    sys.exit(main())
