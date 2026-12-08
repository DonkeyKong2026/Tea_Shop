# Tea_Shop: Diddy Kong Instrumentation Co.

Our final project for Scientific Instrumentation (PHYS-351). It's a Raspberry Pi milk tea machine. A customer walks up, picks one of three drinks on the touchscreen, and pays by tapping a card on the range finder. The machine then drops a cup with the screw dispenser, turns it to the pumps on the turntable, pours the drink and milk, and the 3-axis arm carries the cup to the stand.

Our project journal is published with GitHub Pages at <https://donkeykong2026.github.io/Tea_Shop/>, served from `index.html`.

## Repository layout

```
index.html              Project journal website (served by GitHub Pages; keep it at the root)
src/tea_shop/           The program that runs the machine (see src/tea_shop/README.md)
docs/cad/               CAD drawings (PDF)
assets/images/          Images used by the website
```

## How it works

1. **Wake:** the HC-SR04 range finder sees someone within 50 cm, and the touchscreen shows a welcome screen.
2. **Order:** Continue opens the menu; the customer taps one of three drinks, then ORDER.
3. **Pay:** the screen asks for a card. Holding a card within 5 cm of the same range finder for three readings counts as paying (Cancel, or 60 s without a tap, returns to the menu).
4. **Make:** the cup screw drops a cup, the turntable turns a quarter turn to the pumps, the chosen drink's pump (1-3) runs, then the milk pump (4).
5. **Serve:** the arm picks the cup up from the turntable and sets it down on the stand.

## HC-SR04 wiring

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

Pi pins are BCM GPIO numbers. "Header" is the physical pin on the 40-pin header. Taken from `src/tea_shop/pins.py`. Run `python3 pins.py` in `src/tea_shop/` to print the table and check for pins used twice.

### Raspberry Pi GPIO

| GPIO | Header | Connected to |
|---|---|---|
| 0 | 27 | Do not use (HAT ID EEPROM) |
| 1 | 28 | Do not use (HAT ID EEPROM) |
| 2 | 3 | I2C SDA: MCP23017 GPIO extender |
| 3 | 5 | I2C SCL: MCP23017 GPIO extender |
| 4 | 7 | Free: optional second HC-SR04 for card taps (trigger) |
| 5 | 29 | HC-SR04 range finder TRIG (wake + card tap) |
| 6 | 31 | HC-SR04 range finder ECHO (through the voltage divider) |
| 7 | 26 | Touchscreen SPI0 CE1 (touch chip select) |
| 8 | 24 | Touchscreen SPI0 CE0 (LCD chip select) |
| 9 | 21 | Touchscreen SPI0 MISO |
| 10 | 19 | Touchscreen SPI0 MOSI |
| 11 | 23 | Touchscreen SPI0 SCLK |
| 12 | 32 | 3-axis arm claw servo (DS3225) signal |
| 13 | 33 | Cup screw DRV8833 IN4 |
| 14 | 8 | Free (UART TX) |
| 15 | 10 | Free (UART RX) |
| 16 | 36 | Cup screw DRV8833 IN3 |
| 17 | 11 | Touchscreen touch IRQ |
| 18 | 12 | Free |
| 19 | 35 | Free: optional second HC-SR04 for card taps (echo, through a divider) |
| 20 | 38 | Cup screw DRV8833 IN1 |
| 21 | 40 | Cup screw DRV8833 IN2 |
| 22 | 15 | Turntable DRV8833 IN3 |
| 23 | 16 | Turntable DRV8833 IN1 |
| 24 | 18 | Touchscreen LCD data/command |
| 25 | 22 | Touchscreen LCD reset |
| 26 | 37 | Turntable DRV8833 IN4 |
| 27 | 13 | Turntable DRV8833 IN2 |

### MCP23017 GPIO extender (I2C address 0x20, A0-A2 to ground)

| Pin | Chip pin | Connected to |
|---|---|---|
| GPA0-GPA3 | 21-24 | 3-axis arm base (yaw) DRV8833 IN1-IN4 |
| GPA4-GPA7 | 25-28 | 3-axis arm shoulder DRV8833 IN1-IN4 |
| GPB0-GPB3 | 1-4 | 3-axis arm elbow DRV8833 IN1-IN4 |
| GPB4 | 5 | Pump 1 (drink 1) enable |
| GPB5 | 6 | Pump 2 (drink 2) enable |
| GPB6 | 7 | Pump 3 (drink 3) enable |
| GPB7 | 8 | Pump 4 (milk) enable |

MCP23017 power and address: VDD (9) and RESET (18) to Pi 3V3 (header 1); VSS (10)
and A0-A2 (15-17) to Pi ground (header 6); SDA (13) to GPIO 2, SCL (12) to GPIO 3.

### DRV8833 stepper drivers (all five)

| DRV8833 pin | Connected to |
|---|---|
| VCC | Motor supply + (9 V, no more than 10.8 V) |
| GND | Motor supply -, and Pi ground |
| EEP | Pi 3V3 (header 1) |
| ULT | Not connected |
| OUT1, OUT2 | One coil of the stepper |
| OUT3, OUT4 | The other coil of the stepper |
| 100 µF capacitor | + leg to VCC, - leg to GND |

The claw servo's red wire goes to the servo supply +, brown/black to the servo
supply - and Pi ground, orange/white to GPIO 12.

### I2C addresses

| Address | Device |
|---|---|
| 0x20 | MCP23017 GPIO extender |

## Running code on the Pi
Run scripts from their own folder so local imports resolve:
```bash
cd src/tea_shop
python3 main.py
```
Dependencies: `RPi.GPIO`, `smbus2` and `PySide6` (see `src/tea_shop/README.md`).

## Website images
When you add an image to the website, put it in `assets/images/` and reference it as `src="assets/images/<name>"`. GitHub Pages is case-sensitive, so the filename must match exactly.

## Weekly updates

**Week 1:** Music code for the speaker system (since removed).

**Week 2:** Turntable, heater, RGB LED and claw scripts. The turntable code now lives in `src/tea_shop/`, the claw was replaced by the arm code in `src/tea_shop/hardware/arm.py` (test it with `src/tea_shop/arm_test.py`), and the heater and LED were removed.
