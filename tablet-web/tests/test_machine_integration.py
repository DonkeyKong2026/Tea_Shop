"""The real machine built the way main.py / main_web.py build it, run through one whole drink.

Fake RPi.GPIO and smbus2 stand in for the Pi, so this checks that every part is wired to the
pins in pins.py, the parts work together in order, and nothing drives a pin it doesn't own.
"""
import sys
import threading
import time
import types

import pytest

import pins
import settings
from control.drink_sequence import DrinkSequence, build_default_steps
from control.payment import CardTap
from hardware.sim import RecordingSink
from interfaces import Drink, StepKind


class FakeGpio:
    BCM, OUT, IN, HIGH, LOW = "BCM", "OUT", "IN", 1, 0

    def __init__(self):
        self.setup_pins, self.writes, self.duties, self.cleaned = {}, [], [], False
        self.levels = {}

    def setwarnings(self, flag): pass
    def setmode(self, mode): pass

    def setup(self, pin, mode, initial=None):
        self.setup_pins[pin] = mode
        if initial is not None:
            self.levels[pin] = initial
            self.writes.append((pin, initial))

    def output(self, pin, value):
        self.levels[pin] = value
        self.writes.append((pin, value))

    def input(self, pin):
        return 0

    def cleanup(self, *args):
        self.cleaned = True

    def PWM(self, pin, hz):
        gpio = self

        class Pwm:
            def start(self, duty): gpio.duties.append((pin, duty))
            def ChangeDutyCycle(self, duty): gpio.duties.append((pin, duty))
            def stop(self): gpio.duties.append((pin, None))

        return Pwm()


class FakeSmbus:
    """MCP23017 at 0x20 accepts writes; MCP9808 at 0x18 answers as a 20 degC sensor."""

    instances = []

    def __init__(self, bus_number):
        self.writes = []
        FakeSmbus.instances.append(self)

    def write_byte_data(self, addr, reg, value): self.writes.append((addr, reg, value))
    def write_i2c_block_data(self, addr, reg, values): self.writes.append((addr, reg, tuple(values)))

    def read_word_data(self, addr, reg):
        assert addr == pins.MCP9808_ADDR
        word = {0x06: 0x0054, 0x05: int(20 * 16) & 0x0FFF}[reg]
        return ((word & 0xFF) << 8) | (word >> 8)       # SMBus returns the low byte first


@pytest.fixture
def machine_env(monkeypatch):
    gpio = FakeGpio()
    rpi = types.ModuleType("RPi")
    rpi.GPIO = gpio
    smbus = types.ModuleType("smbus2")
    smbus.SMBus = FakeSmbus
    FakeSmbus.instances = []
    for name, module in (("RPi", rpi), ("RPi.GPIO", gpio), ("smbus2", smbus)):
        monkeypatch.setitem(sys.modules, name, module)
    import hardware
    for name in ("gpio_devices", "arm"):        # import them afresh, bound to this test's fake GPIO
        monkeypatch.delitem(sys.modules, f"hardware.{name}", raising=False)
        monkeypatch.delattr(hardware, name, raising=False)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    return gpio


def all_pi_pins():
    return {p.number for p in pins.PINS if p.where == "PI" and p.owner != "display"}


def test_whole_drink_runs_every_part_in_order_on_its_own_pins(machine_env):
    gpio = machine_env
    import main

    sink = RecordingSink()
    machine = main.build_real(sink)
    machine.cup_sensor.distance_m = lambda: settings.CUP_TARGET_M      # a cup is at the boba station

    # nothing is switched on while building: every output pin starts off
    assert set(gpio.setup_pins) <= all_pi_pins() | {pins.WAKE_ECHO, pins.CUP_ECHO}
    assert all(level == 0 for pin, level in gpio.writes if pin in (pins.PUMP, pins.HEATER))
    writes_before = len(gpio.writes)

    card = CardTap(settings.TAP_DISTANCE_M, 1, 1.0)
    steps = build_default_steps(card, machine.boba, machine.turntable, machine.pump, machine.arm, sink)
    steps = steps[1:]       # skip the wait for a card tap (payment has its own tests)
    result = []
    worker = threading.Thread(target=lambda: result.append(DrinkSequence(steps, sink).run(Drink(1, "Drink 2"))))
    worker.start()
    worker.join(timeout=60)
    assert result == [True]

    kinds = [args[0].kind for name, args in sink.events if name == "step_started"]
    assert kinds == [StepKind.POUR, StepKind.TURN, StepKind.ADD_BOBA,
                     StepKind.MOVE_TO_STAND, StepKind.SERVE]
    assert sink.events[-1][0] == "drink_ready"

    touched = {}
    for pin, level in gpio.writes[writes_before:]:
        touched.setdefault(pin, set()).add(level)
    # each part moved on exactly its own pins
    assert touched[pins.PUMP] == {0, 1}                                        # on, then off
    assert set(pins.STEPPER_PINS) <= set(touched)                              # turntable
    assert set(pins.BOBA_PINS) <= set(touched)                                 # boba dispenser
    assert {pin for pin, duty in gpio.duties} == {pins.ARM_SERVO}              # claw servo
    assert [d for p, d in gpio.duties if d is not None][-1] == 2.5 + 25 / 18   # jaws left open
    assert machine.turntable.last_steps <= settings.TURN_MAX_STEPS
    mcp_writes = [w for bus in FakeSmbus.instances for w in bus.writes if w[0] == pins.MCP23017_ADDR]
    assert len(mcp_writes) > 100                                               # the arm moved
    # and nothing else was driven: no pin outside the layout, no stray heater/LED action
    assert set(touched) <= set(pins.STEPPER_PINS) | set(pins.BOBA_PINS) | {pins.PUMP}
    machine.cleanup()
    assert gpio.cleaned


def test_temperature_loop_reads_the_sensor_and_drives_heater_and_led(machine_env):
    gpio = machine_env
    import main

    sink = RecordingSink()
    machine = main.build_real(sink)
    thread = main.build_temperature_thread(machine, sink)
    thread.start()
    deadline = time.monotonic() + 5
    while not any(name == "temperature_changed" for name, _ in sink.events) and time.monotonic() < deadline:
        threading.Event().wait(0.01)
    thread.stop()
    thread.join(timeout=3)
    reading = [args[0] for name, args in sink.events if name == "temperature_changed"][0]
    assert reading.temp_f == pytest.approx(68.0)           # 20 degC
    assert reading.band.value == "yellow" and reading.heater_on is True
    assert gpio.levels[pins.HEATER] == 1                   # 68 F is below serving temperature: heating
    assert gpio.levels[pins.TEMP_LED] == 0                 # and below room temperature (73.4 F): LED off
    machine.cleanup()
    assert gpio.levels[pins.HEATER] == 0 and gpio.levels[pins.TEMP_LED] == 0


def test_main_web_builds_the_same_machine_when_every_part_is_real(machine_env):
    import main
    import main_web

    machine = main_web.build_mixed(RecordingSink(), set(main_web.PARTS))
    assert type(machine.turntable) is type(main.build_real(RecordingSink()).turntable)


def test_a_partly_real_machine_touches_only_its_own_pins(machine_env):
    gpio = machine_env
    import main_web

    machine = main_web.build_mixed(RecordingSink(), {"pump"})
    assert set(gpio.setup_pins) == {pins.PUMP}
    machine.cleanup()
