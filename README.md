# Tea_Shop: Diddy Kong Instrumentation Co.

Our final project for Scientific Instrumentation (PHYS-351). It's a Raspberry Pi tea station with:
- a stepper-driven turntable
- a liquid dispenser
- a heated plate with a temperature-status LED
- a 3-axis arm (stepper motors) with a servo claw
- a tap-to-pay step that uses an ultrasonic sensor
- a speaker system that plays music for the destination you pick

Our project journal is published with GitHub Pages at <https://donkeykong2026.github.io/Tea_Shop/>, served from `index.html`.

## Repository layout

```
index.html              Project journal website (served by GitHub Pages; keep it at the root)
src/
  music/                Speaker system: destination selector that plays an mp3 per country
  turntable/            Stepper motor control for the turntable
  temperature/          Heating pad, MCP9808 temperature sensor, RGB status LED
  arm/                  3-axis arm: stepper motors for movement, servo for the claw
  payment/              HC-SR04 ultrasonic "tap card to pay" reader
docs/cad/               CAD drawings (PDF)
assets/images/          Images used by the website, plus build and lab photos
archive/                Old website template copies and test files, kept for reference
```

## Subsystems

### Music (`src/music/`)
All three scripts let you choose a country and play that country's mp3 with `mpg123`. The mp3 files are expected in `/home/pi/Downloads/`.
- `country_selector_cli.py`: terminal version that asks you to type a country.
- `country_selector_gui.py`: small Tkinter window with a dropdown menu.
- `country_selector_fullscreen.py`: fullscreen Tkinter touch interface with a button per country. After a country is picked, it shows a "Tap card to pay" screen with a wifi icon. Once the card reader detects a tap, it shows the selection and plays the track. Picking a new country stops the previous track. It needs `src/payment/card_reader.py` and finds it automatically.

### Turntable (`src/turntable/`)
- `stepper_rotate.py`: rotates the turntable stepper (NEMA 17 through a DRV8833 driver). It turns the table 90 degrees, then stops and waits idle. Steps are in place so that when a task finishes (for example, dispensing), the table turns to the next station. Until those functions are complete, the code only rotates the turntable 90 degrees.

### Temperature (`src/temperature/`)
- `heater.py`: drives the heating pads using a 12 W power supply, the Pi, and the DM3 driver. It switches the pads, which are wired in series, on and off.
- `rgb.py`: changes the LED color to show the surrounding temperature: green for cold, yellow for warm, red for hot. It uses a single 4-prong multicolor LED and the MCP9808 temperature sensor.
- `mcp9808_mod.py`: driver class for the MCP9808 sensor. It must stay in the same folder as `rgb.py` so `rgb.py` can import it.

### Arm (`src/arm/`)
- `cup_grab.py`: the only arm code. It moves the base, shoulder and elbow stepper motors (DRV8825 drivers on the MCP23017 extender) to pick up a cup, and opens and closes the claw with the MG90S servo on GPIO 12. Set the cup position at the top of the file.

### Payment (`src/payment/`)
- `card_reader.py`: reads an HC-SR04 ultrasonic sensor and counts a "card tap" when something is held within 10 cm for 3 readings in a row. The fullscreen UI uses it for the pay step. Run it on its own (`python3 card_reader.py`) to print live distances and test the wiring.

| HC-SR04 pin | Raspberry Pi (BCM) |
|---|---|
| VCC | 5V |
| GND | GND |
| TRIG | GPIO 5 |
| ECHO | GPIO 6 **through a voltage divider** (1 kΩ from ECHO to GPIO 6, 2 kΩ from GPIO 6 to GND) |

ECHO outputs 5 V. Without the divider it can damage the Pi's 3.3 V GPIO pins.

### CAD (`docs/cad/`)
- `liquid_dispenser.pdf`: liquid dispenser drawing.
- `gripper_intake.pdf`: gripper intake drawing.

## Pin connections

Pi pins are BCM GPIO numbers. "Header" is the physical pin on the 40-pin header. Taken from `src/master/pins.py`. Run `python3 pins.py` in `src/master/` to print the table and check for pins used twice.

### Raspberry Pi GPIO

| GPIO | Header | Connected to |
|---|---|---|
| 0 | 27 | Do not use (HAT ID EEPROM) |
| 1 | 28 | Do not use (HAT ID EEPROM) |
| 2 | 3 | I2C SDA: MCP9808 temperature sensor, MCP23017 GPIO extender |
| 3 | 5 | I2C SCL: MCP9808 temperature sensor, MCP23017 GPIO extender |
| 4 | 7 | Free: spare for future tap-to-pay HC-SR04 trigger |
| 5 | 29 | HC-SR04 wake sensor TRIG |
| 6 | 31 | HC-SR04 wake sensor ECHO (through the voltage divider) |
| 7 | 26 | Touchscreen SPI0 CE1 (touch chip select) |
| 8 | 24 | Touchscreen SPI0 CE0 (LCD chip select) |
| 9 | 21 | Touchscreen SPI0 MISO |
| 10 | 19 | Touchscreen SPI0 MOSI |
| 11 | 23 | Touchscreen SPI0 SCLK |
| 12 | 32 | 3-axis arm claw servo (MG90S) signal (`src/arm/cup_grab.py`) |
| 13 | 33 | Sugar shaker servo signal (`src/Shaker/Shaker_move.py`) |
| 14 | 8 | Free (UART TX) |
| 15 | 10 | Free (UART RX) |
| 16 | 36 | RGB status LED red |
| 17 | 11 | Touchscreen touch IRQ |
| 18 | 12 | Heating pad driver |
| 19 | 35 | Free: spare for future tap-to-pay HC-SR04 echo |
| 20 | 38 | RGB status LED green |
| 21 | 40 | RGB status LED blue |
| 22 | 15 | Turntable DRV8833 BIN1 |
| 23 | 16 | Turntable DRV8833 AIN1 |
| 24 | 18 | Touchscreen LCD data/command |
| 25 | 22 | Touchscreen LCD reset |
| 26 | 37 | Turntable DRV8833 BIN2 (`src/turntable/stepper_rotate.py`) |
| 27 | 13 | Turntable DRV8833 AIN2 |

### MCP23017 GPIO extender (I2C address 0x20, A0-A2 to ground)

| Pin | Chip pin | Connected to |
|---|---|---|
| GPA0 | 21 | Pour pump/valve enable (placeholder) |
| GPA1 | 22 | Boba dispenser enable (placeholder) |
| GPA2 | 23 | Stir arm enable (placeholder) |
| GPA3-GPA7 | 24-28 | Free |
| GPB0 | 1 | 3-axis arm base DRV8825 STEP |
| GPB1 | 2 | 3-axis arm shoulder DRV8825 STEP |
| GPB2 | 3 | 3-axis arm elbow DRV8825 STEP |
| GPB3 | 4 | 3-axis arm base DRV8825 DIR |
| GPB4 | 5 | 3-axis arm shoulder DRV8825 DIR |
| GPB5 | 6 | 3-axis arm elbow DRV8825 DIR |
| GPB6-GPB7 | 7-8 | Free |

### I2C addresses

| Address | Device |
|---|---|
| 0x18 | MCP9808 temperature sensor |
| 0x20 | MCP23017 GPIO extender |

## Running code on the Pi
Run scripts from their own folder so local imports resolve:
```bash
cd src/temperature
python3 rgb.py
```
Dependencies: `RPi.GPIO`, `gpiozero`, `smbus2`, `tkinter`, and the `mpg123` command-line player.

## Renamed files
When the repo was reorganized, files moved as follows:

| Old name | New location |
|---|---|
| `musicwithstyle.py` | `src/music/country_selector_cli.py` |
| `vibecode.py` | `src/music/country_selector_gui.py` |
| `vibescode.py` | `src/music/country_selector_fullscreen.py` |
| `stepperrotate.py` | `src/turntable/stepper_rotate.py` |
| `HEATER.PY` | `src/temperature/heater.py` |
| `RGB.py` | `src/temperature/rgb.py` |
| `mcp9808_mod (1).py` | `src/temperature/mcp9808_mod.py` |
| `claw.py` | Removed, replaced by `src/arm/cup_grab.py` |
| `Diddy_Liquid_Dispenser (1).pdf` | `docs/cad/liquid_dispenser.pdf` |
| `GRIPPER INTAKE (1).pdf` | `docs/cad/gripper_intake.pdf` |
| `Diddy_Kong.png` | `assets/images/diddy-kong.png` |
| `Didylogo.jpg` | `assets/images/diddy-logo.jpg` |
| `StepperMotorNema17_2.png` | `assets/images/stepper-motor-nema17.png` |
| `Screenshot 2026-11-02 154707(1).png` | `assets/images/circuit-diagram.png` |
| `Screenshot 2026-11-03 015238.png` | `assets/images/chalkboard-design-notes.png` |
| `IMG_7697 (1).jpeg` | `assets/images/lab-bench-wiring.jpg` |
| `IMG_7698 (1).jpeg` | `assets/images/cad-modeling.jpg` |
| `IMG_9211 (1).jpeg` | `assets/images/3d-printed-gripper-parts.jpg` |
| `IMG_9225 (1).PNG` | `assets/images/pi-breadboard-circuit.png` |
| `DiddyKongWeb`, `Classes/.../dk_jungle_journal.html`, `Classes/.../README.md` | `archive/old-website/` |
| `demo` | `archive/demo.txt` |

When you add an image to the website, put it in `assets/images/` and reference it as `src="assets/images/<name>"`. GitHub Pages is case-sensitive, so the filename must match exactly.

## Weekly updates

**Week 1:** `vibescode.py`, `vibecode.py` and `musicwithstyle.py` are the music code for the output setup. They are now in `src/music/`.

**Week 2:** Added `stepperrotate.py`, `RGB.py`, `mcp9808_mod.py`, `HEATER.py` and `claw.py`. They are now in `src/turntable/` and `src/temperature/`, described above. `claw.py` was later replaced by `src/arm/cup_grab.py`.
