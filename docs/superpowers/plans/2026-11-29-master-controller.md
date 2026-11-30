# Tea Shop Master Controller Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One multithreaded program (`src/master/main.py`) that runs the whole boba machine from the PySide6 touchscreen: wake on presence, temperature-gated ordering, and the turntable → pour → boba/sugar → stir → serve sequence.

**Architecture:** Plain-Python hardware classes behind small interfaces. Pure-logic classes (`TemperatureMonitor`, `PresenceTracker`, `DrinkSequence`, `choose_screen`) carry all decisions and are unit-tested with fakes. Three `threading.Thread`s (presence, temperature, sequence) report through an `EventSink`. `QtBridge` implements it with Qt signals, so only the GUI thread touches widgets. `main.py` is the only place real or simulated devices are built.

**Tech Stack:** Python 3.10+, PySide6, RPi.GPIO, smbus2, pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-master-controller-design.md`

## Global Constraints

- Python 3.10+. Dependencies: PySide6, RPi.GPIO, smbus2, pytest only. **No gpiozero** in new code.
- `RPi.GPIO` (BCM mode) for every Pi-native pin. MCP23017 (0x20) and MCP9808 (0x18) through `smbus2` on bus 1.
- Every movement function/`Step.run` **returns `True` when finished**.
- Only `src/master/hardware/*` (except `sim.py`, `placeholders.py`) may import `RPi.GPIO` or `smbus2`. Tests and `--sim` must run on Windows/Linux with no Pi.
- Temperatures in °F: red < 50, yellow 50 to < 90, green ≥ 90. Heater ON when T < 90, OFF when T ≥ 100, unchanged in between.
- Presence: distance < 1.0 m for 5 readings in a row, 60 ms apart. Sleep after 60 s with nobody, never while a drink is in progress.
- Turntable quarter turn = 50 full steps, 200 steps/rev, 30 rpm, coils released after each turn.
- `HEATER_ACTIVE_HIGH = True` (David to confirm; one constant in `pins.py`).
- Do not modify anything in `src/` outside `src/master/`.
- Keep code simple (class-project code): no retries or speculative edge-case handling beyond what this plan lists.

## Review Focus

1. **Temperature leaves green while the menu is up** → screen switches to the wait screen; a drink already being made finishes. (Task 6 `test_choose_screen_*`)
2. **BREW tapped twice quickly** → only one drink is made. (Task 4 `test_submit_rejects_second_order_while_busy`)
3. **Missed ultrasonic echo** (no reply in 30 ms) → counts as "not close", resets the streak, never hangs. (Task 3 `test_none_reading_resets_streak`, Task 5 driver timeout)
4. **Customer walks away mid-drink** → screen does not sleep until the drink is done and 60 s have passed with nobody there. (Task 3 `test_no_sleep_while_busy`)
5. **Temperature flat/falling, or < 60 s of data** → wait screen shows "heating…" with no number, no division by zero. (Task 2 `test_estimate_none_*`)

---

## File structure

```
src/master/
  pytest.ini                 # [pytest] pythonpath = .   testpaths = tests
  pins.py                    # Task 1
  interfaces.py              # Task 1: Protocols + Drink, Band, TemperatureReading
  control/__init__.py
  control/temperature_monitor.py   # Task 2
  control/presence_tracker.py      # Task 3
  control/drink_sequence.py        # Task 4: Steps, DrinkSequence
  control/threads.py               # Task 4 (SequenceThread), Task 3 (PresenceThread), Task 2 (TemperatureThread)
  hardware/__init__.py
  hardware/sim.py            # Task 1: fakes
  hardware/placeholders.py   # Task 4
  hardware/i2c_bus.py        # Task 5
  hardware/mcp23017.py       # Task 5
  hardware/temperature_sensor.py  # Task 5
  hardware/gpio_devices.py   # Task 5: Heater, RgbLight, Stepper, Shaker, DistanceSensor
  gui/__init__.py
  gui/screens.py             # Task 6: Screen enum + choose_screen
  gui/qt_bridge.py           # Task 6
  gui/boba_gui.py            # Task 6 (from project's boba_gui.py)
  main.py                    # Task 7
  tests/...
```

Run all tests from `src/master`: `python -m pytest -q`.

---

### Task 1: Pin map, interfaces, fakes

**Files:**
- Create: `src/master/pytest.ini`, `src/master/pins.py`, `src/master/interfaces.py`, `src/master/hardware/__init__.py`, `src/master/hardware/sim.py`, `src/master/control/__init__.py`, `src/master/gui/__init__.py`
- Test: `src/master/tests/test_pins.py`

**Interfaces:**
- Produces (`pins.py`):
  - `@dataclass(frozen=True) class Pin: name: str; owner: str; purpose: str; where: str  # "PI" or "MCP"; number: int  # BCM, or 0-15 for MCP (GPA0=0..GPB7=15)`
  - `PINS: list[Pin]` and module constants used by drivers: `STEPPER_PINS = (23, 27, 22, 17)` (AIN1, AIN2, BIN1, BIN2), `WAKE_TRIG = 25`, `WAKE_ECHO = 24`, `HEATER = 18`, `HEATER_ACTIVE_HIGH = True`, `SHAKER_SERVO = 13`, `RGB = (16, 20, 21)`, `MCP_POUR = 0`, `MCP_BOBA = 1`, `MCP_ARM = 2`, `MCP23017_ADDR = 0x20`, `MCP9808_ADDR = 0x18`. Spares PI 5, 6, 12 listed in `PINS` with owner `"spare"`.
  - `find_duplicates(pins: list[Pin]) -> list[tuple[str, int]]`: `(where, number)` pairs used more than once.
  - `if __name__ == "__main__"`: print a table (name, owner, purpose, location like `PI 18` / `MCP GPA0`), print duplicates or "No duplicate pins", then probe I2C 0x20 and 0x18 with `smbus2.SMBus(1).read_byte(addr)` and print found/NOT FOUND for each (import smbus2 inside `main()`; on ImportError print "smbus2 not available, skipping I2C check"). It changes no outputs.
- Produces (`interfaces.py`):
  - `@dataclass(frozen=True) class Drink: index: int; name: str`
  - `class Band(Enum): RED, YELLOW, GREEN`
  - `@dataclass(frozen=True) class TemperatureReading: temp_f: float; band: Band; minutes_left: int | None; heater_on: bool` and property `orders_open -> bool` (band is GREEN)
  - Protocols: `Switch.on()/off()`; `StatusLight.show(band: Band)`; `TemperatureSensor.read_f() -> float`; `PresenceSensor.is_close() -> bool` (one raw reading); `Rotator.rotate_quarter() -> bool`; `Mover.move() -> bool`; `Step: name: str; run(drink: Drink) -> bool`; `EventSink: presence_changed(awake: bool); temperature_changed(reading: TemperatureReading); step_started(name: str); drink_ready(); error(message: str)`.
- Produces (`hardware/sim.py`): `SimSwitch` (`.is_on: bool`), `SimLight` (`.band`), `SimTemperatureSensor(heater: SimSwitch, start_f=60.0)` (+0.5 °F per read when heater on, −0.1 when off), `SimPresence` (`.close: bool`, settable), `SimRotator(delay_s=0.3)` (`.turns: int`), `SimMover(delay_s=0.5)` (`.moves: int`), `RecordingSink` (records every EventSink call as `(method_name, args)` in `.events`).

- [ ] **Step 1: Write tests** in `tests/test_pins.py`:
  - `test_no_duplicate_pins`: `assert find_duplicates(PINS) == []`
  - `test_find_duplicates_detects_clash`: two `Pin`s both `("PI", 18)` → `[("PI", 18)]`
  - `test_timing_and_pwm_pins_are_on_pi`: every pin whose owner is in `{"stepper","wake sensor","heater","shaker","rgb"}` has `where == "PI"`
- [ ] **Step 2: Run** `python -m pytest tests/test_pins.py -q` → FAIL (module missing)
- [ ] **Step 3: Implement** `pins.py`, `interfaces.py`, `hardware/sim.py`, `pytest.ini`, empty `__init__.py`s.
- [ ] **Step 4: Run** `python -m pytest -q` → PASS; `python pins.py` prints the table, "No duplicate pins", and the I2C lines.
- [ ] **Step 5: Commit** `git add src/master && git commit -m "feat(master): pin map, interfaces, sim devices"`

---

### Task 2: Temperature monitor + thread

**Files:**
- Create: `src/master/control/temperature_monitor.py`, `src/master/control/threads.py` (TemperatureThread part)
- Test: `src/master/tests/test_temperature_monitor.py`, `src/master/tests/test_threads.py`

**Interfaces:**
- Consumes: `Switch`, `StatusLight`, `TemperatureSensor`, `EventSink`, `Band`, `TemperatureReading` (Task 1).
- Produces:
  - `TemperatureMonitor(heater: Switch, light: StatusLight, cold_f=50.0, serve_f=90.0, off_f=100.0, window_s=60.0)`; `update(temp_f: float, now_s: float) -> TemperatureReading`. It sets the heater and light every call.
  - `TemperatureThread(sensors: list[TemperatureSensor], monitor: TemperatureMonitor, sink: EventSink, heater: Switch, period_s=1.0)`; it is a `threading.Thread(daemon=True)` with `stop()`. Each tick: average `read_f()` of all sensors → `monitor.update(avg, time.monotonic())` → `sink.temperature_changed(reading)`. On any exception from a sensor: `heater.off()`, `sink.error("Temperature sensor failed - please call staff")`, thread exits.

Estimate algorithm (not determined by tests alone): keep `(now_s, temp_f)` samples in a deque, dropping those older than `window_s`. If `temp_f >= serve_f` → `None`. If the oldest kept sample is less than `window_s` old (allow 1 s slack) → `None`. `rate = (temp_now − temp_oldest) / ((now − t_oldest) / 60)` °F/min; if `rate <= 0` → `None`; else `math.ceil((serve_f − temp_now) / rate)`.

- [ ] **Step 1: Write tests** (`SimSwitch`/`SimLight` as heater/light):
  - `test_bands`: 49.9→RED, 50.0→YELLOW, 89.9→YELLOW, 90.0→GREEN, 100.0→GREEN, 120→GREEN; `light.band` matches each time.
  - `test_heater_hysteresis`: 80→on; 95→still on; 100→off; 95→still off; 89.9→on.
  - `test_orders_open_only_green`: `update(89.9).orders_open is False`, `update(90).orders_open is True`.
  - `test_estimate_after_full_window`: updates at t=0 (70 °F) and t=60 (72 °F), then reading at t=60 has `minutes_left == 9` (18 °F / 2 °F/min).
  - `test_estimate_none_before_window`: t=0 70, t=30 71 → `None`.
  - `test_estimate_none_when_falling`: t=0 72, t=60 70 → `None`.
  - `test_estimate_none_when_green`: t=0 85, t=60 91 → `None`.
  - in `test_threads.py`: `test_temperature_thread_publishes_and_stops`: SimTemperatureSensor + RecordingSink, `period_s=0.01`, start, sleep 0.1, stop/join → at least one `temperature_changed` event.
  - `test_temperature_thread_sensor_failure_turns_heater_off`: sensor whose `read_f` raises; heater on before → after join heater off and an `error` event recorded.
- [ ] **Step 2: Run** `python -m pytest tests/test_temperature_monitor.py tests/test_threads.py -q` → FAIL
- [ ] **Step 3: Implement** both classes.
- [ ] **Step 4: Run** same command → PASS
- [ ] **Step 5: Commit** `git commit -am "feat(master): temperature bands, hysteresis, estimate, thread"` (git add new files first)

---

### Task 3: Presence tracker + thread

**Files:**
- Create: `src/master/control/presence_tracker.py`; Modify: `src/master/control/threads.py` (add PresenceThread)
- Test: `src/master/tests/test_presence_tracker.py`

**Interfaces:**
- Consumes: `PresenceSensor`, `EventSink`.
- Produces:
  - `PresenceTracker(needed=5, sleep_after_s=60.0)`; `update(close: bool, now_s: float, busy: bool) -> bool | None`: returns `True` when it becomes awake (5th close reading in a row), `False` when it goes to sleep (awake, not busy, and last close reading was ≥ 60 s ago, or no close reading since waking), `None` when nothing changed. Starts asleep. `awake` property.
  - `PresenceThread(sensor: PresenceSensor, tracker: PresenceTracker, sink: EventSink, is_busy: Callable[[], bool], period_s=0.06)`; daemon thread with `stop()`; calls `sink.presence_changed(x)` whenever `update` returns non-None.

- [ ] **Step 1: Write tests:**
  - `test_wakes_after_five_close_readings`: four `True` → all `None`; fifth → `True`.
  - `test_none_reading_resets_streak`: T,T,T,T,F,T → no wake (driver maps a missed echo to `False`).
  - `test_sleeps_after_60s_without_presence`: wake at t=0.3; `update(False, 60.2, busy=False)` → `None`; `update(False, 60.4, busy=False)` → `False`.
  - `test_no_sleep_while_busy`: wake, then `update(False, 200, busy=True)` → `None`; `update(False, 201, busy=False)` → `False`.
  - `test_presence_thread_reports_wake`: SimPresence(close=True), RecordingSink, period 0.001 → `("presence_changed", (True,))` recorded.
- [ ] **Step 2: Run** `python -m pytest tests/test_presence_tracker.py -q` → FAIL
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `"feat(master): presence tracker and thread"`

---

### Task 4: Drink sequence, steps, placeholders, sequence thread

**Files:**
- Create: `src/master/control/drink_sequence.py`, `src/master/hardware/placeholders.py`; Modify: `src/master/control/threads.py` (add SequenceThread)
- Test: `src/master/tests/test_drink_sequence.py`

**Interfaces:**
- Consumes: `Rotator`, `Mover`, `Switch`, `Step`, `EventSink`, `Drink`.
- Produces:
  - Steps (each has `name` and `run(drink) -> bool`, returns `True`): `RotateStep(rotator, name="Turning")`, `PourStep(pour: Mover)` name `"Pouring tea"`, `DispenseStep(boba: Mover, shaker: Mover)` name `"Adding boba and sugar"` (boba then shaker), `StirStep(arm: Mover)` name `"Stirring"`, `ServeStep(sink)` name `"Serving"` (calls `sink.drink_ready()`).
  - `build_default_steps(turntable, pour, boba, shaker, arm, sink) -> list[Step]` in the spec §4.3 order (R, Pour, R, Dispense, R, Stir, R, Serve).
  - `DrinkSequence(steps: list[Step], sink: EventSink)`; `run(drink) -> bool`: for each step `sink.step_started(step.name)`, then `step.run(drink)`; if a step returns anything but `True` raise `RuntimeError(f"{step.name} did not finish")`. Returns `True`.
  - `PlaceholderMover(name: str, seconds: float, output: Switch | None = None)`; `move() -> bool`: output on, sleep, output off, return `True`.
  - `SequenceThread(sequence: DrinkSequence, sink: EventSink, safe_stop: Callable[[], None])`; daemon thread with a `queue.Queue(maxsize=1)`; `submit(drink) -> bool` (False if busy or queue full); `busy` property (True from submit until run ends); `stop()`. On exception: `safe_stop()`, then `sink.error("Something went wrong - please call staff")`, `busy` back to False.

- [ ] **Step 1: Write tests** (SimRotator/SimMover with `delay_s=0`):
  - `test_default_steps_order`: names == `["Turning","Pouring tea","Turning","Adding boba and sugar","Turning","Stirring","Turning","Serving"]`.
  - `test_every_step_returns_true`: each step's `run(Drink(0,"Drink 1")) is True`.
  - `test_sequence_runs_four_quarter_turns_and_reports_ready`: after `run`, `rotator.turns == 4`, last event `("drink_ready", ())`, eight `step_started` events.
  - `test_step_returning_false_raises`: fake step returning False → `RuntimeError`.
  - `test_placeholder_switches_output`: SimSwitch output is on during move (check from a fake sleep or via `seconds=0` and recorded on/off calls) and off afterwards; returns True.
  - `test_submit_rejects_second_order_while_busy`: sequence with a slow mover (0.2 s); `submit` → True, immediate second `submit` → False.
  - `test_failure_calls_safe_stop_and_reports_error`: step raises → `safe_stop` called once, `error` event recorded, `busy` False afterwards.
- [ ] **Step 2: Run** `python -m pytest tests/test_drink_sequence.py -q` → FAIL
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `"feat(master): drink sequence, steps, placeholders, sequence thread"`

---

### Task 5: Real hardware drivers

**Files:**
- Create: `src/master/hardware/i2c_bus.py`, `mcp23017.py`, `temperature_sensor.py`, `gpio_devices.py`
- Test: `src/master/tests/test_i2c_devices.py` (fake bus only; GPIO devices are verified on the Pi in Task 8)

**Interfaces:**
- Consumes: `pins.py` constants; Protocols from Task 1.
- Produces:
  - `I2cBus(bus=None)`: wraps `smbus2.SMBus(1)` (created only if `bus is None`; import smbus2 inside `__init__`) with a `threading.Lock`; methods `read_word(addr, reg) -> int`, `write_byte(addr, reg, value)`; every call holds the lock.
  - `Mcp23017(bus: I2cBus, addr=0x20)`: init writes IODIRA(0x00)=0x00, IODIRB(0x01)=0x00, OLATA(0x14)=0x00, OLATB(0x15)=0x00. `set(pin: int, value: bool)` updates a cached 16-bit latch and writes OLATA (pins 0-7) or OLATB (8-15). `all_off()`. `output(pin) -> McpOutput` where `McpOutput` implements `Switch`.
  - `Mcp9808Sensor(bus: I2cBus, addr=0x18)`: `read_f() -> float` from register 0x05: swap bytes, `c = (raw & 0x0FFF) / 16`, if `raw & 0x1000`: `c -= 256`; return `c * 9 / 5 + 32`. Init checks register 0x06 == 0x0054 (swapped) else raises `RuntimeError`.
  - `gpio_devices.py` (imports `RPi.GPIO as GPIO`, `GPIO.setmode(GPIO.BCM)` once in a `setup()` function called by `main`):
    - `Heater(pin=HEATER, active_high=HEATER_ACTIVE_HIGH)`: Switch; plain output, starts off.
    - `RgbLight(pins=RGB, freq=100)`: StatusLight; software PWM like `src/temperature/rgb.py`; RED=(255,0,0), YELLOW=(255,255,0), GREEN=(0,255,0); `off()`.
    - `Stepper(pins=STEPPER_PINS, steps=50, rpm=30, steps_per_rev=200)`: Rotator; same 4-row full-step table as `stepper_rotate.py`, delay `60/(steps_per_rev*rpm)`, keeps its phase between calls, releases coils after each turn; `release()`. `rotate_quarter()` returns `True`.
    - `Shaker(pin=SHAKER_SERVO)`: Mover; 50 Hz PWM: 7.5 % → sleep 1 → 12.0 % → sleep 2 → 7.5 % → sleep 1 → duty 0; returns `True`.
    - `DistanceSensor(trig=WAKE_TRIG, echo=WAKE_ECHO, limit_m=1.0, timeout_s=0.03)`: PresenceSensor; like `card_reader.HCSR04` (30 ms echo timeout); `is_close()` returns `False` on timeout.
    - `cleanup()`: `GPIO.cleanup()`.

- [ ] **Step 1: Write tests** with a `FakeSmbus` (dict of `(addr, reg) -> word`, list of writes) passed as `I2cBus(bus=fake)`:
  - `test_mcp23017_init_sets_all_outputs_low`: writes include `(0x20,0x00,0x00)`, `(0x20,0x01,0x00)`, `(0x20,0x14,0x00)`, `(0x20,0x15,0x00)`.
  - `test_mcp23017_set_pin_writes_latch`: `set(1, True)` → last write `(0x20, 0x14, 0b10)`; `set(9, True)` → `(0x20, 0x15, 0b10)`; `all_off()` writes 0 to both.
  - `test_mcp9808_converts_to_fahrenheit`: register 0x05 word for 25.0 °C (device bytes `0x01 0x90`, so smbus word `0x9001`) → `77.0`.
  - `test_mcp9808_negative`: −10 °C (device bytes `0x1F 0x60`, word `0x601F`) → `14.0`.
  - `test_mcp9808_wrong_chip_raises`: register 0x06 returns other id → `RuntimeError`.
- [ ] **Step 2: Run** `python -m pytest tests/test_i2c_devices.py -q` → FAIL
- [ ] **Step 3: Implement** all four files.
- [ ] **Step 4: Run** `python -m pytest -q` → PASS (gpio_devices is not imported by tests)
- [ ] **Step 5: Commit** `"feat(master): I2C, MCP23017, MCP9808, and GPIO drivers"`

---

### Task 6: GUI screens and Qt bridge

**Files:**
- Create: `src/master/gui/screens.py`, `src/master/gui/qt_bridge.py`, `src/master/gui/boba_gui.py` (start from the project doc `boba_gui.py`; keep `STYLE`, header, drink grid, colours)
- Test: `src/master/tests/test_screens.py`

**Interfaces:**
- Consumes: `EventSink`, `TemperatureReading`, `Drink`.
- Produces:
  - `class Screen(Enum): SLEEP, WAIT, MENU, MAKING, READY, ERROR`
  - `choose_screen(awake: bool, orders_open: bool, busy: bool, ready: bool, error: str | None) -> Screen`. Priority: error → ERROR; busy → MAKING; ready → READY; not awake → SLEEP; not orders_open → WAIT; else MENU.
  - `QtBridge(QObject)` implementing EventSink with signals `presence(bool)`, `temperature(object)`, `step(str)`, `ready()`, `failed(str)`; each method just emits.
  - `BobaWindow(bridge: QtBridge, submit: Callable[[Drink], bool], drinks: list[str], screen_on_cmd: list[str] | None = None, screen_off_cmd: list[str] | None = None)`: a `QStackedWidget` with one page per `Screen`. It keeps state (awake, last reading, busy, ready, error) and calls `choose_screen` after every signal. The pages:
    - SLEEP: black.
    - WAIT: "Please wait - tea is heating" plus `"Ready in about N min"` or `"Heating…"` when `minutes_left is None`, and the current °F.
    - MENU: the existing drink grid + BREW.
    - MAKING: current step name.
    - READY: "Your drink is ready! / お待たせしました"; auto-clears after 5 s.
    - ERROR: message + a **Reset** button that clears the error and goes back.
    BREW calls `submit(Drink(i, name))` and sets busy only if it returns True; busy clears on `ready` or `failed`. On SLEEP/wake transitions, run `screen_off_cmd`/`screen_on_cmd` with `subprocess.run` if set. Esc closes.

- [ ] **Step 1: Write tests** `test_screens.py`:
  - `test_choose_screen_menu_when_awake_and_green`
  - `test_choose_screen_wait_when_not_green` (awake, orders_open False → WAIT)
  - `test_choose_screen_making_overrides_sleep_and_wait` (busy True, awake False, orders_open False → MAKING)
  - `test_choose_screen_error_overrides_everything`
  - `test_choose_screen_sleep_when_not_awake`
- [ ] **Step 2: Run** `python -m pytest tests/test_screens.py -q` → FAIL
- [ ] **Step 3: Implement** `screens.py`, `qt_bridge.py`, `boba_gui.py`.
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `"feat(master): GUI screens and Qt bridge"`

---

### Task 7: main.py — wiring, sim mode, shutdown

**Files:**
- Create: `src/master/main.py`
- Test: `src/master/tests/test_main_sim.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `build_sim(sink) -> Machine` and `build_real(sink) -> Machine`, where `@dataclass Machine: heater: Switch; light: StatusLight; sensors: list[TemperatureSensor]; presence: PresenceSensor; turntable: Rotator; pour: Mover; boba: Mover; shaker: Mover; arm: Mover; safe_stop: Callable[[], None]; cleanup: Callable[[], None]`.
    - `build_real` imports `hardware.gpio_devices` etc. inside the function. Pour/boba/arm are `PlaceholderMover("pour", 3.0, mcp.output(MCP_POUR))`, `("boba", 2.0, MCP_BOBA)`, `("arm", 3.0, MCP_ARM)`.
    - `safe_stop` = heater off + `mcp.all_off()` + `stepper.release()`.
    - `cleanup` = `safe_stop` + light off + `gpio_devices.cleanup()`.
  - `main(argv=None) -> int`: `--sim` flag; creates QApplication, `QtBridge`, Machine, `TemperatureMonitor`, the three threads, `BobaWindow(submit=sequence_thread.submit, drinks=["Drink 1".."Drink 4"])`. Starts the threads and shows full screen (windowed in `--sim`). In sim, key **P** toggles `SimPresence.close`. On app exit: stop and join all threads (timeout 2 s), then `machine.cleanup()`. `SCREEN_ON_CMD = SCREEN_OFF_CMD = None` constants at top.
- [ ] **Step 1: Write test** `test_main_sim.py`: `test_sim_machine_full_drink_without_gui`: `build_sim(RecordingSink())` with zero delays; build a `DrinkSequence` from `build_default_steps` with machine parts; `run` → True and `turntable.turns == 4`; then `machine.safe_stop()` → `heater.is_on is False`.
- [ ] **Step 2: Run** → FAIL
- [ ] **Step 3: Implement** `main.py`.
- [ ] **Step 4: Run** `python -m pytest -q` → all PASS. Then a manual smoke test: `python main.py --sim`. The screen starts black; press P → wait screen with a climbing temperature → menu at ≥ 90 °F → pick a drink → BREW → step names → ready → menu. Esc exits cleanly.
- [ ] **Step 5: Commit** `"feat(master): main entry point with sim mode"`

---

### Task 8: Pi bring-up (manual, on the machine)

**Files:**
- Create: `src/master/README.md` (how to run, wiring changes, pin table copied from `python pins.py` output)

- [ ] **Step 1:** On the Pi: `pip install smbus2 PySide6` (RPi.GPIO is already there; on a Pi 5 also `pip install rpi-lgpio`).
- [ ] **Step 2:** Rewire: wake TRIG to GPIO 25, shaker servo to GPIO 13, RGB to 16/20/21, MCP23017 on I2C with A0–A2 to GND (0x20).
- [ ] **Step 3:** `python pins.py` → "No duplicate pins", MCP23017 found, MCP9808 found.
- [ ] **Step 4:** `python main.py`: walk up → screen wakes; check light colour and heater against the temperature; order one drink and confirm four quarter turns, the shaker motion, and the GPA0–2 outputs (LED or meter) in order. Confirm the heater is on with a **high** on GPIO 18; if it's reversed, flip `HEATER_ACTIVE_HIGH`.
- [ ] **Step 5:** Commit README and any pin fixes: `"docs(master): Pi bring-up notes"`
