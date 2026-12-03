# Master controller (`src/master/`)

One program that runs the whole boba machine from the touchscreen: wakes when
someone walks up, keeps the tea at temperature, takes the order, and runs the
turntable → pour → boba + sugar → stir → serve sequence.

Design: `docs/superpowers/specs/2026-11-29-master-controller-design.md`

## Run it

```bash
cd src/master
python3 pins.py          # once, after wiring: pin table + I2C check
python3 main.py          # on the Pi
python3 main.py --sim    # anywhere (Windows too): press P to walk up / walk away
python3 -m pytest -q     # tests, no Pi needed
```

Esc quits and turns everything off.

Install: `pip install PySide6 smbus2 pytest`. RPi.GPIO is already on the Pi;
on a Pi 5 also `pip install rpi-lgpio`. Enable I2C with `sudo raspi-config`.

## Wiring changes from the old scripts

The 3.5-inch SPI touchscreen sits on the 40-pin header and uses GPIO 7–11 (SPI0),
17 (touch IRQ), 24 (LCD data/command) and 25 (LCD reset). Everything else connects
through a stacking header / pin extender.

- Wake sensor TRIG: GPIO 23 → **GPIO 5**; ECHO: GPIO 24 → **GPIO 6** (keep the voltage divider).
- Stepper BIN2: GPIO 17 → **GPIO 26** (AIN1 23, AIN2 27, BIN1 22 unchanged).
- Spare pins for a future tap-to-pay HC-SR04: **GPIO 4 / 19**.
- Sugar shaker servo: GPIO 18 → **GPIO 13**.
- RGB LED: **GPIO 16 / 20 / 21** (red / green / blue).
- MCP23017 on the I2C bus with A0–A2 to GND (address 0x20). Pour = GPA0, boba = GPA1, arm = GPA2.
- Heater stays on GPIO 18. If high turns it **off**, set `HEATER_ACTIVE_HIGH = False` in `pins.py`.

## Pin table (`python3 pins.py`)

```
NAME       OWNER        LOCATION   PURPOSE
SDA        i2c          PI 2       I2C data (MCP9808, MCP23017)
SCL        i2c          PI 3       I2C clock (MCP9808, MCP23017)
AIN1       stepper      PI 23      turntable coil A+
AIN2       stepper      PI 27      turntable coil A-
BIN1       stepper      PI 22      turntable coil B+
BIN2       stepper      PI 26      turntable coil B-
WAKE_TRIG  wake sensor  PI 5       HC-SR04 trigger
WAKE_ECHO  wake sensor  PI 6       HC-SR04 echo (voltage divider!)
HEATER     heater       PI 18      heating pad driver
SHAKER     shaker       PI 13      sugar shaker servo
RGB_R      rgb          PI 16      status LED red
RGB_G      rgb          PI 20      status LED green
RGB_B      rgb          PI 21      status LED blue
SPARE_4    spare        PI 4       tap-to-pay HC-SR04 trigger (future)
SPARE_19   spare        PI 19      tap-to-pay HC-SR04 echo (future)
ARM_SERVO  3-axis arm   PI 12      gripper servo
POUR       pour         MCP GPA0   pour pump/valve enable
BOBA       boba         MCP GPA1   boba dispenser enable
ARM        arm          MCP GPA2   stir arm enable
ARM_STEP_B 3-axis arm   MCP GPB0   base DRV8825 STEP
ARM_STEP_S 3-axis arm   MCP GPB1   shoulder DRV8825 STEP
ARM_STEP_E 3-axis arm   MCP GPB2   elbow DRV8825 STEP
ARM_DIR_B  3-axis arm   MCP GPB3   base DRV8825 DIR
ARM_DIR_S  3-axis arm   MCP GPB4   shoulder DRV8825 DIR
ARM_DIR_E  3-axis arm   MCP GPB5   elbow DRV8825 DIR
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
3. `sudo apt install fonts-noto-cjk` (kanji) and `pip install rpi-lgpio` (Pi 5 GPIO).
4. `python3 main.py`. If the window doesn't land on the small screen, run
   `QT_QPA_PLATFORM=linuxfb:fb=/dev/fb1 python3 main.py`.
5. Calibrate the touch (`xinput_calibrator`, or the overlay's `swapxy`/`invx`/`invy`
   parameters), then check that tapping each lantern selects that lantern.
6. Walk up 5 times during the idle loop: each should wake within about 1 s. If not,
   lower the idle frame rate in `gui/scene.py` (`IDLE_FPS`) or set `MAX_EMBERS = 0`.

The GUI is one 480×320 scene (`gui/scene.py`), capped at 12 fps (8 fps on the idle
and heating screens). In `--sim` it is shown at ×2. All art is drawn in code; a PNG
named `backdrop.png`, `lantern.png` or `cup.png` in `gui/assets/` replaces the drawn
version if present. Teas live in `gui/menu.py`.

## How it fits together

| Folder | What's in it |
|---|---|
| `pins.py` | every pin, in one place |
| `interfaces.py` | the small interfaces every part uses (`Switch`, `Rotator`, `Mover`, `Step`, ...) |
| `hardware/` | one class per real part, plus placeholders and simulated parts |
| `control/` | temperature rules, wake/sleep rules, the drink sequence, the three threads |
| `gui/` | the touchscreen and the bridge that passes thread updates to it |
| `main.py` | builds the parts and connects everything |

Every movement returns `True` when it's finished; the sequence only moves on after it does.

## Adding the real stirring arm (or any new station)

1. Write a class in `hardware/` with `move()` that returns `True` when done.
2. In `main.py` `build_real`, replace the arm's `PlaceholderMover` with it.

To add a whole new station (payment, music), write a `Step` class
(`name` + `run(drink) -> True`) and add it to `build_default_steps` in
`control/drink_sequence.py`.

## First run on the Pi (checklist)

1. `python3 pins.py` → "No duplicate pins", MCP23017 found, MCP9808 found.
2. `python3 main.py`, walk up → screen wakes.
3. Check the light colour and heater against the temperature (red < 50 °F, yellow 50–90, green ≥ 90; heater off at 100 °F).
4. Order a drink: four quarter turns, shaker motion, GPA0/GPA1/GPA2 switch on in turn (LED or meter).
5. Confirm the heater is really on when the program says so; flip `HEATER_ACTIVE_HIGH` if not.
