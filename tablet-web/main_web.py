"""Master controller with the TABLET display: the Pi serves the GUI as a web page.

Run on the Pi:       python3 main_web.py
Run anywhere (demo): python3 main_web.py --sim
Build it up on the Pi, one real part at a time, the rest simulated:
                     python3 main_web.py --real range
                     python3 main_web.py --real range,pump   ... until --real all
Then open http://<pi-ip>:8000 on the tablet (http://localhost:8000/?debug=1 on a laptop).
Ctrl+C (or systemctl stop) shuts down and turns everything off.

Same machine as main.py (it reuses main.py's build_sim/build_real and settings.py);
only the display differs: WebBridge + a small web server instead of the Qt window.
The page shows the same street scene as gui/, from art drawn by web/make_art.py.
"""
import argparse
import logging
import sys
import threading

import settings
from control.drink_sequence import DrinkSequence, build_default_steps
from control.payment import CardTap
from control.presence_tracker import PresenceTracker
from control.threads import RangeThread, SequenceThread
from gui.menu import MENU
from main import (build_arm, build_real, build_sim, build_temperature_thread, guided_turn,
                  install_signal_handlers, run_all)
from web.make_art import ensure_art
from web.server import TabletServer
from web.web_bridge import WebBridge

LOG = logging.getLogger("tea_shop")

# The parts in the order the drink cycle uses them. Build the machine up one at a time:
#   python3 main_web.py --real range                 only the range finder is real
#   python3 main_web.py --real range,pump            ...then add the drink pump, and so on
# "temp" is the tea temperature loop: MCP9808 sensor + heater + red LED, together.
# "cup": the second HC-SR04 at the boba station. With "turntable" too, the turn stops on the cup.
PARTS = ("range", "temp", "cup", "pump", "turntable", "boba", "arm")
ALIASES = {"pump1": ("pump",), "pumps": ("pump",)}   # older names still work


def parse_real(text):
    """'range,pump' -> {'range', 'pump'}; 'all' -> every part; 'none' or '' -> nothing."""
    text = (text or "").strip().lower()
    if text in ("", "none"):
        return set()
    if text == "all":
        return set(PARTS)
    real = set()
    for part in (p.strip() for p in text.split(",") if p.strip()):
        real.update(ALIASES.get(part, (part,)))
    unknown = real - set(PARTS)
    if unknown:
        raise ValueError(f"unknown part(s) {sorted(unknown)}; choose from {', '.join(PARTS)}, pumps or all")
    return real


def build_mixed(sink, real):
    """The machine with the parts in `real` on real hardware and every other part simulated.

    With every part real this is exactly main.build_real; with none it is main.build_sim.
    """
    if real == set(PARTS):
        return build_real(sink)
    machine = build_sim(sink)
    if not real:
        return machine

    import pins
    pins.require_valid_layout(sorted(real))    # blank or clashing pins of the real parts stop it here
    from hardware import gpio_devices

    gpio_devices.setup()
    stops = [machine.turntable.release]
    extra_cleanup = []

    needs_mcp = "arm" in real       # only the arm is on the MCP23017
    if needs_mcp or "temp" in real:
        from hardware.i2c_bus import I2cBus
        bus = I2cBus()
    mcp = None
    if needs_mcp:
        from hardware.mcp23017 import Mcp23017
        mcp = Mcp23017(bus, pins.MCP23017_ADDR)
        stops.append(mcp.all_off)
    if "temp" in real:
        from hardware.temperature_sensor import Mcp9808Sensor
        machine.heater = gpio_devices.Heater(pins.HEATER, pins.HEATER_ACTIVE_HIGH)
        machine.light = gpio_devices.OutputPin(pins.TEMP_LED)
        machine.thermometer = Mcp9808Sensor(bus, pins.MCP9808_ADDR)
    if "range" in real:
        machine.wake_sensor = gpio_devices.DistanceSensor(pins.WAKE_TRIG, pins.WAKE_ECHO)
        machine.card_sensor = (machine.wake_sensor if pins.CARD_SENSOR_PINS is None
                               else gpio_devices.DistanceSensor(*pins.CARD_SENSOR_PINS))
    if "boba" in real:
        machine.boba = gpio_devices.Stepper(pins.BOBA_PINS, steps=settings.BOBA_STEPS, rpm=settings.BOBA_RPM)
        stops.append(machine.boba.release)
    if "cup" in real:
        machine.cup_sensor = gpio_devices.DistanceSensor(pins.CUP_TRIG, pins.CUP_ECHO)
    if "turntable" in real:
        stepper = gpio_devices.Stepper(pins.STEPPER_PINS)
        # With the real cup sensor the turn stops on the cup; without it, a fixed 50 steps.
        machine.turntable = guided_turn(stepper, machine.cup_sensor, LOG.info) if "cup" in real else stepper
        stops[0] = machine.turntable.release
    if "pump" in real:
        from hardware.pumps import Pump
        output = gpio_devices.OutputPin(pins.PUMP)
        stops.append(output.off)
        machine.pump = Pump("pump", output, settings.PUMP_SECONDS)
    if "arm" in real:
        machine.arm = build_arm(mcp)
        extra_cleanup.append(machine.arm.stop)

    def safe_stop():
        run_all(stops)

    def cleanup():
        run_all([safe_stop, machine.heater.off, machine.light.off] + extra_cleanup + [gpio_devices.cleanup])

    machine.safe_stop = safe_stop
    machine.cleanup = cleanup
    return machine


def build_threads(machine, sink):
    """The card reader and the three controller threads, wired the same way as main.build_app."""
    card = CardTap(settings.TAP_DISTANCE_M, settings.TAP_READINGS, settings.PAY_TIMEOUT_S)
    steps = build_default_steps(card, machine.boba, machine.turntable, machine.pump, machine.arm, sink)
    sequence_thread = SequenceThread(DrinkSequence(steps, sink), sink, machine.safe_stop)
    tracker = PresenceTracker(settings.WAKE_READINGS, settings.SLEEP_AFTER_S)
    range_thread = RangeThread(machine.wake_sensor, machine.card_sensor, tracker, card, sink,
                               is_busy=lambda: sequence_thread.busy,
                               wake_distance_m=settings.WAKE_DISTANCE_M,
                               period_s=settings.RANGE_PERIOD_S)
    return card, sequence_thread, [sequence_thread, range_thread, build_temperature_thread(machine, sink)]


def stop_threads(card, threads):
    """End any payment that's waiting, then stop the threads (a drink stops at the next step)."""
    card.cancel()
    for thread in threads:
        thread.stop()
    threads[0].join(timeout=10)
    for thread in threads[1:]:
        thread.join(timeout=2)


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Tea Shop master controller (tablet display)")
    parser.add_argument("--sim", action="store_true", help="every part simulated (same as --real none)")
    parser.add_argument("--real", metavar="PARTS",
                        help=f"only these parts are real, the rest simulated: comma list of {', '.join(PARTS)}, "
                             "or all / none (default: all)")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (default all)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        real = set() if args.sim else parse_real("all" if args.real is None else args.real)
    except ValueError as exc:
        parser.error(str(exc))

    ensure_art(MENU, log=LOG.info)
    quit_event = threading.Event()
    install_signal_handlers(quit_event.set)

    range_simulated = "range" not in real
    bridge = WebBridge(sim=range_simulated)
    from pins import PinLayoutError
    try:
        machine = build_mixed(bridge, real)
    except PinLayoutError as exc:
        parser.exit(2, f"Pin layout problem: {exc}\n")
    card, sequence_thread, threads = build_threads(machine, bridge)
    LOG.info("Real: %s   Simulated: %s", ", ".join(p for p in PARTS if p in real) or "nothing",
             ", ".join(p for p in PARTS if p not in real) or "nothing")

    server = None
    started = False
    try:
        server = TabletServer((args.host, args.port), bridge, sequence_thread.submit, card.cancel,
                              sim=machine.wake_sensor if range_simulated else None)
        for thread in threads:
            thread.start()
        started = True
        server.start()
        LOG.info("Tablet display on http://%s:%s/%s", args.host, args.port,
                 "   (range finder simulated: add ?debug=1 for walk-up and card buttons)"
                 if range_simulated else "")
        while not quit_event.wait(0.5):   # short waits so Ctrl+C is handled promptly
            pass
    finally:
        # Same order as main.py: stop the threads, then switch every part off.
        if started:
            stop_threads(card, threads)
        run_all([server.stop] if server is not None else [])
        machine.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
