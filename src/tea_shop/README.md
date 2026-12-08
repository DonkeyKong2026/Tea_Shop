# Tea Shop controller (`src/tea_shop/`)

One program that runs the whole machine from its screen.

## What a customer sees, and what the machine does

| Stage | Screen | Moves on when | Hardware |
|---|---|---|---|
| Sleep | Lanterns light up one by one | The range finder reads under 50 cm five times in a row (or the screen is tapped) | Range finder pinged every 60 ms |
| Welcome | "Welcome! いらっしゃいませ" | Continue is tapped | — |
| Menu | Three silk lanterns, one per drink | A drink is tapped, then Order | The choice is stored as the drink number (0-2) |
| Pay | "Tap your card on the sensor" | Three readings in a row under 5 cm on the range finder | Cancel, or 60 s without a tap, goes back to the menu |
| Making | Cup animation and step caption | Each step finishes | Cup screw → quarter turn → pump 1-3 for the chosen drink → arm carries the cup to the stand |
| Ready | "Your drink is ready!" for 5 s | — | Back to Welcome for the next customer, or Sleep if nobody is there |

If any step fails, every pump switches off, the turntable motor is released,
and the screen asks staff to reset. After 60 s with nobody in front of the
sensor and no taps, the screen goes back to Sleep (never during a drink).

## Run it

```bash
cd src/tea_shop
python3 pins.py          # once, after wiring: pin table + MCP9808 I2C check
python3 arm_test.py      # once: test and calibrate the arm on its own
python3 main.py          # on the Pi
python3 main.py --sim    # anywhere: P walks up / away, T taps a card, H warms / cools the room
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
| Drink amount | `PUMP_SECONDS` | 3 s |
| Temperature LED threshold, check period | `ROOM_TEMPERATURE_C`, `TEMPERATURE_PERIOD_S` | 23 °C, 1 s |
| Pickup (turntable) and stand positions | `ARM_PICKUP_MM`, `ARM_STAND_MM` | (300, -50, 50), (300, 50, 50) mm |
| Arm move times | `ARM_MOVE_S`, `ARM_CARRY_S` | 4 s, 6 s |
| Screen frame rates (active, waiting) | `PI_FPS`, `SIM_FPS` | (12, 8), (40, 30) |
| Drink names and order (drink 1 = pump 1) | `gui/menu.py` | Vietnamese Coffee, Pandan Milk Tea, Red Bean Milk Tea |

The arm counts steps from its START pose and has no limit switches: put it in
that pose before starting the program. Its elbow is fixed, so the jaws only reach
points at one distance from the shoulder (`reach_mm()` in `hardware/arm.py`,
about 250 mm); the pickup and stand positions must both sit at that distance. `python3 main.py` refuses to start if
the pickup or stand position is out of the arm's reach, or if the menu and the
drink pumps don't match one to one.

## Wiring

Every part is wired straight to the Pi; there is no GPIO extender. The screen
is not on the 40-pin header (it is shown wirelessly), so its pins are free.

- Range finder (HC-SR04): TRIG **GPIO 5**, ECHO **GPIO 6** through a voltage divider.
- Every stepper is on a DRV8833 (IN1, IN2 = coil A; IN3, IN4 = coil B), run in full steps.
  EEP to 3.3 V, ULT unconnected, VCC 9 V with a 100 µF capacitor.
  - Turntable: IN1-IN4 on **GPIO 23, 27, 22, 26**.
  - Cup screw: IN1-IN4 on **GPIO 20, 21, 16, 13**.
  - Arm base (yaw): IN1-IN4 on **GPIO 10, 11, 18, 19**.
  - Arm shoulder: IN1-IN4 on **GPIO 7, 8, 14, 15**.
  - The arm's elbow has no motor: it is fixed at `ELBOW_DEG` in `hardware/arm.py`.
- Arm claw servo (DS3225): **GPIO 12**.
- Pumps 1-3 on **GPIO 17, 24, 25** (each through a MOSFET or relay board, never
  straight from the Pi).
- Temperature LED on **GPIO 9** through a 330 Ω resistor: on while the MCP9808
  reads above `ROOM_TEMPERATURE_C` (23 °C).
- MCP9808 temperature sensor on I2C (**GPIO 2** SDA, **GPIO 3** SCL), A0-A2 to GND (address 0x18).
- **GPIO 4** is free.
- Turn SPI and the serial console off in `sudo raspi-config` so GPIO 7-11, 14 and 15
  are plain pins, and turn I2C on.
- If a motor turns the wrong way, set its `*_REVERSED` value in `settings.py`.

## Pin table (`python3 pins.py`)

```
NAME       OWNER        GPIO  PURPOSE
SDA        i2c          2     I2C data (MCP9808 temperature)
SCL        i2c          3     I2C clock (MCP9808 temperature)
WAKE_TRIG  wake sensor  5     HC-SR04 trigger (wake + card tap)
WAKE_ECHO  wake sensor  6     HC-SR04 echo (voltage divider!)
ARM_SERVO  arm          12    claw servo signal
TT_IN1     turntable    23    turntable DRV8833 IN1
TT_IN2     turntable    27    turntable DRV8833 IN2
TT_IN3     turntable    22    turntable DRV8833 IN3
TT_IN4     turntable    26    turntable DRV8833 IN4
SCREW_IN1  screw        20    cup screw DRV8833 IN1
SCREW_IN2  screw        21    cup screw DRV8833 IN2
SCREW_IN3  screw        16    cup screw DRV8833 IN3
SCREW_IN4  screw        13    cup screw DRV8833 IN4
BASE_IN1   arm          10    arm base (yaw) DRV8833 IN1
BASE_IN2   arm          11    arm base (yaw) DRV8833 IN2
BASE_IN3   arm          18    arm base (yaw) DRV8833 IN3
BASE_IN4   arm          19    arm base (yaw) DRV8833 IN4
SHLD_IN1   arm          7     arm shoulder DRV8833 IN1
SHLD_IN2   arm          8     arm shoulder DRV8833 IN2
SHLD_IN3   arm          14    arm shoulder DRV8833 IN3
SHLD_IN4   arm          15    arm shoulder DRV8833 IN4
PUMP_1     pumps        17    drink 1 pump enable
PUMP_2     pumps        24    drink 2 pump enable
PUMP_3     pumps        25    drink 3 pump enable
TEMP_LED   temperature  9     LED: on above room temperature
SPARE_4    spare        4     free
```

The GUI is one 480×320 scene (`gui/scene.py`), capped at 12 fps on the Pi (8 fps on
the idle, pay and error screens) so the range finder keeps enough CPU. `--sim` runs
at 40 fps and is shown at ×2.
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
| `hardware/` | one class per real part (turntable, cup screw, pumps, arm, range finder, MCP9808 temperature sensor), plus simulated parts |
| `control/` | wake/sleep rules, card-tap payment, the drink sequence, the temperature LED, the three threads |
| `gui/` | the screen and the bridge that passes thread updates to it |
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

Three background threads do the work. The **temperature thread** reads the
MCP9808 once a second and switches the temperature LED. The **range thread** reads the range finder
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
- **Add a drink:** add it to `gui/menu.py` and its pump's pin to `PUMP_PINS` in
  `pins.py` (the pin table follows). The lanterns re-space themselves, and the
  program won't start if the drinks and pumps don't match.

## First run on the Pi (checklist)

1. `python3 pins.py` → "No duplicate pins", MCP9808 found.
2. With the arm in its START pose, `python3 arm_test.py` and a cup at the pickup point: it should land on the stand.
3. `python3 main.py`, stand within 50 cm → welcome screen.
4. Continue, pick a drink, ORDER, hold a card about 3 cm from the sensor → the drink starts.
5. Check each part in turn: a cup drops, the table turns 90°, the right pump runs, the arm moves the cup. Warm the MCP9808 with a finger: the LED lights above 23 °C.
