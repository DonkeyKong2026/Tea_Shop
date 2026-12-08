# Tea_Shop: Diddy Kong Instrumentation Co.

Our final project for Scientific Instrumentation (PHYS-351). It's a Raspberry Pi tea station with:
- a touchscreen that wakes when someone walks up
- a stepper-driven turntable
- a liquid dispenser
- a 3-axis arm (stepper motors) with a servo claw
- a tap-to-pay step that uses an ultrasonic sensor

Our project journal is published with GitHub Pages at <https://donkeykong2026.github.io/Tea_Shop/>, served from `index.html`.

## Repository layout

```
index.html              Project journal website (served by GitHub Pages; keep it at the root)
src/
  master/               Main program: touchscreen, wake sensor, turntable, pour, drink sequence
  arm/                  3-axis arm: stepper motors for movement, servo for the claw
  payment/              HC-SR04 ultrasonic "tap card to pay" reader
docs/cad/               CAD drawings (PDF)
assets/images/          Images used by the website
```

## Subsystems

### Master controller (`src/master/`)
One program that runs the machine from the touchscreen: it wakes when someone walks up, takes the order, and runs the turntable and pour sequence. See `src/master/README.md`.

### Arm (`src/arm/`)
- `cup_grab.py`: the only arm code. It moves the base, shoulder and elbow stepper motors (DRV8825 drivers on the MCP23017 extender) to pick up a cup, and opens and closes the claw with the MG90S servo on GPIO 12. Set the cup position at the top of the file.

### Payment (`src/payment/`)
- `card_reader.py`: reads an HC-SR04 ultrasonic sensor and counts a "card tap" when something is held within 10 cm for 3 readings in a row. It is not connected to the main program yet. Run it on its own (`python3 card_reader.py`) to print live distances and test the wiring.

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
| 2 | 3 | I2C SDA: MCP23017 GPIO extender |
| 3 | 5 | I2C SCL: MCP23017 GPIO extender |
| 4 | 7 | Free: spare for future tap-to-pay HC-SR04 trigger |
| 5 | 29 | HC-SR04 wake sensor TRIG |
| 6 | 31 | HC-SR04 wake sensor ECHO (through the voltage divider) |
| 7 | 26 | Touchscreen SPI0 CE1 (touch chip select) |
| 8 | 24 | Touchscreen SPI0 CE0 (LCD chip select) |
| 9 | 21 | Touchscreen SPI0 MISO |
| 10 | 19 | Touchscreen SPI0 MOSI |
| 11 | 23 | Touchscreen SPI0 SCLK |
| 12 | 32 | 3-axis arm claw servo (MG90S) signal (`src/arm/cup_grab.py`) |
| 13 | 33 | Free |
| 14 | 8 | Free (UART TX) |
| 15 | 10 | Free (UART RX) |
| 16 | 36 | Free |
| 17 | 11 | Touchscreen touch IRQ |
| 18 | 12 | Free |
| 19 | 35 | Free: spare for future tap-to-pay HC-SR04 echo |
| 20 | 38 | Free |
| 21 | 40 | Free |
| 22 | 15 | Turntable DRV8833 BIN1 |
| 23 | 16 | Turntable DRV8833 AIN1 |
| 24 | 18 | Touchscreen LCD data/command |
| 25 | 22 | Touchscreen LCD reset |
| 26 | 37 | Turntable DRV8833 BIN2 |
| 27 | 13 | Turntable DRV8833 AIN2 |

### MCP23017 GPIO extender (I2C address 0x20, A0-A2 to ground)

| Pin | Chip pin | Connected to |
|---|---|---|
| GPA0 | 21 | Pour pump/valve enable (placeholder) |
| GPA1-GPA7 | 22-28 | Free |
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
| 0x20 | MCP23017 GPIO extender |

## Running code on the Pi
Run scripts from their own folder so local imports resolve:
```bash
cd src/master
python3 main.py
```
Dependencies: `RPi.GPIO`, `smbus2` and `PySide6` (see `src/master/README.md`).

## Website images
When you add an image to the website, put it in `assets/images/` and reference it as `src="assets/images/<name>"`. GitHub Pages is case-sensitive, so the filename must match exactly.

## Weekly updates

**Week 1:** Music code for the speaker system (since removed).

**Week 2:** Turntable, heater, RGB LED and claw scripts. The turntable code now lives in `src/master/`, the claw was replaced by `src/arm/cup_grab.py`, and the heater and LED were removed.
