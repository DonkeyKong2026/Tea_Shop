# Master controller (`src/master/`)

One program that runs the whole machine from the touchscreen.

## What a customer sees, and what the machine does

| Stage | Screen | Moves on when | Hardware |
|---|---|---|---|
| Sleep | Lanterns light up one by one | The range finder reads under 50 cm five times in a row (or the screen is tapped) | Range finder pinged every 60 ms |
| Welcome | "Welcome! いらっしゃいませ" | Continue is tapped | — |
| Menu | Three silk lanterns, one per drink | A drink is tapped, then Order | The choice is stored as the drink number (0-2) |
| Pay | "Tap your card on the sensor" | Three readings in a row under 5 cm on the range finder | Cancel, or 60 s without a tap, goes back to the menu |
| Making | Cup animation and step caption | Each step finishes | The pump (the same for every drink) → turn, stopping when the second sensor sees the cup at the boba station → boba dispenser → the claw grabs the cup, lifts it and turns right to hand it out. The cup is placed under the pump by hand; the turntable only ever does that one 90° turn |
| Ready | "Your drink is ready!" for 5 s | — | Back to Welcome for the next customer, or Sleep if nobody is there |

If any step fails, every pump switches off, the turntable motor is released,
and the screen asks staff to reset. After 60 s with nobody in front of the
sensor and no taps, the screen goes back to Sleep (never during a drink).

## Run it

```bash
cd src/master
python3 pins.py          # edit the pin layout (type help); every run saves a CSV snapshot to pinouts/
python3 pins.py --check  # print the pin table and look for the MCP23017 / MCP9808 on I2C
python3 arm_test.py      # once: test and calibrate the arm on its own
python3 bench.py <part>  # test one part on its own (range, temp, light, heater, cup, pump, turntable, guided, boba, claw, arm)
python3 main.py          # on the Pi
python3 main.py --sim    # anywhere: P walks up / away, T taps a card
python3 -m pytest -q     # tests, no Pi needed
```

Esc quits and turns everything off.

Install: `pip install PySide6 smbus2 pytest`. RPi.GPIO is already on the Pi;
on a Pi 5 also `pip install rpi-lgpio`. Enable I2C with `sudo raspi-config`.

## Tablet display (Galaxy Tab S7 over Wi-Fi)

`main_web.py` runs the same machine as `main.py`, but the Pi serves the GUI as a web page
and the tablet shows it, so no screen is wired to the Pi. The page draws the same Hội An
street scene, screens and flow as the Qt GUI (sleep → welcome → menu → pay → making → ready).

```bash
python3 main_web.py          # on the Pi (port 8000)
python3 main_web.py --sim    # anywhere, then open http://localhost:8000/?debug=1
python3 bench.py             # list the one-part-at-a-time hardware tests
```

`?debug=1` adds Walk up / Walk away / Tap card buttons (sim only) and a live state readout.
Ctrl+C shuts down and turns everything off, same as `main.py`.

### Building the cycle up one part at a time

`--real` picks which parts are real; every other part is simulated, so the whole cycle
always runs end to end on the tablet. Add one part per stage, and move on once a few
full drinks work:

| Stage | Command (on the Pi) | Test the part on its own first |
|---|---|---|
| 0 | `python3 main_web.py --real none` (page and flow only) | — |
| 1 | `python3 main_web.py --real range` (walk up to wake, hold a card ~3 cm to pay) | `python3 bench.py range` |
| 2 | `python3 main_web.py --real range,temp` (tea temperature: sensor, heater, red LED) | `python3 bench.py temp`, `light`, `heater`, then `tempctl` |
| 3 | `python3 main_web.py --real range,temp,cup,pump` | `python3 bench.py pump` |
| 4 | `python3 main_web.py --real range,temp,cup,pump,turntable` | `python3 bench.py turntable`, `cup`, then `guided` |
| 5 | `python3 main_web.py --real range,temp,cup,pump,turntable,boba` | `python3 bench.py boba` |
| 6 | `python3 main_web.py` (everything real; arm in its start pose, jaws open) | `python3 bench.py claw`, then `arm` |

The first log line says which parts are real. While the range finder is simulated, add
`?debug=1` to the page URL for the Walk up / Tap card buttons. If a real part fails, the
tablet shows "Machine stopped" and everything switches off; fix it and press Reset.

**Wi-Fi:** make the Pi its own hotspot so the demo doesn't depend on campus Wi-Fi:
`sudo nmcli device wifi hotspot ifname wlan0 ssid TeaShop password teashop351`.
The Pi is then at `10.42.0.1`; join `TeaShop` on the tablet and open `http://10.42.0.1:8000`
in Chrome → *Add to Home screen* (opens full screen, landscape). Pin it with Android screen
pinning, keep it plugged in, and turn on Developer options → *Stay awake*.
If Wi-Fi drops, the page shows "Reconnecting…" and catches up by itself.

**How it fits:** `web/web_bridge.py` is the `EventSink` (it does what `gui/window.py` does) and
picks the screen with `gui/screens.choose_screen`, so both displays follow the same rules. It
pushes every change to the tablet as JSON over Server-Sent Events (`GET /events`). The page
(`web/static/app.js`) only draws `state.screen` and sends taps back: `POST /touch`, `/continue`,
`/order`, `/cancel`, `/reset`. Drinks come from `gui/menu.py` (`/menu.json`), fonts and the cup
and cat images from `gui/assets/` (`/gui/...`).

The lanterns, street backdrop and drink badges are drawn by the Qt code itself
(`web/make_art.py` → `web/static/art/`), so the two GUIs can't drift apart. `main_web.py`
redraws them on start whenever `gui/menu.py` changes (needs PySide6, already required by
`main.py`); after changing anything else in `gui/` that the art uses, bump `ART_VERSION` in
`web/make_art.py`. The tablet replaced the 3.5-inch screen, so its LCD data/command
and reset pins (24, 25) now drive the boba dispenser; the other `LCD_*` pins stay free.

Wiring for every part and a bring-up order: `WIRING.md`.

## Calibrate on the real machine

Every value to tune is in `settings.py`; every pin is in `pins.py` (run it to change them).

| What | `settings.py` | Default |
|---|---|---|
| Wake and card-tap distances | `WAKE_DISTANCE_M`, `TAP_DISTANCE_M` | 0.50 m, 0.05 m |
| Wake and tap readings needed, sleep delay | `WAKE_READINGS`, `TAP_READINGS`, `SLEEP_AFTER_S` | 5, 3, 60 s |
| Payment timeout | `PAY_TIMEOUT_S` | 60 s |
| Boba dispenser turn for one serving | `BOBA_STEPS`, `BOBA_RPM` | 200 full steps (one turn), 30 rpm |
| Drink amount (same for every drink) | `PUMP_SECONDS` | 3 s |
| Where the cup stands for the claw (from the arm base: forward, right, surface height) | `ARM_PICKUP_MM` | 300, -50, 50 mm (the team's claw script; **measure yours**) |
| The pose you home the arm to by hand (base, shoulder, forearm) | `ARM_START_DEG` | 0, 65.7, -70.2 deg |
| Arc height and lift, hand-out turn, hold time | `ARM_LIFT_MM`, `ARM_TURN_DEG`, `ARM_HAND_WAIT_S` | 30 mm, 90° right, 3 s |
| Arm move times | `ARM_APPROACH_S`, `ARM_LIFT_S`, `ARM_TURN_S`, `ARM_HOME_S` | 4, 1.5, 3, 4 s |
| Screen frame rates (active, waiting) | `PI_FPS`, `SIM_FPS` | (12, 8), (40, 30) |
| Drink names shown on the screen | `gui/menu.py` | Vietnamese Coffee, Pandan Milk Tea, Red Bean Milk Tea |
| Separate card-tap sensor | `python3 pins.py`: set `CARD_TRIG` and `CARD_ECHO` | blank: one sensor does both |
| Where the turn stops (cup at the boba station) | `CUP_TARGET_M`, `CUP_TOLERANCE_M`, `CUP_READINGS` | 5 cm ± 2 cm, 2 pings in a row |
| Guided turn: fast steps, give-up point, extra steps | `TURN_FAST_STEPS`, `TURN_MAX_STEPS`, `TURN_EXTRA_STEPS` | 40, 65, 0 (50 steps = 90°) |

The arm counts steps from its start pose and has no limit switches: put it in
that pose (`ARM_START_DEG`: base straight ahead, shoulder 65.7°, forearm -70.2°, which is the
same pose as before: wrist about 100 mm ahead of the shoulder and 10 mm up, jaws open) before
starting the program. The motion is the team's latest claw script: half-ellipse paths that come
down over the cup, with its joint limits (shoulder 20-95°, upper arm to forearm 15-165°). It
refuses to start if the cup position is out of reach or needs a joint past a limit. After each
delivery it holds the start pose with the coils on; they switch off when the program stops.

## Wiring

The display is the tablet over Wi-Fi, so nothing is wired for a screen. GPIO 7–11 and 17
(the old 3.5-inch screen's SPI and touch pins) are left free.

- Range finder (HC-SR04): TRIG **GPIO 5**, ECHO **GPIO 6** through a voltage divider.
- Turntable (DRV8833): AIN1 23, AIN2 27, BIN1 22, BIN2 26.
- Boba dispenser stepper (second DRV8833): AIN1 **GPIO 20**, AIN2 **21**, BIN1 **24**, BIN2 **25**.
- Arm claw servo: **GPIO 12**.
- The drink pump: **GPIO 7** (physical pin 26) → 1 kΩ → IRL640A gate, 100 kΩ gate to GND, pump on its own supply.
- Boba-station sensor (HC-SR04, stops the turn on the cup): TRIG **GPIO 4** (pin 7), ECHO **GPIO 17** (pin 11) through a voltage divider.
- MCP23017 on the I2C bus with A0–A2 to GND (address 0x20), only for the arm: one DRV8833
  per joint, IN1-IN4 on base GPA0-GPA3, shoulder GPA4-GPA7, elbow GPB0-GPB3.

## Changing the pin layout (`python3 pins.py`)

Run `python3 pins.py` to see and change every pin: Pi GPIO, MCP23017 pins, the heater
polarity and the I2C addresses. A pin can be left blank ("not wired yet").

| You want to | Type |
|---|---|
| See the layout and the checks | `list` (or `python3 pins.py --show`) |
| Move pins | `set PUMP 13`, `set AIN1=13 AIN2=14`, `swap PUMP HEATER`, `set PUMP -` (blank) |
| Go through every pin (or one part's) | `walk` / `walk boba` |
| See which pins are free | `free` |
| Keep the change | `save` (refused while two parts share a pin) |
| Load an old or new layout | `history`, then `load 3`, or `load some_layout.csv` |
| Back to the code's defaults | `reset` (all) or `reset PUMP` |

The active layout is `pin_layout.csv` next to `pins.py` (a spreadsheet can edit it too).
**Every run of `pins.py` also saves a snapshot** of the active layout to
`pinouts/pinout_<date>_<time>.csv`, so any earlier layout can be loaded again. Without the
interactive editor: `python3 pins.py --set PUMP=13 TEMP_LED=14`, `--load 3`, `--history`, `--reset`.

The editor warns about pins that float high while the Pi boots (a pump, heater or LED there could
switch on early), stepper coils whose two pins boot at different levels, and a servo that isn't on a
PWM pin. The machine (`main.py`, `main_web.py`, `bench.py`) refuses to start a real part whose pins
are blank or shared, and says so before anything is switched on. Parts you haven't made real yet
(`--real range,pump`) may have blank pins.

The table below is the default layout.

## Pin table (defaults)

```
NAME       OWNER        LOCATION   PURPOSE
SDA        i2c          PI 2       I2C data (MCP23017)
SCL        i2c          PI 3       I2C clock (MCP23017)
AIN1       stepper      PI 23      turntable coil A+
AIN2       stepper      PI 27      turntable coil A-
BIN1       stepper      PI 22      turntable coil B+
BIN2       stepper      PI 26      turntable coil B-
WAKE_TRIG  wake sensor  PI 5       HC-SR04 trigger (wake + card tap)
WAKE_ECHO  wake sensor  PI 6       HC-SR04 echo (voltage divider!)
CUP_TRIG   cup sensor   PI 4       boba-station HC-SR04 trigger
CUP_ECHO   cup sensor   PI 17      boba-station HC-SR04 echo (voltage divider!)
BOBA_AIN1  boba         PI 20      boba dispenser coil A+
BOBA_AIN2  boba         PI 21      boba dispenser coil A-
BOBA_BIN1  boba         PI 24      boba dispenser coil B+
BOBA_BIN2  boba         PI 25      boba dispenser coil B-
ARM_SERVO  arm          PI 12      claw servo
PUMP       pump         PI 7       drink pump (IRL640A gate)
BASE_AIN1  arm          MCP GPA0   base DRV8833 AIN1
  ... BASE GPA0-3, SHLD (shoulder) GPA4-7, ELBW (elbow) GPB0-3, AIN1 AIN2 BIN1 BIN2 in order
LCD_8      display      PI 8       SPI0 CE0 (LCD chip select)
LCD_9      display      PI 9       SPI0 MISO
LCD_10     display      PI 10      SPI0 MOSI
LCD_11     display      PI 11      SPI0 SCLK
```

## 3.5-inch display bring-up

1. Check the pin labels on the back of the screen match the `LCD_*` rows above.
2. Install the board's driver overlay (a `waveshare35a`-style overlay; the seller's
   `LCD35-show` script does this) and make sure `/boot/firmware/config.txt` has
   `dtparam=spi=on` and `dtoverlay=waveshare35a` (or the name the driver uses).
   Reboot; a new framebuffer (usually `/dev/fb1`) should appear.
3. `pip install rpi-lgpio` (Pi 5 GPIO). The font is bundled, so nothing else to install.
4. `python3 main.py`. If the window doesn't land on the small screen, run
   `QT_QPA_PLATFORM=linuxfb:fb=/dev/fb1 python3 main.py`.
5. Calibrate the touch (`xinput_calibrator`, or the overlay's `swapxy`/`invx`/`invy`
   parameters), then check that tapping each lantern selects that lantern.
6. Walk up 5 times during the idle loop: each should wake within about 1 s. If not,
   lower the waiting frame rate (`PI_FPS` in `settings.py`) or set `MAX_EMBERS = 0` in `gui/effects.py`.

The GUI is one 480×320 scene (`gui/scene.py`), capped at 12 fps on the Pi (8 fps on
the idle, pay and error screens), because the SPI screen can't show more and the range
finder needs the CPU. `--sim` runs at 40 fps and is shown at ×2.
Each lantern carries its drink's emblem and sways like a breeze; they are pre-rendered
at twice the screen resolution and rotated with smoothing so their edges don't flicker. The look is a Hội An evening:
silk lanterns in each drink's colour (`gui/lanterns.py`), ochre shophouses, and a café
counter faced with cement tiles, all drawn in code (`gui/backdrop.py`). The window
that keeps the customer's state is `gui/window.py`. The drink badges are drawn in
`gui/icons.py`; the cup (`cup.png`) and the sleeping cat are images in `gui/assets/`.
Text is English, in Be Vietnam Pro (`gui/assets/fonts/`, SIL Open Font License).
Drinks, their Vietnamese names and colours live in `gui/menu.py`.

## How it fits together

| File or folder | What's in it |
|---|---|
| `interfaces.py` | the shared types and small interfaces every part uses (`Drink`, `StepKind`, `StepEvent`, `RangeSensor`, `Mover`, `CardReader`, `Step`, ...) |
| `pins.py` | every pin, in one place (the layout, its checks and the CSV files; the machine imports only this) |
| `pin_editor.py` | the tool `python3 pins.py` launches: edit pins, load old layouts, snapshot on every run |
| `settings.py` | every value to tune, in one place |
| `hardware/` | one class per real part (turntable, boba dispenser, pumps, arm, range finder), plus simulated parts |
| `control/` | wake/sleep rules, card-tap payment, the drink sequence, the two threads |
| `gui/` | the touchscreen and the bridge that passes thread updates to it |
| `main.py` | builds the parts from `pins.py` and `settings.py` and connects everything |
| `arm_test.py` | runs the arm on its own |
| `bench.py` | tests any one part on its own |
| `main_web.py`, `web/` | the tablet display (see above) |

The layers only depend on each other in one direction, so a change in one can't
break another:

- `interfaces.py`, `pins.py` and `settings.py` import nothing from the project.
- `control/`, `hardware/` and `gui/` each import only `interfaces.py` and their own folder.
  None of them reads `pins.py` or `settings.py`: they take what they need as
  constructor arguments.
- Only `main.py` (and `arm_test.py`) import everything and pass the values in.

`tests/test_architecture.py` checks these rules, so a change that breaks them
fails the tests.

Two background threads do the work. The **range thread** reads the range finder
every 60 ms and uses each reading twice: to wake the screen, and, while a
payment is waiting, to count card taps. The **sequence thread** runs one drink
at a time; every step must return `True` before the next one starts. The GUI
never touches hardware: it hands the order to the sequence thread and redraws
when the threads report back.

Each step announces itself with a `StepEvent`: its `StepKind`, the text to show,
and how far through the drink it is (`number` of `total`). The screen reacts to
the kind, never to the text, and counts its progress dots from `total`. So:

- **Add a station:** write a `Step` class (`kind`, `label`, `run(drink) -> True`)
  and add it to `build_default_steps` in `control/drink_sequence.py`. The progress
  dots follow on their own. Add a `StepKind` if it is a new kind of step.
- **Rename a step's text:** change its `label`; nothing else depends on it.
- **Add a drink:** add it to `gui/menu.py`; the lanterns re-space themselves.
  Every drink pours from the same pump.

## First run on the Pi (checklist)

1. `python3 pins.py --check` → "No problems found" (apart from any boot-state warnings you accept), MCP23017 found.
2. With the arm in its start pose and a cup at the boba station, `python3 arm_test.py`: it grabs, lifts, turns right 90° and lets go after 3 s.
3. `python3 main.py`, stand within 50 cm → welcome screen.
4. Continue, pick a drink, ORDER, hold a card about 3 cm from the sensor → the drink starts.
5. Check each part in turn: the pump runs, the table turns 90°, the boba drops, the claw hands the cup out.
