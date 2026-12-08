"""Controller for the Tea Shop machine.

Run on the Pi:       python3 main.py
Run anywhere (demo): python3 main.py --sim     (P: walk up / walk away, T: tap a card, H: warm / cool the room)
Esc quits and turns everything off.

This is the only file that builds real (or simulated) devices and connects them
to the controller. It reads the pins (pins.py) and every tunable value
(settings.py) and passes them in; everything else only knows the interfaces in
interfaces.py. The drinks, in pump order, are listed in gui/menu.py.
"""
import argparse
import logging
import signal
import sys
from dataclasses import dataclass
from typing import Callable

import settings
from control.drink_sequence import DrinkSequence, build_default_steps
from control.payment import CardTap
from control.presence_tracker import PresenceTracker
from control.temperature_light import TemperatureLight
from control.threads import RangeThread, SequenceThread, TemperatureThread
from gui.menu import MENU

DRINKS = MENU
LOG = logging.getLogger("tea_shop")


def run_all(actions):
    """Try every action even if some fail, so one broken part can't stop the rest from being switched off."""
    for action in actions:
        try:
            action()
        except Exception:
            LOG.exception("Shutdown step failed")


def install_signal_handlers(quit_app):
    """Ctrl+C and `kill`/systemctl stop go through the normal shutdown (motors off etc.)."""
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *args: quit_app())


@dataclass
class Machine:
    """Every part the drink sequence and the range thread need, real or simulated."""

    wake_sensor: object
    card_sensor: object
    screw: object
    turntable: object
    pumps: list
    arm: object
    temperature_sensor: object
    temperature_led: object
    safe_stop: Callable[[], None]
    cleanup: Callable[[], None]


def build_sim(sink, delay_s=None):
    """Simulated parts for --sim and the tests."""
    from hardware.sim import SimMover, SimRange, SimRotator, SimSwitch, SimTemperature

    turn_s = settings.SIM_TURN_S if delay_s is None else delay_s
    move_s = settings.SIM_MOVE_S if delay_s is None else delay_s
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
        arm=SimMover(move_s),
        temperature_sensor=SimTemperature(settings.SIM_TEMPERATURE_C),
        temperature_led=SimSwitch(),
        safe_stop=safe_stop,
        cleanup=safe_stop,
    )


def build_real(sink):
    """The real parts, all on the Pi's GPIO pins."""
    from hardware import gpio_devices
    from hardware.arm import Arm
    from hardware.mcp9808 import Mcp9808
    from hardware.pumps import Pump
    import pins

    gpio_devices.setup()
    turntable = gpio_devices.Stepper(pins.TURNTABLE_PINS, settings.TURNTABLE_STEPS,
                                     settings.TURNTABLE_STEP_DELAY_S, settings.TURNTABLE_REVERSED)
    screw = gpio_devices.Stepper(pins.SCREW_PINS, settings.SCREW_STEPS, settings.SCREW_STEP_DELAY_S,
                                 settings.SCREW_REVERSED)
    wake_sensor = gpio_devices.DistanceSensor(pins.WAKE_TRIG, pins.WAKE_ECHO)
    if pins.CARD_SENSOR_PINS is None:
        card_sensor = wake_sensor
    else:
        card_sensor = gpio_devices.DistanceSensor(*pins.CARD_SENSOR_PINS)
    arm_joint_pins = (pins.ARM_BASE_PINS, pins.ARM_SHOULDER_PINS)
    arm_outputs = gpio_devices.OutputPins(pin for joint in arm_joint_pins for pin in joint)
    arm = Arm(arm_outputs, pins.ARM_SERVO, arm_joint_pins, settings.ARM_REVERSED,
              settings.ARM_PICKUP_MM, settings.ARM_STAND_MM, settings.ARM_MOVE_S, settings.ARM_CARRY_S)
    pump_switches = [gpio_devices.OutputPin(pin) for pin in pins.PUMP_PINS]
    temperature_led = gpio_devices.OutputPin(pins.TEMPERATURE_LED_PIN)

    def safe_stop():
        run_all([*(switch.off for switch in pump_switches), arm_outputs.all_off,
                 turntable.release, screw.release])

    def cleanup():
        run_all([safe_stop, temperature_led.off, arm.stop, gpio_devices.cleanup])

    return Machine(
        wake_sensor=wake_sensor,
        card_sensor=card_sensor,
        screw=screw,
        turntable=turntable,
        pumps=[Pump(f"pump {i + 1}", switch, settings.PUMP_SECONDS) for i, switch in enumerate(pump_switches)],
        arm=arm,
        temperature_sensor=Mcp9808(pins.MCP9808_ADDR),
        temperature_led=temperature_led,
        safe_stop=safe_stop,
        cleanup=cleanup,
    )


@dataclass
class App:
    """The running program: Qt app, window, machine, payment and background threads."""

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
        # A drink in progress stops at the next step boundary, so give it longer.
        self.threads[0].join(timeout=10)
        for thread in self.threads[1:]:
            thread.join(timeout=2)
        self.machine.cleanup()


def build_app(sim):
    """Create the Qt app, the machine, the threads (started) and the window (not shown)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication

    from gui.qt_bridge import QtBridge
    from gui.window import TeaShopWindow

    app = QApplication.instance() or QApplication(sys.argv)
    install_signal_handlers(app.quit)
    # A timer that does nothing still wakes Python, so Ctrl+C is handled while Qt is busy.
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(200)
    bridge = QtBridge()
    machine = build_sim(bridge) if sim else build_real(bridge)

    card = CardTap(settings.TAP_DISTANCE_M, settings.TAP_READINGS, settings.PAY_TIMEOUT_S)
    steps = build_default_steps(card, machine.screw, machine.turntable, machine.pumps,
                                machine.arm, bridge, drink_count=len(DRINKS))
    sequence_thread = SequenceThread(DrinkSequence(steps, bridge), bridge, machine.safe_stop)
    tracker = PresenceTracker(settings.WAKE_READINGS, settings.SLEEP_AFTER_S)
    threads = [
        sequence_thread,
        RangeThread(machine.wake_sensor, machine.card_sensor, tracker, card, bridge,
                    is_busy=lambda: sequence_thread.busy, wake_distance_m=settings.WAKE_DISTANCE_M,
                    period_s=settings.RANGE_PERIOD_S),
        TemperatureThread(TemperatureLight(machine.temperature_sensor, machine.temperature_led,
                                           settings.ROOM_TEMPERATURE_C),
                          settings.TEMPERATURE_PERIOD_S),
    ]

    keys = {}
    if sim:
        keys[Qt.Key_P] = machine.wake_sensor.toggle_person
        keys[Qt.Key_T] = machine.card_sensor.tap
        keys[Qt.Key_H] = machine.temperature_sensor.toggle_warm

    window = TeaShopWindow(bridge, sequence_thread.submit, card.cancel, DRINKS,
                           settings.SIM_FPS if sim else settings.PI_FPS, settings.SCREEN_ON_CMD, keys)
    for thread in threads:
        thread.start()
    return App(app, window, machine, card, threads, heartbeat)


def main(argv=None):
    """Parse the command line, build everything, and run until the window closes."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Tea Shop machine controller")
    parser.add_argument("--sim", action="store_true", help="run with simulated hardware")
    args = parser.parse_args(argv)

    running = build_app(args.sim)
    if args.sim:
        running.window.resize(480 * settings.SIM_SCALE, 320 * settings.SIM_SCALE)
        running.window.show()
    else:
        running.window.showFullScreen()

    try:
        return running.app.exec()
    finally:
        running.shutdown()


if __name__ == "__main__":
    sys.exit(main())
