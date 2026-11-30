# Master Controller for the Tea Shop Machine — Design

Date: 2026-11-29
Status: draft for review

## 1. Intent

Tea_Shop is the PHYS-351 (Scientific Instrumentation) final project: a Raspberry Pi
boba tea machine. Each subsystem currently lives in its own standalone script
(`src/turntable/stepper_rotate.py`, `src/temperature/*.py`, `src/Shaker/Shaker_move.py`,
`near.py`, `boba_gui.py`, ...). Each one sets up GPIO at import time, runs once, and
cleans up. None of them can run together.

David wants **one master control program** that owns every sensor and actuator, runs
the whole drink-making sequence from the touchscreen, and stays responsive by using
multiple threads. The code must follow the SOLID principles so teammates can read it
and add the parts that don't exist yet (the stirring arm in particular).

## 2. The machine's behaviour

### 2.1 Order of operations (one drink)

1. **Wake.** The HC-SR04 distance sensor sees someone within 1.0 m for 5 readings
   in a row → the screen turns on.
2. **Temperature check.** If the tea is not ready (not in the green band, §2.2), the GUI
   shows a "please wait" screen with a time estimate. When it reaches the green band,
   the menu appears.
3. **Order.** The customer picks one of 4 drinks on the GUI and presses BREW.
4. Turntable rotates 90° (stepper).
5. Machine pours tea.
6. Turntable rotates 90°.
7. Boba and sugar are dispensed.
8. Turntable rotates 90°.
9. Robotic arm stirs the drink (not built yet → placeholder).
10. Turntable rotates 90° (four 90° turns = one full revolution, back to the start).
11. Tea is served: GUI shows "your drink is ready", then returns to the menu.

**Every function that moves something returns `True` when it has finished.** The
sequence runs each step and only goes to the next once that step has returned `True`.

### 2.2 Temperature (runs all the time, independent of orders)

| Reading (°F) | RGB light | Heater | Orders |
|---|---|---|---|
| below 50 | red | on | closed, "please wait ~N min" |
| 50 to below 90 | yellow | on | closed, "please wait ~N min" |
| 90 to 100 | green | see hysteresis | open |
| above 100 | green *(my call)* | off | open |

- Serving temperature: **90 °F** (David).
- Heater hysteresis *(my call)*: the heater turns ON below 90 °F and OFF at or above
  100 °F. Between 90 and 100 it keeps its last state. The 90–100 band doubles as
  the hysteresis band, so the relay doesn't click on and off constantly.
- Time estimate *(my call)*: heating rate = slope of the readings over the last 60 s
  (°F/min). Minutes left = (90 − T) / rate. If the rate is ≤ 0 or there isn't 60 s
  of data yet, show "heating…" with no number. Round up to whole minutes.
- One MCP9808 for now *(my call; David said "sensors" but only one is in code)*. The
  temperature monitor takes a list of sensors and uses their average, so adding a
  second one is a one-line change in `main.py`.
- The MCP9808 reports °C. Convert to °F in the sensor wrapper. The existing driver
  returns whole °C only (a lab-6 teaching choice). The wrapper should read the full
  0.0625 °C resolution so the estimate isn't jumpy (builder: read register 0x05
  directly or add a fractional method; leave the original driver file alone).

### 2.3 Screen sleep *(my call)*

- The screen wakes when presence is detected (§2.1 step 1).
- It goes back to sleep after 60 s with nobody detected, but **never while a drink
  is being made**.
- "Screen off" is behind a `Display` interface. The default implementation shows a
  full-screen black "sleep" page inside the GUI, which works on any OS and in the
  simulator. A second implementation can actually power the HDMI output off
  with a shell command (e.g. `wlr-randr --output HDMI-A-1 --off` on Raspberry Pi OS
  Bookworm/Wayland). The command is set in one constant.

### 2.4 Failures *(my call; keep it simple per David's preference)*

No retries or extra edge-case handling. If any step raises an exception mid-drink:
stop the sequence, turn the heater and all extender outputs off, release the stepper
coils, and show "Something went wrong — please call staff" on the GUI. The
temperature thread keeps running unless the failure was in the temperature hardware.

- **Temperature sensor fails** (any time, including idle) *(my call)*: heater off,
  orders closed, error screen shown.
- **Getting back into service** *(my call)*: the turntable has no home sensor, so its
  position after an error is unknown. Staff turn the table back to the start
  position by hand, then press a **Reset** button on the error screen. That returns
  the GUI to the menu and assumes the table is at the start. At program start, the
  table is also assumed to be at the start position (same as today).
- **Distance sensor reads time out** *(my call)*: `near.py`'s echo loops have no
  timeout. The new driver uses the 30 ms timeout from `card_reader.py`, and a missed
  echo counts as "not close". One missed echo must never hang the presence thread.

### 2.4.1 Heater safety on shutdown

David has redesigned the heater circuit so it stays **off** whenever code isn't
driving it (at boot, after exit, or if the program crashes). No pull-up resistor is
needed, and normal GPIO cleanup on exit is fine. The heater's on-level (active-high
or active-low) is one constant in `pins.py` (`HEATER_ACTIVE_HIGH`), so the code
matches whichever way the new circuit is wired.

### 2.5 Out of scope for this version

- Tap-to-pay (`src/payment/`) and destination music (`src/music/`). David didn't put
  them in the sequence. The design leaves a clear spot to add a step (§4.3).
- Real hardware for the pour, the boba dispenser and the arm. They don't exist in
  code yet, so each gets a **placeholder** that waits a configurable time and returns
  `True`. The full sequence runs end to end today.
- Per-drink recipes. All four drinks run the same steps for now. `Drink` objects
  are passed to the steps so recipes can be added later without changing interfaces.

## 3. Constraints

- Raspberry Pi with Python 3.10+ (the existing code uses `float | None`).
- **GPIO library: `RPi.GPIO`** for all Pi-native pins (David: it's what the team has
  used in labs all term). Don't mix in `gpiozero`. The existing `heater.py` uses it,
  but the new heater class uses `RPi.GPIO`. If the machine turns out to be a Pi 5
  (`boba_gui.py`'s docstring says so), install the drop-in `rpi-lgpio` package; the
  code stays the same. Servo and heater PWM use `RPi.GPIO`'s software PWM, as in the
  existing scripts.
- GUI is **PySide6** (`boba_gui.py`). Keep its look and layout and extend it with
  wait / making / ready / sleep / error screens.
- Pin extender: **MCP23017** on I2C (address 0x20). It shares the bus with the
  MCP9808 (0x18). No conflict.
- MCP23017 pins are slow (I2C) and have no PWM. **Anything timing-critical or PWM
  stays on the Pi's own GPIO**: both HC-SR04 pins, the four stepper coil pins, the
  servo(s), the heater and the RGB LED. Plain on/off outputs go on the extender.
- Drive the MCP23017 with `smbus2` (already used for the MCP9808). No new dependency.
- The I2C bus is shared between the temperature thread and the sequence thread
  (extender writes). All bus access goes through one bus object guarded by a lock.
- Keep the code simple and readable for a class project (David's preference). No
  frameworks beyond PySide6, no network services, no database.
- Leave the existing standalone scripts in `src/` untouched. Teammates still use
  them for testing.

## 4. Approaches considered

1. **Plain Python threads with one bridge to the GUI — CHOSEN.** Hardware and control
   logic are plain Python. Three background threads (presence, temperature,
   sequence). One small Qt adapter turns controller events into Qt signals. Each
   hardware class can still be run on its own for testing, and none of it imports
   Qt.
2. Qt threads everywhere (QThread workers + signals). Less linking code, but every
   hardware file would need PySide6, so a part can't be tested without the GUI.
3. A separate process per subsystem talking over sockets/MQTT. Sturdy, but far too
   much setup for this project. Rejected.

David picked approach 1.

### 4.1 Threads

| Thread | Loop | Publishes |
|---|---|---|
| Qt main thread | GUI event loop | user orders → controller |
| PresenceThread | every 60 ms: read distance; 5 close readings in a row = present | `presence_changed(bool)` |
| TemperatureThread | every 1 s: read sensor(s), set heater, set RGB, update estimate | `temperature_changed(temp_f, band, minutes_left)` |
| SequenceThread | waits on a queue for an order, runs the steps | `step_started(name)`, `drink_ready()`, `error(msg)` |

Only one drink is made at a time. The GUI disables BREW while the sequence is busy,
and the queue holds at most one order.

The GUI never calls hardware. The background threads never touch Qt widgets. They
report through an `EventSink` interface, which the Qt bridge implements by emitting
signals (Qt queues cross-thread signals onto the GUI thread automatically).

### 4.2 SOLID, concretely

- **S — Single responsibility.** One class per device (`Stepper`, `DistanceSensor`,
  `Mcp9808Sensor`, `Heater`, `RgbLight`, `ServoShaker`, `Mcp23017`...). Temperature
  *policy* (`TemperatureMonitor`: bands, hysteresis, estimate) is separate from the
  sensor and the heater. Sequencing (`DrinkSequence`) is separate from all hardware.
  The GUI only displays and collects input.
- **O — Open/closed.** The drink sequence is a list of `Step` objects. Adding a
  station (the real arm, payment, music) means writing one new `Step` class and
  adding it to the list in `main.py`. `DrinkSequence` doesn't change.
- **L — Liskov.** Placeholders, simulated devices and real devices are interchangeable
  behind the same interface. Swapping `PlaceholderArm` for the real `StirArm` must not
  change anything else.
- **I — Interface segregation.** Small interfaces, using `typing.Protocol` or `abc.ABC`
  (builder's choice):
  - `Step.run(drink) -> bool` (movement steps return True when done)
  - `Rotator.rotate_quarter() -> bool`
  - `PresenceSensor.is_present() -> bool`
  - `TemperatureSensor.read_f() -> float`
  - `Switch.on()` / `Switch.off()` (heater, extender outputs)
  - `StatusLight.show(color)`
  - `Display.wake()` / `Display.sleep()`
  - `EventSink` (the publish methods in §4.1)
- **D — Dependency inversion.** `DrinkSequence`, `TemperatureMonitor` and the threads
  receive their devices through their constructors and only know the interfaces.
  `main.py` is the only place that builds real hardware objects and connects
  everything (the "composition root").

### 4.3 The default step list

```
RotateStep(turntable)          -> True
PourStep(pour_output)          -> True   # placeholder: extender pin on for N s
RotateStep(turntable)          -> True
DispenseStep(boba, shaker)     -> True   # boba = placeholder; shaker = existing servo motion
RotateStep(turntable)          -> True
StirStep(arm)                  -> True   # placeholder
RotateStep(turntable)          -> True
ServeStep(event_sink)          -> True   # tells GUI "ready"
```

Payment or music would be added as a new `Step` at the right spot in this list.

### 4.4 Simulation mode *(my call)*

`python3 main.py --sim` builds fake devices instead of real ones: presence toggles
from a key press, temperature starts at 60 °F and climbs, movements just sleep.
The full GUI and sequence can then be demoed and tested on a laptop (including
David's Windows PC) without the Pi. Fakes are also what the unit tests use.

## 5. Pins

### 5.1 `pins.py` — the single place pins are declared

- Every pin is declared once: name, owner (which part), what it does, and where
  it lives (`PI` BCM number or `MCP` pin GPA0–GPB7).
- Every module reads its pins from here. Rewiring = editing one line.
- Running it on its own (`python3 pins.py`, run once after wiring) prints the full
  pin table, reports any pin used twice, and checks the MCP23017 (0x20) and MCP9808
  (0x18) answer on I2C. It changes no outputs.

### 5.2 Proposed pin map *(my call; fixes the current conflicts)*

Current conflicts in the repo: GPIO 18 is used by the heater, the claw and the shaker
servo. GPIO 23 is used by `near.py` TRIG and the stepper AIN1. The claw
(`src/claw/claw.py`) is the old gripper servo that the README says is being repurposed
as the sugar shaker (`src/Shaker/Shaker_move.py`). It is the same servo, so it gets
no separate pin or step.

| Part | Signal | Location | Note |
|---|---|---|---|
| I2C bus | SDA / SCL | PI 2 / PI 3 | MCP9808 0x18, MCP23017 0x20 |
| Stepper (DRV8833) | AIN1 / AIN2 / BIN1 / BIN2 | PI 23 / 27 / 22 / 17 | unchanged from `stepper_rotate.py` |
| Wake HC-SR04 | TRIG | PI 25 | **moved** from 23 (one wire) |
| Wake HC-SR04 | ECHO | PI 24 | unchanged; keep the voltage divider |
| Heater (DM3 driver) | on-off | PI 18 | unchanged pin; on-level set by `HEATER_ACTIVE_HIGH` |
| Sugar shaker servo | PWM | PI 13 | **moved** from 18 |
| RGB LED | R / G / B | PI 16 / 20 / 21 | `rgb.py` had no pins set |
| Pour (pump/valve) | enable | MCP GPA0 | placeholder until hardware exists |
| Boba dispenser | enable | MCP GPA1 | placeholder until hardware exists |
| Stir arm | enable | MCP GPA2 | placeholder until hardware exists |
| Spare | — | PI 5 / 6 | reserved for tap-to-pay HC-SR04 if it's added |
| Spare PWM | — | PI 12 | reserved for the stir arm if it ends up being a servo *(my call)* |

Shaker motion: reuse `Shaker_move.py` (centre 7.5 % → 12.0 % for 2 s → centre).
Turntable: 90° = 50 full steps at 200 steps/rev, 30 rpm, same full-step table as
`stepper_rotate.py`. Coils are released after each quarter turn.

## 6. File layout *(my call)*

```
src/master/
  pins.py                 # §5.1, runnable
  main.py                 # composition root; --sim flag
  interfaces.py           # the Protocols/ABCs from §4.2
  hardware/
    i2c_bus.py            # shared smbus2 bus + lock
    mcp23017.py           # extender driver (on/off pins)
    distance_sensor.py    # HC-SR04 -> PresenceSensor (5-in-a-row, 1.0 m)
    temperature_sensor.py # MCP9808 wrapper -> °F, full resolution
    heater.py
    rgb_light.py
    stepper.py            # Rotator
    shaker.py             # servo
    placeholders.py       # pour / boba / arm stand-ins
    sim.py                # fakes for --sim and tests
  control/
    temperature_monitor.py
    drink_sequence.py     # Step classes + DrinkSequence
    threads.py            # PresenceThread, TemperatureThread, SequenceThread
  gui/
    boba_gui.py           # extended from the project's boba_gui.py
    qt_bridge.py          # EventSink -> Qt signals
tests/                    # pytest, runs with sim devices, no Pi needed
```

## 7. Left to the builder

- Protocol vs ABC, exact class and method names beyond those listed, logging format.
- The exact visual design of the new GUI screens, keeping `boba_gui.py`'s style.
- How the sim's fake temperature climbs and how presence is toggled in sim mode.
- Thread shutdown details: Esc in the GUI must stop all threads, turn all outputs off,
  and clean up GPIO.
- Test scope: at minimum the temperature bands/hysteresis/estimate, the step order,
  "every step returns True", and the error path.
