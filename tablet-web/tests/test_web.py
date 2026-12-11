"""The tablet display: WebBridge (same screen rules as gui/window.py) and the web server."""
import http.client
import json
import threading
import time
from dataclasses import asdict

import pytest

from control.drink_sequence import DrinkSequence, build_default_steps
from control.payment import CardTap
from gui.menu import MENU
from hardware.sim import SimRange
from interfaces import Drink, StepEvent, StepKind
from web.make_art import ART_DIR, is_current
from web.server import TabletServer
from web.web_bridge import WebBridge


def at_menu(bridge):
    bridge.presence_changed(True)
    bridge.go_on()


def step(kind, number=1, total=4):
    return StepEvent(kind, kind.value, number, total)


# WebBridge
def test_flow_sleep_welcome_menu_pay_making_ready():
    bridge = WebBridge(ready_seconds=0.05)
    assert bridge.snapshot()["screen"] == "sleep"
    assert bridge.go_on() is False                       # Continue only on the welcome screen
    bridge.presence_changed(True)
    assert bridge.snapshot()["screen"] == "welcome"
    assert bridge.go_on() is True
    assert bridge.snapshot()["screen"] == "menu"

    submitted = []
    assert bridge.order(Drink(2, "x"), lambda d: submitted.append(d) or True) is True
    assert submitted == [Drink(2, "x")]
    assert bridge.snapshot()["screen"] == "pay"
    bridge.step_started(step(StepKind.PAYMENT, 0))
    assert bridge.snapshot()["screen"] == "pay"
    bridge.step_started(step(StepKind.POUR, 1))
    state = bridge.snapshot()
    assert state["screen"] == "making" and state["drink"] == 2
    assert state["step"] == {"kind": "pour", "label": "pour", "number": 1, "total": 4}
    bridge.drink_ready()
    assert bridge.snapshot()["screen"] == "ready"
    time.sleep(0.2)
    assert bridge.snapshot()["screen"] == "welcome"      # next customer starts at welcome
    bridge.close()


def test_order_only_from_menu():
    bridge = WebBridge()
    bridge.presence_changed(True)                         # welcome, not menu
    assert bridge.order(Drink(0, "x"), lambda d: True) is False
    bridge.go_on()
    assert bridge.order(Drink(0, "x"), lambda d: False) is False   # machine refused
    assert bridge.snapshot()["busy"] is False


def test_cancel_goes_back_to_menu():
    bridge = WebBridge()
    at_menu(bridge)
    bridge.order(Drink(1, "x"), lambda d: True)
    cancels = []
    assert bridge.cancel(lambda: cancels.append(1)) is True
    assert cancels == [1]
    bridge.drink_cancelled()                              # what the sequence thread reports
    assert bridge.snapshot()["screen"] == "menu"
    assert bridge.cancel(lambda: cancels.append(1)) is False   # nothing to cancel now


def test_failure_shows_error_until_reset():
    bridge = WebBridge()
    at_menu(bridge)
    bridge.order(Drink(0, "x"), lambda d: True)
    bridge.drink_failed("Something went wrong - please call staff")
    state = bridge.snapshot()
    assert state["screen"] == "error" and state["busy"] is False
    bridge.reset()
    assert bridge.snapshot()["screen"] == "menu"


def test_walking_away_resets_welcome():
    now = [100.0]
    bridge = WebBridge(touch_awake_s=60, clock=lambda: now[0])
    bridge.touch()
    assert bridge.snapshot()["screen"] == "welcome"
    bridge.go_on()
    now[0] += 61
    assert bridge.snapshot()["screen"] == "sleep"
    bridge.touch()
    assert bridge.snapshot()["screen"] == "welcome"
    bridge.close()


def test_messages_are_json_and_snapshot_comes_first():
    bridge = WebBridge()
    bridge.presence_changed(True)
    q = bridge.subscribe()
    bridge.step_started(step(StepKind.TURN, 2))
    first, second = json.loads(q.get_nowait()), json.loads(q.get_nowait())
    assert first["event"] == "snapshot" and first["state"]["awake"] is True
    assert second["event"] == "step_started" and second["args"]["kind"] == "turn"
    bridge.close()
    assert q.get_nowait() is None


# server
@pytest.fixture
def served():
    bridge = WebBridge(sim=True)
    submitted, cancels = [], []
    sim = SimRange()
    server = TabletServer(("127.0.0.1", 0), bridge, lambda d: submitted.append(d) or True,
                          lambda: cancels.append(1), sim=sim)
    server.start()
    yield server, bridge, submitted, cancels, sim
    server.stop()


def request(server, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    conn.request(method, path, body=None if body is None else json.dumps(body),
                 headers={"Content-Type": "application/json"})
    response = conn.getresponse()
    data = response.read()
    conn.close()
    return response.status, data


def test_menu_json_matches_gui_menu(served):
    status, data = request(served[0], "GET", "/menu.json")
    assert status == 200 and json.loads(data) == [asdict(t) for t in MENU]


def test_taps_drive_the_flow(served):
    server, bridge, submitted, cancels, _ = served
    bridge.presence_changed(True)
    assert json.loads(request(server, "POST", "/continue")[1]) == {"ok": True}
    status, data = request(server, "POST", "/order", {"index": 1})
    assert status == 200 and json.loads(data) == {"accepted": True}
    assert submitted == [Drink(1, MENU[1].name)]
    assert json.loads(request(server, "POST", "/order", {"index": 1})[1]) == {"accepted": False}
    assert request(server, "POST", "/order", {"index": 9})[0] == 400
    assert json.loads(request(server, "POST", "/cancel")[1]) == {"ok": True} and cancels == [1]


def test_page_files_fonts_and_sim(served):
    server, _, _, _, sim = served
    status, data = request(server, "GET", "/")
    assert status == 200 and b"<canvas" in data
    assert request(server, "GET", "/static/app.js")[0] == 200
    assert request(server, "GET", "/gui/fonts/BeVietnamPro-Bold.ttf")[0] == 200
    assert request(server, "GET", "/gui/cup.png")[0] == 200
    assert request(server, "GET", "/static/../server.py")[0] == 404
    assert request(server, "GET", "/gui/../menu.py")[0] == 404
    request(server, "POST", "/sim/presence", {"close": True})
    assert sim.distance_m() == 0.3
    request(server, "POST", "/sim/tap")
    assert sim.distance_m() == 0.03


def test_committed_art_matches_menu():
    """If this fails, the menu changed: run `python3 -m web.make_art` (main_web.py also does it)."""
    assert is_current(MENU)
    for i in range(len(MENU)):
        assert (ART_DIR / f"lantern{i}_lit.png").is_file()


def test_events_first_message_is_snapshot(served):
    server, bridge = served[0], served[1]
    bridge.presence_changed(True)
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    conn.request("GET", "/events")
    response = conn.getresponse()
    assert response.getheader("Content-Type").startswith("text/event-stream")
    line = b""
    while not line.startswith(b"data: "):
        line = response.fp.readline()
    message = json.loads(line[len(b"data: "):])
    assert message["event"] == "snapshot" and message["state"]["screen"] == "welcome"
    conn.close()


def test_main_web_sim_makes_a_drink_end_to_end(monkeypatch):
    """The whole sim machine behind the bridge: order, tap a card, drink ready."""
    import main_web
    from main import build_sim
    monkeypatch.setattr(main_web.settings, "PAY_TIMEOUT_S", 5.0)
    bridge = WebBridge(sim=True, ready_seconds=60)
    machine = build_sim(bridge, delay_s=0)
    card, sequence_thread, threads = main_web.build_threads(machine, bridge)
    for thread in threads:
        thread.start()
    try:
        machine.wake_sensor.toggle_person()
        deadline = time.monotonic() + 3
        while bridge.screen().value != "welcome" and time.monotonic() < deadline:
            time.sleep(0.02)
        bridge.go_on()
        assert bridge.order(Drink(0, MENU[0].name), sequence_thread.submit)
        machine.wake_sensor.tap()
        deadline = time.monotonic() + 5
        while bridge.screen().value != "ready" and time.monotonic() < deadline:
            time.sleep(0.02)
        assert bridge.screen().value == "ready"
        assert machine.pump.moves == 1
    finally:
        main_web.stop_threads(card, threads)
        bridge.close()


# building the machine up one real part at a time
def test_parse_real():
    from main_web import PARTS, parse_real
    assert parse_real("range, boba") == {"range", "boba"}
    assert parse_real("pump1") == {"pump"} and parse_real("pumps") == {"pump"}   # older names
    assert parse_real("all") == set(PARTS)
    assert parse_real("none") == set() and parse_real("") == set()
    with pytest.raises(ValueError):
        parse_real("range,heater")


@pytest.fixture
def fake_pi(monkeypatch):
    """Fake RPi.GPIO and smbus2, recording pin levels and MCP23017 writes."""
    import sys
    import types

    levels, writes = {}, []

    class Pwm:
        def __init__(self, pin, freq):
            pass

        def start(self, duty):
            pass

        def ChangeDutyCycle(self, duty):
            pass

        def stop(self):
            pass

    gpio = types.SimpleNamespace(BCM="BCM", OUT="OUT", IN="IN", HIGH=1, LOW=0, PWM=Pwm)
    gpio.setwarnings = lambda flag: None
    gpio.setmode = lambda mode: None
    gpio.cleanup = lambda *a: levels.setdefault("cleaned", True)
    gpio.setup = lambda pin, mode, initial=None: levels.__setitem__(pin, initial)
    gpio.output = lambda pin, value: levels.__setitem__(pin, value)
    gpio.input = lambda pin: 0
    rpi = types.ModuleType("RPi")
    rpi.GPIO = gpio
    smbus2 = types.ModuleType("smbus2")

    class Bus:
        def __init__(self, n):
            pass

        def write_byte_data(self, addr, reg, value):
            writes.append((reg, value))

        def read_word_data(self, addr, reg):
            # MCP9808: manufacturer ID 0x0054, temperature 0x01A8 = 26.5 C (bytes swapped on SMBus)
            return {0x06: 0x5400, 0x05: 0xA801}[reg]

    smbus2.SMBus = Bus
    monkeypatch.setitem(sys.modules, "RPi", rpi)
    monkeypatch.setitem(sys.modules, "RPi.GPIO", gpio)
    monkeypatch.setitem(sys.modules, "smbus2", smbus2)
    from hardware import gpio_devices          # may already be imported with another fake
    monkeypatch.setattr(gpio_devices, "GPIO", gpio)
    return levels, writes


def test_mixed_machine_runs_a_drink_with_some_real_parts(fake_pi, monkeypatch):
    import main_web
    from hardware.sim import RecordingSink
    levels, writes = fake_pi
    monkeypatch.setattr(main_web.settings, "BOBA_RPM", 1e6)   # no waiting between steps
    monkeypatch.setattr(main_web.settings, "PUMP_SECONDS", 0.0)
    sink = RecordingSink()
    machine = main_web.build_mixed(sink, main_web.parse_real("boba,turntable,pump"))
    kind = lambda part: type(part).__name__   # noqa: E731 (another test may re-import the modules)
    assert (kind(machine.boba), kind(machine.turntable), kind(machine.pump)) == ("Stepper", "Stepper", "Pump")
    assert kind(machine.pump.output) == "OutputPin"
    assert (kind(machine.wake_sensor), kind(machine.arm)) == ("SimRange", "SimMover")

    card, _, _ = main_web.build_threads(machine, sink)
    steps = build_default_steps(card, machine.boba, machine.turntable, machine.pump, machine.arm, sink)[1:]
    assert DrinkSequence(steps, sink).run(Drink(1, MENU[1].name)) is True
    assert writes == []                                  # no MCP23017 needed
    assert levels[7] == 0                                # pump ran and is off again
    machine.cleanup()
    assert levels.get("cleaned") is True
    assert [levels[p] for p in (23, 27, 22, 26)] == [0, 0, 0, 0]   # turntable released
    assert [levels[p] for p in (20, 21, 24, 25)] == [0, 0, 0, 0]   # boba dispenser released


def test_mixed_with_real_range_only(fake_pi):
    import main_web
    from hardware.sim import RecordingSink
    machine = main_web.build_mixed(RecordingSink(), {"range"})
    assert type(machine.wake_sensor).__name__ == "DistanceSensor"
    assert machine.card_sensor is machine.wake_sensor
    assert machine.wake_sensor.distance_m() is None      # fake echo never comes back
    machine.cleanup()


def test_mixed_with_real_temperature_loop(fake_pi):
    import main_web
    from hardware.sim import RecordingSink
    from interfaces import Band
    levels, _ = fake_pi
    machine = main_web.build_mixed(RecordingSink(), {"temp"})
    assert type(machine.thermometer).__name__ == "Mcp9808Sensor"
    assert machine.thermometer.read_f() == pytest.approx(79.7)       # 26.5 C
    assert levels[18] == 0                                         # heater starts off
    machine.heater.on()
    assert levels[18] == 1
    machine.light.on()
    assert levels[16] == 1                                         # red LED on GPIO 16
    machine.cleanup()
    assert levels[18] == 0                                         # cleanup turns it off


def test_bridge_shows_temperature_and_only_publishes_changes():
    from interfaces import Band, TemperatureReading
    bridge = WebBridge()
    q = bridge.subscribe()
    q.get_nowait()                                                 # snapshot
    reading = TemperatureReading(72.04, Band.YELLOW, 7, True)
    bridge.temperature_changed(reading)
    bridge.temperature_changed(reading)                            # same again: no message
    assert bridge.snapshot()["temperature"] == {"temp_f": 72.0, "band": "yellow", "minutes_left": 7,
                                                "heater_on": True}
    assert json.loads(q.get_nowait())["event"] == "temperature_changed"
    assert q.empty()
    bridge.close()


def test_real_pump_needs_no_extender(fake_pi, monkeypatch):
    """The pump on GPIO 7: no MCP23017 is touched, and running it switches GPIO 7 on and off."""
    import main_web
    import pins
    from hardware.sim import RecordingSink
    levels, writes = fake_pi
    monkeypatch.setattr(main_web.settings, "PUMP_SECONDS", 0.0)
    gpio = __import__("sys").modules["RPi.GPIO"]
    seen = []
    real_output = gpio.output
    monkeypatch.setattr(gpio, "output", lambda pin, value: (seen.append((pin, value)), real_output(pin, value)))
    sink = RecordingSink()
    machine = main_web.build_mixed(sink, {"pump"})
    assert pins.PUMP == 7 and writes == []
    assert machine.pump.move() is True
    assert (7, 1) in seen and levels[7] == 0
    machine.cleanup()


def test_every_lantern_pours_the_one_pump():
    """Ordering drink 3 on the tablet runs the same pump as drink 1."""
    import main_web
    from main import build_sim
    bridge = WebBridge(sim=True)
    machine = build_sim(bridge, delay_s=0)
    _, sequence_thread, _ = main_web.build_threads(machine, bridge)
    pour = next(s for s in sequence_thread.sequence.steps if s.kind.value == "pour")
    pour.run(Drink(0, MENU[0].name))
    pour.run(Drink(2, MENU[2].name))
    assert machine.pump.moves == 2
    bridge.close()


def test_real_cup_sensor_is_on_gpio_4_and_17(fake_pi):
    import main_web
    from hardware.sim import RecordingSink
    machine = main_web.build_mixed(RecordingSink(), {"cup"})
    assert type(machine.cup_sensor).__name__ == "DistanceSensor"
    assert (machine.cup_sensor.trig, machine.cup_sensor.echo) == (4, 17)
    machine.cleanup()


def test_real_turntable_with_cup_sensor_is_guided(fake_pi):
    import main_web
    from hardware.sim import RecordingSink
    machine = main_web.build_mixed(RecordingSink(), {"cup", "turntable"})
    assert type(machine.turntable).__name__ == "GuidedTurn"
    assert type(machine.turntable.sensor).__name__ == "DistanceSensor"
    machine.cleanup()
    plain = main_web.build_mixed(RecordingSink(), {"turntable"})
    assert type(plain.turntable).__name__ == "Stepper"                 # no cup sensor: fixed 50 steps
    plain.cleanup()
