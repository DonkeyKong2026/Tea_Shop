"""Master controller for the Tea Shop machine.

Run on the Pi:       python3 main.py
Run anywhere (demo): python3 main.py --sim     (P: walk up / walk away, T: tap a card)
Esc quits and turns everything off.

This is the only file that builds real (or simulated) devices and connects them
to the controller. It reads the pins (pins.py) and every tunable value
(settings.py) and passes them in; everything else only knows the interfaces in
interfaces.py. The drinks are listed in gui/menu.py.
"""
import argparse
import logging
import signal
import sys
from dataclasses import dataclass
from typing import Callable

import settings
from control.drink_sequence import DrinkSequence, build_default_steps
from control.guided_turn import GuidedTurn
from control.payment import CardTap
from control.presence_tracker import PresenceTracker
from control.temperature_monitor import TemperatureMonitor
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
    """Every part the drink sequence and the background threads need, real or simulated."""

    wake_sensor: object
    card_sensor: object
    cup_sensor: object
    boba: object
    turntable: object
    pump: object
    arm: object
    thermometer: object
    heater: object
    light: object
    safe_stop: Callable[[], None]
    cleanup: Callable[[], None]


def build_sim(sink, delay_s=None):
    """Simulated parts for --sim and the tests."""
    from hardware.sim import SimLight, SimMover, SimRange, SimRotator, SimSwitch, SimThermometer

    turn_s = settings.SIM_TURN_S if delay_s is None else delay_s
    move_s = settings.SIM_MOVE_S if delay_s is None else delay_s
    sensor = SimRange()
    turntable = SimRotator(turn_s)
    heater = SimSwitch()
    light = SimLight()

    def safe_stop():
        run_all([turntable.release])

    def cleanup():
        run_all([safe_stop, heater.off, light.off])

    return Machine(
        wake_sensor=sensor,
        card_sensor=sensor,
        cup_sensor=SimRange(settings.CUP_TARGET_M),   # in --sim a cup is always at the boba station
        boba=SimMover(move_s),
        turntable=turntable,
        pump=SimMover(move_s),
        arm=SimMover(move_s),
        thermometer=SimThermometer(heater, settings.SIM_START_F),
        heater=heater,
        light=light,
        safe_stop=safe_stop,
        cleanup=cleanup,
    )


def build_arm(mcp):
    """The claw arm on the MCP23017 (joints) and GPIO 12 (claw servo), with the moves from settings.py."""
    from hardware.arm import Arm
    import pins

    try:
        return Arm(mcp, pins.ARM_SERVO, pins.MCP_ARM_COILS, settings.ARM_PICKUP_MM, settings.ARM_LIFT_MM,
                   settings.ARM_TURN_DEG, settings.ARM_START_DEG, settings.ARM_APPROACH_S, settings.ARM_LIFT_S,
                   settings.ARM_TURN_S, settings.ARM_HOME_S, settings.ARM_HAND_WAIT_S)
    except ValueError as exc:
        # The cup position is out of reach or needs a joint past its limit: say so instead of a traceback.
        raise SystemExit(f"Arm settings problem: {exc}\nCheck ARM_PICKUP_MM, ARM_LIFT_MM, ARM_START_DEG in settings.py")


def build_real(sink):
    """The real parts on the Pi's GPIO pins and the MCP23017 extender."""
    import pins
    pins.require_valid_layout()       # blank or clashing pins stop it here, before anything is switched on
    from hardware import gpio_devices
    from hardware.i2c_bus import I2cBus
    from hardware.mcp23017 import Mcp23017
    from hardware.pumps import Pump
    from hardware.temperature_sensor import Mcp9808Sensor

    gpio_devices.setup()
    bus = I2cBus()
    mcp = Mcp23017(bus, pins.MCP23017_ADDR)
    heater = gpio_devices.Heater(pins.HEATER, pins.HEATER_ACTIVE_HIGH)
    light = gpio_devices.OutputPin(pins.TEMP_LED)
    pump_output = gpio_devices.OutputPin(pins.PUMP)
    stepper = gpio_devices.Stepper(pins.STEPPER_PINS)
    cup_sensor = gpio_devices.DistanceSensor(pins.CUP_TRIG, pins.CUP_ECHO)
    boba = gpio_devices.Stepper(pins.BOBA_PINS, steps=settings.BOBA_STEPS, rpm=settings.BOBA_RPM)
    wake_sensor = gpio_devices.DistanceSensor(pins.WAKE_TRIG, pins.WAKE_ECHO)
    if pins.CARD_SENSOR_PINS is None:
        card_sensor = wake_sensor
    else:
        card_sensor = gpio_devices.DistanceSensor(*pins.CARD_SENSOR_PINS)
    arm = build_arm(mcp)

    def safe_stop():
        run_all([pump_output.off, arm.release, stepper.release, boba.release])

    def cleanup():
        run_all([safe_stop, heater.off, light.off, arm.stop, gpio_devices.cleanup])

    return Machine(
        wake_sensor=wake_sensor,
        card_sensor=card_sensor,
        cup_sensor=cup_sensor,
        boba=boba,
        turntable=guided_turn(stepper, cup_sensor),
        pump=Pump("pump", pump_output, settings.PUMP_SECONDS),
        arm=arm,
        thermometer=Mcp9808Sensor(bus, pins.MCP9808_ADDR),
        heater=heater,
        light=light,
        safe_stop=safe_stop,
        cleanup=cleanup,
    )


def guided_turn(stepper, cup_sensor, log=print):
    """The turntable, stopped by the cup sensor at the boba station."""
    return GuidedTurn(stepper, cup_sensor, settings.CUP_TARGET_M, settings.CUP_TOLERANCE_M,
                      fast_steps=settings.TURN_FAST_STEPS, max_steps=settings.TURN_MAX_STEPS,
                      readings=settings.CUP_READINGS, creep_delay_s=settings.TURN_CREEP_S,
                      extra_steps=settings.TURN_EXTRA_STEPS, log=log)


def build_temperature_thread(machine, sink):
    """The thread that keeps the tea warm and switches the red LED."""
    monitor = TemperatureMonitor(machine.heater, machine.light, settings.COLD_F, settings.SERVE_F,
                                 settings.HEAT_OFF_F, settings.ROOM_F)
    return TemperatureThread(machine.thermometer, monitor, sink, machine.heater, settings.TEMP_PERIOD_S)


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
        """Stop the threads (ending any payment that's waiting), then switch everything off."""
        self.card.cancel()
        for thread in self.threads:
            thread.stop()
        # A drink in progress stops at the next step boundary, so give it longer.
        self.threads[0].join(timeout=10)
        for thread in self.threads[1:]:
            thread.join(timeout=2)
        self.machine.cleanup()


def build_app(sim):
    """Create the Qt app, the machine and the threads (started), and the window (not shown)."""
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
    steps = build_default_steps(card, machine.boba, machine.turntable, machine.pump, machine.arm, bridge)
    sequence_thread = SequenceThread(DrinkSequence(steps, bridge), bridge, machine.safe_stop)
    tracker = PresenceTracker(settings.WAKE_READINGS, settings.SLEEP_AFTER_S)
    threads = [
        sequence_thread,
        RangeThread(machine.wake_sensor, machine.card_sensor, tracker, card, bridge,
                    is_busy=lambda: sequence_thread.busy, wake_distance_m=settings.WAKE_DISTANCE_M,
                    period_s=settings.RANGE_PERIOD_S),
        build_temperature_thread(machine, bridge),
    ]

    keys = {}
    if sim:
        keys[Qt.Key_P] = machine.wake_sensor.toggle_person
        keys[Qt.Key_T] = machine.card_sensor.tap

    window = TeaShopWindow(bridge, sequence_thread.submit, card.cancel, DRINKS,
                           settings.SIM_FPS if sim else settings.PI_FPS, settings.SCREEN_ON_CMD, keys)
    for thread in threads:
        thread.start()
    return App(app, window, machine, card, threads, heartbeat)


def main(argv=None):
    """Parse the command line, build everything, and run until the window closes."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Tea Shop master controller")
    parser.add_argument("--sim", action="store_true", help="run with simulated hardware")
    args = parser.parse_args(argv)

    from pins import PinLayoutError
    try:
        running = build_app(args.sim)
    except PinLayoutError as exc:
        parser.exit(2, f"Pin layout problem: {exc}\n")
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
