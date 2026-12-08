# Tea Shop controller (`src/tea_shop/`)

One program that runs the whole machine from the touchscreen.

## What a customer sees, and what the machine does

| Stage | Screen | Moves on when | Hardware |
|---|---|---|---|
| Sleep | Lanterns light up one by one | The range finder reads under 50 cm five times in a row (or the screen is tapped) | Range finder pinged every 60 ms |
| Welcome | "Welcome! いらっしゃいませ" | Continue is tapped | — |
| Menu | Three silk lanterns, one per drink | A drink is tapped, then Order | The choice is stored as the drink number (0-2) |
| Pay | "Tap your card on the sensor" | Three readings in a row under 5 cm on the range finder | Cancel, or 60 s without a tap, goes back to the menu |
| Making | Cup animation and step caption | Each step finishes | Cup screw → quarter turn → pump 1-3 for the chosen drink → milk pump → arm carries the cup to the stand |
| Ready | "Your drink is ready!" for 5 s | — | Back to Welcome for the next customer, or Sleep if nobody is there |

If any step fails, every pump switches off, the turntable motor is released,
and the screen asks staff to reset. After 60 s with nobody in front of the
sensor and no taps, the screen goes back to Sleep (never during a drink).

## Run it

```bash
cd src/tea_shop
python3 pins.py          # once, after wiring: pin table + I2C check
python3 arm_test.py      # once: test and calibrate the arm on its own
python3 main.py          # on the Pi
python3 main.py --sim    # anywhere: P walks up / away, T taps a card
python3 -m pytest -q     # tests, no Pi needed
```

Esc quits and turns everything off.

Install: `pip install PySide6 smbus2 pytest`. RPi.GPIO is already on the Pi;
on a Pi 5 also `pip install rpi-lgpio`. Enable I2C with `sudo raspi-config`.

## Calibrate on the real machine

Every value to tune is in `settings.py`; every pin is in `pins.py`.

| What | `settings.py` | Default |
|---|---|---|
| Wake and card-tap distances | `WAKE_DISTANCE_M`, `TAP_DISTANCE_M` | 0.50 m, 0.05 m |
| Wake and tap readings needed, sleep delay | `WAKE_READINGS`, `TAP_READINGS`, `SLEEP_AFTER_S` | 5, 3, 60 s |
| Payment timeout | `PAY_TIMEOUT_S` | 60 s |
| Cup screw turn for one cup | `SCREW_STEPS`, `SCREW_STEP_DELAY_S` | 400 full steps, 5 ms |
| Turntable quarter turn | `TURNTABLE_STEPS`, `TURNTABLE_STEP_DELAY_S` | 50 full steps, 10 ms |
| Motor directions | `TURNTABLE_REVERSED`, `SCREW_REVERSED`, `ARM_REVERSED` | not reversed |
| Drink and milk amounts | `PUMP_SECONDS`, `MILK_SECONDS` | 3 s, 2 s |
| Pickup (turntable) and stand positions | `ARM_PICKUP_MM`, `ARM_STAND_MM` | (300, -50, 50), (300, 50, 50) mm |
| Arm move times | `ARM_MOVE_S`, `ARM_CARRY_S` | 4 s, 6 s |
| Screen frame rates (active, waiting) | `PI_FPS`, `SIM_FPS` | (12, 8), (40, 30) |
| Drink names and order (drink 1 = pump 1) | `gui/menu.py` | Vietnamese Coffee, Pandan Milk Tea, Red Bean Milk Tea |
| Separate card-tap sensor | `pins.py`: `CARD_SENSOR_PINS = (4, 19)` | `None`: one sensor does both |

The arm counts steps from its START pose and has no limit switches: put it in
that pose before starting the program. `python3 main.py` refuses to start if
the pickup or stand position is out of the arm's reach, or if the menu and the
drink pumps don't match one to one.

## Wiring

The 3.5-inch SPI touchscreen sits on the 40-pin header and uses GPIO 7–11 (SPI0),
17 (touch IRQ), 24 (LCD data/command) and 25 (LCD reset). Everything else connects
through a stacking header / pin extender.

- Range finder (HC-SR04): TRIG **GPIO 5**, ECHO **GPIO 6** through a voltage divider.
- Every stepper is on a DRV8833 (IN1, IN2 = coil A; IN3, IN4 = coil B), run in full steps.
  EEP to 3.3 V, ULT unconnected, VCC 9 V with a 100 µF capacitor.
  - Turntable: IN1-IN4 on **GPIO 23, 27, 22, 26**.
  - Cup screw: IN1-IN4 on **GPIO 20, 21, 16, 13**.
  - Arm base (yaw): MCP23017 **GPA0-GPA3**; shoulder **GPA4-GPA7**; elbow **GPB0-GPB3**.
- Arm claw servo (DS3225): **GPIO 12**.
- MCP23017 on the I2C bus with A0–A2 to GND (address 0x20). Pumps 1-3 on **GPB4-GPB6**,
  milk pump on **GPB7** (each through a MOSFET or relay board, never straight from the chip).
- If a motor turns the wrong way, set its `*_REVERSED` value in `settings.py`.

## Pin table (`python3 pins.py`)

```
NAME       OWNER        LOCATION   PURPOSE
SDA        i2c          PI 2       I2C data (MCP23017)
SCL        i2c          PI 3       I2C clock (MCP23017)
WAKE_TRIG  wake sensor  PI 5       HC-SR04 trigger (wake + card tap)
WAKE_ECHO  wake sensor  PI 6       HC-SR04 echo (voltage divider!)
SPARE_4    spare        PI 4       optional card-tap HC-SR04 trigger
SPARE_19   spare        PI 19      optional card-tap HC-SR04 echo
ARM_SERVO  3-axis arm   PI 12      claw servo signal
TT_IN1     turntable    PI 23      turntable DRV8833 IN1
TT_IN2     turntable    PI 27      turntable DRV8833 IN2
TT_IN3     turntable    PI 22      turntable DRV8833 IN3
TT_IN4     turntable    PI 26      turntable DRV8833 IN4
SCREW_IN1  screw        PI 20      cup screw DRV8833 IN1
SCREW_IN2  screw        PI 21      cup screw DRV8833 IN2
SCREW_IN3  screw        PI 16      cup screw DRV8833 IN3
SCREW_IN4  screw        PI 13      cup screw DRV8833 IN4
YAW_IN1    3-axis arm   MCP GPA0   base (yaw) DRV8833 IN1
YAW_IN2    3-axis arm   MCP GPA1   base (yaw) DRV8833 IN2
YAW_IN3    3-axis arm   MCP GPA2   base (yaw) DRV8833 IN3
YAW_IN4    3-axis arm   MCP GPA3   base (yaw) DRV8833 IN4
SHLD_IN1   3-axis arm   MCP GPA4   shoulder DRV8833 IN1
SHLD_IN2   3-axis arm   MCP GPA5   shoulder DRV8833 IN2
SHLD_IN3   3-axis arm   MCP GPA6   shoulder DRV8833 IN3
SHLD_IN4   3-axis arm   MCP GPA7   shoulder DRV8833 IN4
ELBW_IN1   3-axis arm   MCP GPB0   elbow DRV8833 IN1
ELBW_IN2   3-axis arm   MCP GPB1   elbow DRV8833 IN2
ELBW_IN3   3-axis arm   MCP GPB2   elbow DRV8833 IN3
ELBW_IN4   3-axis arm   MCP GPB3   elbow DRV8833 IN4
PUMP_1     pumps        MCP GPB4   drink 1 pump enable
PUMP_2     pumps        MCP GPB5   drink 2 pump enable
PUMP_3     pumps        MCP GPB6   drink 3 pump enable
MILK       pumps        MCP GPB7   milk pump enable
LCD_7      display      PI 7       SPI0 CE1 (touch chip select)
LCD_8      display      PI 8       SPI0 CE0 (LCD chip select)
LCD_9      display      PI 9       SPI0 MISO
LCD_10     display      PI 10      SPI0 MOSI
LCD_11     display      PI 11      SPI0 SCLK
LCD_17     display      PI 17      touch IRQ
LCD_24     display      PI 24      LCD data/command
LCD_25     display      PI 25      LCD reset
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
| `pins.py` | every pin, in one place |
| `settings.py` | every value to tune, in one place |
| `hardware/` | one class per real part (turntable, cup screw, pumps, arm, range finder), plus simulated parts |
| `control/` | wake/sleep rules, card-tap payment, the drink sequence, the two threads |
| `gui/` | the touchscreen and the bridge that passes thread updates to it |
| `main.py` | builds the parts from `pins.py` and `settings.py` and connects everything |
| `arm_test.py` | runs the arm on its own |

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
- **Add a drink:** add it to `gui/menu.py` and its pump's pin to `MCP_PUMPS` in
  `pins.py` (the pin table follows). The lanterns re-space themselves, and the
  program won't start if the drinks and pumps don't match.

## First run on the Pi (checklist)

1. `python3 pins.py` → "No duplicate pins", MCP23017 found.
2. With the arm in its START pose, `python3 arm_test.py` and a cup at the pickup point: it should land on the stand.
3. `python3 main.py`, stand within 50 cm → welcome screen.
4. Continue, pick a drink, ORDER, hold a card about 3 cm from the sensor → the drink starts.
5. Check each part in turn: a cup drops, the table turns 90°, the right pump runs, the milk pump runs, the arm moves the cup.
