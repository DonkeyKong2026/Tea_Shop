"""Master controller for the Tea Shop machine.

Run on the Pi:       python3 main.py
Run anywhere (demo): python3 main.py --sim     (P: walk up / walk away, T: tap a card)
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
from control.payment import CardTap
from control.presence_tracker import PresenceTracker
from control.threads import RangeThread, SequenceThread
from gui.menu import MENU

DRINKS = MENU          # drink 1-3 (pumps 1-3, in this order) live in gui/menu.py

# Command to power the display on at start, or None.
# Example (Raspberry Pi OS Bookworm): ["wlr-randr", "--output", "HDMI-A-1", "--on"]
SCREEN_ON_CMD = None
SIM_SCALE = 2          # --sim shows the 480x320 screen at x2
SIM_FPS = (40, 30)     # --sim frame rates (active, idle): steady 25 ms frames look smoother than an uneven 60 fps

WAKE_DISTANCE_M = 0.50     # someone this close wakes the screen
TAP_DISTANCE_M = 0.05      # a card this close counts as paying
PAY_TIMEOUT_S = 60.0       # give up on a payment after this long

# Calibrate these on the real machine.
SCREW_STEPS = 400          # steps the cup screw turns to drop one cup
SCREW_STEP_DELAY_S = 0.002
PUMP_SECONDS = 3.0         # drink pumps 1-3
MILK_SECONDS = 2.0         # milk pump (pump 4)


def run_all(actions):
    """Try every action even if some fail, so one broken part can't stop the rest
    from being switched off."""
    for action in actions:
        try:
            action()
        except Exception as exc:
            print(f"Shutdown step failed: {exc}", file=sys.stderr)


def install_signal_handlers(quit_app):
    """Ctrl+C and `kill`/systemctl stop go through the normal shutdown (motors off etc.)."""
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *args: quit_app())


@dataclass
class Machine:
    wake_sensor: object
    card_sensor: object
    screw: object
    turntable: object
    pumps: list
    milk: object
    arm: object
    safe_stop: Callable[[], None]
    cleanup: Callable[[], None]


def build_sim(sink, delay_s=None):
    """Simulated parts for --sim and the tests."""
    from hardware.sim import SimMover, SimRange, SimRotator

    turn_s = 0.3 if delay_s is None else delay_s
    move_s = 0.8 if delay_s is None else delay_s
    sensor = SimRange()
    turntable = SimRotator(turn_s)

    def safe_stop():
        run_all([turntable.release])

    return Machine(
        wake_sensor=sensor,
        card_sensor=sensor,
        screw=SimMover(move_s),
        turntable=turntable,
        pumps=[SimMover(move_s) for _ in DRINKS],
        milk=SimMover(move_s),
        arm=SimMover(move_s),
        safe_stop=safe_stop,
        cleanup=safe_stop,
    )


def build_real(sink):
    """The real parts on the Pi's GPIO pins and the MCP23017 extender."""
    from hardware import gpio_devices
    from hardware.arm import Arm
    from hardware.i2c_bus import I2cBus
    from hardware.mcp23017 import Mcp23017
    from hardware.pumps import Pump
    from pins import CARD_SENSOR_PINS, MCP_MILK, MCP_PUMPS, SCREW_DIR, SCREW_STEP

    gpio_devices.setup()
    mcp = Mcp23017(I2cBus())
    stepper = gpio_devices.Stepper()
    wake_sensor = gpio_devices.DistanceSensor()
    if CARD_SENSOR_PINS is None:
        card_sensor = wake_sensor
    else:
        card_sensor = gpio_devices.DistanceSensor(*CARD_SENSOR_PINS)
    arm = Arm(mcp)

    def safe_stop():
        run_all([mcp.all_off, stepper.release])

    def cleanup():
        run_all([safe_stop, arm.stop, gpio_devices.cleanup])

    return Machine(
        wake_sensor=wake_sensor,
        card_sensor=card_sensor,
        screw=gpio_devices.StepDirStepper(SCREW_STEP, SCREW_DIR, SCREW_STEPS, SCREW_STEP_DELAY_S),
        turntable=stepper,
        pumps=[Pump(f"pump {i + 1}", mcp.output(pin), PUMP_SECONDS) for i, pin in enumerate(MCP_PUMPS)],
        milk=Pump("milk", mcp.output(MCP_MILK), MILK_SECONDS),
        arm=arm,
        safe_stop=safe_stop,
        cleanup=cleanup,
    )


@dataclass
class App:
    app: object
    window: object
    machine: Machine
    card: CardTap
    threads: list
    heartbeat: object

    def shutdown(self):
        """Stop the threads (ending any payment that is waiting), then switch everything off."""
        self.card.cancel()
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

    card = CardTap(TAP_DISTANCE_M, timeout_s=PAY_TIMEOUT_S)
    steps = build_default_steps(card, machine.screw, machine.turntable, machine.pumps,
                                machine.milk, machine.arm, bridge)
    sequence_thread = SequenceThread(DrinkSequence(steps, bridge), bridge, machine.safe_stop)
    threads = [
        sequence_thread,
        RangeThread(machine.wake_sensor, machine.card_sensor, PresenceTracker(), card, bridge,
                    is_busy=lambda: sequence_thread.busy, wake_distance_m=WAKE_DISTANCE_M),
    ]

    keys = {}
    if sim:
        keys[Qt.Key_P] = machine.wake_sensor.toggle_person
        keys[Qt.Key_T] = machine.card_sensor.tap

    window = BobaWindow(bridge, sequence_thread.submit, card.cancel, DRINKS, SCREEN_ON_CMD, keys,
                        fps=SIM_FPS if sim else None)
    for thread in threads:
        thread.start()
    return App(app, window, machine, card, threads, heartbeat)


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
