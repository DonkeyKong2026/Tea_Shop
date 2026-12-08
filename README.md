# Tea_Shop: Diddy Kong Instrumentation Co.

Our final project for Scientific Instrumentation (PHYS-351). It's a Raspberry Pi milk tea machine. A customer walks up, picks one of three drinks on the screen, and pays by tapping a card on the range finder. The machine then drops a cup with the screw dispenser, turns it to the pumps on the turntable, pours the drink, and the 2-axis arm carries the cup to the stand.

Our project journal is published with GitHub Pages at <https://donkeykong2026.github.io/Tea_Shop/>, served from `index.html`.

## Repository layout

```
index.html              Project journal website (served by GitHub Pages; keep it at the root)
src/tea_shop/           The program that runs the machine (see src/tea_shop/README.md)
docs/cad/               CAD drawings (PDF)
assets/images/          Images used by the website
```

## How it works

1. **Wake:** the HC-SR04 range finder sees someone within 50 cm, and the screen shows a welcome screen.
2. **Order:** Continue opens the menu; the customer taps one of three drinks, then ORDER.
3. **Pay:** the screen asks for a card. Holding a card within 5 cm of the same range finder for three readings counts as paying (Cancel, or 60 s without a tap, returns to the menu).
4. **Make:** the cup screw drops a cup, the turntable turns a quarter turn to the pumps, the chosen drink's pump (1-3) runs.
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

Every part is wired straight to the Pi (there is no GPIO extender and no touchscreen on the header). All 26 usable pins are taken except GPIO 4.

### Raspberry Pi GPIO

| GPIO | Header | Connected to |
|---|---|---|
| 0 | 27 | Do not use (HAT ID EEPROM) |
| 1 | 28 | Do not use (HAT ID EEPROM) |
| 2 | 3 | I2C SDA: MCP9808 temperature sensor |
| 3 | 5 | I2C SCL: MCP9808 temperature sensor |
| 4 | 7 | Free |
| 5 | 29 | HC-SR04 range finder TRIG (wake + card tap) |
| 6 | 31 | HC-SR04 range finder ECHO (through the voltage divider) |
| 7 | 26 | Arm shoulder DRV8833 IN1 |
| 8 | 24 | Arm shoulder DRV8833 IN2 |
| 9 | 21 | Temperature LED (on above 23 °C), through a 330 Ω resistor to ground |
| 10 | 19 | Arm base DRV8833 IN1 |
| 11 | 23 | Arm base DRV8833 IN2 |
| 12 | 32 | Arm claw servo (DS3225) signal |
| 13 | 33 | Cup screw DRV8833 IN4 |
| 14 | 8 | Arm shoulder DRV8833 IN3 |
| 15 | 10 | Arm shoulder DRV8833 IN4 |
| 16 | 36 | Cup screw DRV8833 IN3 |
| 17 | 11 | Pump 1 (drink 1) enable |
| 18 | 12 | Arm base DRV8833 IN3 |
| 19 | 35 | Arm base DRV8833 IN4 |
| 20 | 38 | Cup screw DRV8833 IN1 |
| 21 | 40 | Cup screw DRV8833 IN2 |
| 22 | 15 | Turntable DRV8833 IN3 |
| 23 | 16 | Turntable DRV8833 IN1 |
| 24 | 18 | Pump 2 (drink 2) enable |
| 25 | 22 | Pump 3 (drink 3) enable |
| 26 | 37 | Turntable DRV8833 IN4 |
| 27 | 13 | Turntable DRV8833 IN2 |

While the Pi boots, GPIO 2-8 float high and GPIO 9-27 float low. The pumps and the LED are on pins that start low, so nothing switches on at boot, and each stepper coil's two inputs start at the same level (both low = off, both high = brake), so no coil is powered before the program starts.

Turn SPI and the serial console off (`sudo raspi-config` → Interface Options), so GPIO 7-11, 14 and 15 work as plain pins. Turn I2C on.

### DRV8833 stepper drivers (all four)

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
supply - and Pi ground, orange/white to GPIO 12. Each pump is switched through a
MOSFET or relay board, never straight from a Pi pin.

### MCP9808 temperature sensor

| MCP9808 pin | Connected to |
|---|---|
| VDD | Pi 3V3 (header 1) |
| GND | Pi ground (header 6) |
| SDA | GPIO 2 (header 3) |
| SCL | GPIO 3 (header 5) |
| A0, A1, A2 | Ground (address 0x18) |

The program reads it once a second and lights the LED on GPIO 9 while it reads above 23 °C (`ROOM_TEMPERATURE_C` in `settings.py`). LED: GPIO 9 → 330 Ω resistor → LED long leg (anode); short leg (cathode) → ground.

### I2C addresses

| Address | Device |
|---|---|
| 0x18 | MCP9808 temperature sensor |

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
