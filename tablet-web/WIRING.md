# Tea Shop: Pi 5 wiring (Final-Demo hardware, tablet display)

Pi pins are written as **BCM GPIO (physical header pin)**. MCP23017 pins are written as **GPAx/GPBx (chip pin)** for the 28-pin DIP. **[rec]** marks a standard recommendation; it is not in the repo.

The display is the Galaxy tablet over Wi-Fi (`python3 main_web.py`), so nothing is wired for a screen. Section 8 lists the pins to leave free.

## 0. What changed from the old tablet-web wiring

| Part | Old | Final-Demo | Action |
|---|---|---|---|
| HC-SR04 TRIG | GPIO 25 (pin 22) | **GPIO 5 (pin 29)** | Move |
| HC-SR04 ECHO | GPIO 24 (pin 18) | **GPIO 6 (pin 31)**, still through the divider | Move |
| Turntable AIN1 / AIN2 / BIN1 | 23 / 27 / 22 | 23 / 27 / 22 | No change |
| Turntable BIN2 | GPIO 17 (pin 11) | **GPIO 26 (pin 37)** | Move |
| Heater | GPIO 18 | **GPIO 18** (back in, see §7b) | No change |
| Sugar shaker servo | GPIO 13 | not used | Unplug |
| RGB LED | GPIO 16 / 20 / 21 | **one red LED on GPIO 16** (see §7b) | Keep red on 16; take green/blue off 20/21 (now the boba dispenser) |
| MCP GPA0 / GPA1 / GPA2 | pour / boba / arm | arm base DRV8833 | The one pump is on GPIO 7; the MCP now only drives the arm's three DRV8833s |
| MCP9808 temperature sensor (I2C 0x18) | on I2C | on I2C (back in, see §7b) | No change |

New parts: boba dispenser DRV8833 (GPIO 20/21/24/25), claw servo (GPIO 12), the drink pump (GPIO 7), three DRV8833 arm drivers (MCP GPA0-GPB3), and the boba-station HC-SR04 (GPIO 4/17).

## 1. Power and ground (read first)

| Rail | Feeds | Must NOT feed |
|---|---|---|
| Pi USB-C 5 V supply | the Pi only | — |
| Pi 3.3 V (pins 1, 17) | MCP23017 VDD/RESET | any motor, pump or servo |
| Pi 5 V (pins 2, 4) | HC-SR04 VCC only | servo [rec], motors, pumps |
| Arm stepper supply [rec: ≤10 V, matched to the motors, ≥2 A] | the three arm DRV8833s (VM) | anything over 10.8 V (the DRV8833 limit) |
| Turntable supply [rec: ≤10 V, matched to the motor] | DRV8833 VM | — |
| Pump supply [rec: the pump's rated voltage] | the drink pump, through its IRL640A | — |
| Servo 5 V [rec: separate buck/BEC, ≥1 A] | MG90S claw | — |

- **Use one common ground.** Pi GND, MCP23017 VSS, every driver's logic GND and every supply's minus terminal all connect together. `arm.py` requires driver and servo grounds to be shared with the Pi.
- Pi GND pins: 6, 9, 14, 20, 25, 30, 34, 39.
- **Never plug or unplug a stepper motor while its driver is powered.** That kills DRV8833 chips.
- Power-up order [rec]: Pi first, then start the program, then the motor and pump supplies. Power down in reverse.

## 2. MCP23017 pin extender (I2C 0x20)

All 16 pins are outputs, and they are active-high: `on()` sets the pin HIGH.

| Chip pin | Signal | Goes to |
|---|---|---|
| 9 VDD | power | **3.3 V** (pin 1 or 17). Not 5 V |
| 10 VSS | ground | GND |
| 12 SCL | I2C clock | **GPIO 3 (pin 5)** |
| 13 SDA | I2C data | **GPIO 2 (pin 3)** |
| 15/16/17 A0/A1/A2 | address | **all to GND** (gives address 0x20) |
| 18 RESET | active-low reset | **3.3 V** (direct, or through 10 kΩ) |
| 21 / 22 / 23 / 24 GPA0-3 | arm base | base DRV8833 AIN1 / AIN2 / BIN1 / BIN2 |
| 25 / 26 / 27 / 28 GPA4-7 | arm shoulder | shoulder DRV8833 AIN1 / AIN2 / BIN1 / BIN2 |
| 1 / 2 / 3 / 4 GPB0-3 | arm elbow | elbow DRV8833 AIN1 / AIN2 / BIN1 / BIN2 |

- [rec] Put a 0.1 µF capacitor across VDD and VSS, right at the chip.
- The Pi already has I2C pull-ups, so you don't need extra ones.
- **Check:** enable I2C in `sudo raspi-config`. Then `i2cdetect -y 1` should show `20`, and `python3 pins.py --check` should print `MCP23017 found at 0x20`.

## 3. HC-SR04 range finder (wake and card tap)

`CARD_SENSOR_PINS = None`, so this one sensor does both jobs:
- **Wake:** under 0.50 m for 5 readings in a row.
- **Card tap:** under 0.05 m for 3 readings in a row.

| HC-SR04 | Goes to |
|---|---|
| VCC | 5 V (pin 2 or 4) |
| GND | GND |
| TRIG | **GPIO 5 (pin 29)** |
| ECHO | **1 kΩ** in series to **GPIO 6 (pin 31)**, with **2 kΩ** from GPIO 6 to GND |

ECHO puts out 5 V, so the divider is required to protect the Pi.

### 3b. Boba-station HC-SR04 (stops the turntable on the cup)

| HC-SR04 | Goes to |
|---|---|
| VCC | 5 V (pin 2 or 4) |
| GND | GND |
| TRIG | **GPIO 4 (pin 7)** |
| ECHO | 1 kΩ in series to **GPIO 17 (pin 11)**, plus 2 kΩ from GPIO 17 to GND |

Aim it at the spot where the cup should stop at the boba station. During the turn the table does `TURN_FAST_STEPS` (40, 72°) at full speed, then one step at a time with a ping between steps, and stops once the sensor reads `CUP_TARGET_M` ± `CUP_TOLERANCE_M` twice in a row. No cup by `TURN_MAX_STEPS` (65, 117°): it stops and the drink fails.

**Tune it:**
1. `python3 bench.py cup` with a cup sitting at the boba station: read the distance, put it in `CUP_TARGET_M` in `settings.py`.
2. `python3 bench.py guided` from the pump station: prints every ping and the step count it stopped at.
3. Stops early (cup at the edge of the beam)? Raise `TURN_EXTRA_STEPS`. Never stops? Check the distance and widen `CUP_TOLERANCE_M`.

Aim it away from the wake sensor so the two don't hear each other's pings.

## 4. Turntable: NEMA 17 on a DRV8833

A quarter turn is 50 full steps at 30 rpm. **All coils switch off after every turn**, so the table has no holding torque between drinks.

| DRV8833 | Goes to |
|---|---|
| AIN1 / AIN2 | **GPIO 23 (pin 16)** / **GPIO 27 (pin 13)** |
| BIN1 / BIN2 | **GPIO 22 (pin 15)** / **GPIO 26 (pin 37)** |
| VM | turntable supply, **2.7-10.8 V** [rec: 100 µF across VM/GND] |
| GND | common GND |
| nSLEEP/EEP | 3.3 V, if the board doesn't already pull it high |
| AOUT1/2, BOUT1/2 | coil A, coil B (each pair reads a few Ω on a meter) |

- **The DRV8833 has no current limit.** [rec] Choose VM so that VM ÷ coil resistance stays at or below the motor's rated current, and under about 1.2 A per channel. The chip should stay cool enough to touch.

**Test:** `python3 bench.py turntable` should turn the table 90°. If it buzzes without turning, the coil pairs are wrong: swap AOUT1 and AOUT2. If it turns the wrong way, swap the two wires of one coil.

## 5. Boba dispenser: stepper on a second DRV8833

Same kind of board as the turntable. One serving is `BOBA_STEPS` = 200 full steps (one turn of a 1.8° motor) at `BOBA_RPM` = 30, about 2 s; tune both in `settings.py`. The coils switch off after each serving.

| DRV8833 | Goes to |
|---|---|
| AIN1 | **GPIO 20 (pin 38)** |
| AIN2 | **GPIO 21 (pin 40)** |
| BIN1 | **GPIO 24 (pin 18)** |
| BIN2 | **GPIO 25 (pin 22)** |
| SLP / nSLEEP | 3.3 V, if the board doesn't already pull it high |
| VM | motor supply, **10.8 V max** (can share the turntable's supply) [rec: 100 µF across VM/GND] |
| GND | motor supply − and Pi GND |
| AOUT1 / AOUT2 | motor coil A |
| BOUT1 / BOUT2 | motor coil B |

GPIO 24 and 25 were held for the 3.5-inch screen, which the tablet replaced.

**Test:** `python3 bench.py boba` runs one serving. Buzzes without turning → swap AOUT1/AOUT2. Wrong direction → swap one coil's two wires. Too much or too little boba → change `BOBA_STEPS`.

## 6. 3-axis arm with the claw: 3× DRV8833 on the MCP, claw servo on the Pi

This is the team's claw code (`src/arm/cup_grab.py` on Final-Demo), now `hardware/arm.py`. Each joint is a stepper on its own DRV8833, driven in full steps straight from four MCP outputs. Gearing in the code: 3:1 base, 4:1 shoulder and elbow.

| DRV8833 pin | Base | Shoulder | Elbow |
|---|---|---|---|
| AIN1 | GPA0 (chip 21) | GPA4 (chip 25) | GPB0 (chip 1) |
| AIN2 | GPA1 (chip 22) | GPA5 (chip 26) | GPB1 (chip 2) |
| BIN1 | GPA2 (chip 23) | GPA6 (chip 27) | GPB2 (chip 3) |
| BIN2 | GPA3 (chip 24) | GPA7 (chip 28) | GPB3 (chip 4) |
| SLP (nSLEEP) | 3.3 V | 3.3 V | 3.3 V |
| VM | arm stepper supply (≤10.8 V) + 100 µF [rec] | same | same |
| GND | common ground | same | same |
| AOUT1/AOUT2, BOUT1/BOUT2 | motor coil A, coil B | same | same |

**Claw servo (MG90S):**

| Wire | Goes to |
|---|---|
| Signal | **GPIO 12 (pin 32)**. It has to be on the Pi because the MCP has no PWM |
| V+ | 5 V from a separate supply [rec] |
| GND | servo supply minus **and** Pi GND |

The claw is closed at 0° and open at 25°.

What the code implies about the arm:
- **No limit switches.** The arm counts steps from its start pose (`ARM_START_DEG`): base straight ahead, shoulder 65.7°, forearm −70.2° (wrist about 100 mm in front of the shoulder and 10 mm up), jaws open. Put it there by hand before **every** run, including after a crash or Ctrl+C.
- One delivery: a half-ellipse path out to the cup at the boba station (`ARM_PICKUP_MM`, measured from the arm base: x forward, y right, z surface), close, lift 30 mm, turn the base 90° right, hold 3 s, open, back to the start pose. The paths and joint limits come from the team's latest `cup_grab.py`. All in `settings.py` (`ARM_*`). **`ARM_PICKUP_MM` is the teammate's test position until you measure the boba station.**
- After a delivery the coils stay on so the arm holds its start pose between drinks (the motors get warm). They switch off when the program stops, and the arm goes limp.
- If a joint turns the wrong way, power off and swap one coil's two wires on that motor.
- [rec] Add `dtparam=i2c_arm_baudrate=400000` to `/boot/firmware/config.txt` so the step writes over I2C keep up.

**Tests:**
1. `python3 bench.py claw`: it should open, then close.
2. `python3 bench.py arm` (same as `python3 arm_test.py`). It prints the joint angles of each pose, waits for Enter, does one delivery, then waits for Enter before letting the arm go limp. Do the first run with no cup and a hand on the stepper supply switch, then with a cup at the boba station.

## 7. The drink pump (one pump, every drink)

Every order pours from this one pump; the lantern chosen on the tablet only changes what the screen shows.

| From | To |
|---|---|
| GPIO 7 (pin 26) | 1 kΩ → IRL640A **Gate** (left leg, writing facing you) |
| IRL640A Gate | 100 kΩ → GND (keeps the pump off at boot) |
| Pump supply + | pump + |
| pump − | IRL640A **Drain** (middle leg) |
| IRL640A **Source** (right leg) | GND |
| Pump supply − | Pi GND (required) |
| Diode (1N4007/1N5819) | across the pump, stripe to pump + |

**Test:** `python3 bench.py pump` with water: it runs for `PUMP_SECONDS` (3 s) and stops.

## 7b. Tea temperature: MCP9808 sensor, heating pad, red LED

These three run together: every second the sensor is read, the red LED is on from room
temperature up (`ROOM_F` = 73.4 °F / 23 °C, same as the team's Final-Demo), and the heater
turns on below 90 °F and off at 100 °F (values in `settings.py`). It doesn't need the MCP23017.

**MCP9808 (bare 8-pin chip, I2C address 0x18):**

| MCP9808 pin | Goes to |
|---|---|
| 1 SDA | GPIO 2 (pin 3), shared with the MCP23017 |
| 2 SCL | GPIO 3 (pin 5), shared with the MCP23017 |
| 3 ALERT | leave open |
| 4 GND | GND |
| 5, 6, 7 (A2, A1, A0) | GND (gives address 0x18) |
| 8 VDD | 3.3 V (pin 1 or 17) |

[rec] 0.1 µF from VDD to GND at the chip. Tape or glue it to the tea container so it reads the tea, not the air.

**Heating pad (external DC supply, switched by a MOSFET):**

| From | To |
|---|---|
| GPIO 18 (pin 12) | MOSFET gate (100 Ω in series optional) |
| MOSFET gate | 10 kΩ to GND, so the pad stays off whenever the code isn't driving it |
| heater supply + | heating pad + |
| heating pad − | MOSFET drain |
| MOSFET source | GND |
| heater supply − | GND, tied to the Pi's GND |

GPIO high turns the pad on (`HEATER_ACTIVE_HIGH` is `true` in `pins.py`). If it's reversed on your board, run `python3 pins.py` and `set HEATER_ACTIVE_HIGH false`.

**Red LED:**

| From | To |
|---|---|
| GPIO 16 (pin 36) | 220 Ω → LED long leg (anode) |
| LED short leg (cathode) | GND |

**Tests:** `python3 pins.py --check` should now also print `MCP9808 found at 0x18`. Then:
- `python3 bench.py temp`: 10 readings; a warm hand on the chip should raise them.
- `python3 bench.py light`: the LED on for 3 s, then off.
- `python3 bench.py heater`: the pad on for 5 s, then off. Feel it or meter it.
- `python3 bench.py tempctl`: all three on the real rules (warm the chip with your fingers to see the LED come on); Ctrl+C turns everything off.

## 8. Display pins: leave these free

`pins.py` lists GPIO 8, 9, 10 and 11 (SPI) as the old LCD pins; they are free to use (`set NAME 9` takes one), and show as taken once something is assigned. The screen's other pins are reused: 24/25 boba dispenser, 7 pump, 17 cup sensor.

## 9. Bring-up order (same order as the drink cycle)

1. **Software:** enable I2C in `sudo raspi-config`, then `pip install smbus2 PySide6 rpi-lgpio`.
2. **`python3 pins.py --check`** with only the MCP wired. Expect the pin table, no errors and `MCP23017 found at 0x20`.
   - `NOT FOUND at 0x20`: check VDD, A0-A2, RESET and SDA/SCL.
   - `I2C bus 1 not found`: enable I2C.
3. Range finder: `python3 bench.py range`.
4. Pump with water: `python3 bench.py pump`.
5. Turntable: `python3 bench.py turntable`, then the boba-station sensor: `python3 bench.py cup`, then `python3 bench.py guided`.
6. Boba dispenser: `python3 bench.py boba`.
7. Claw: `python3 bench.py claw`.
8. Arm: put the arm in its start pose, then `python3 bench.py arm`.
9. **Whole machine:** put the arm in its start pose, run `python3 main_web.py`, and open `http://10.42.0.1:8000` on the tablet. Walk up within 50 cm, tap Continue, pick a lantern, tap Order, and hold a card about 3 cm from the sensor. The drink runs: pump → 90° turn (stops on the cup) → boba → claw grabs, lifts, turns right and lets go. Put a cup under the pump first. Ctrl+C turns everything off.

## 10. Pin table summary

| Part | Signal | Pi BCM (pin) / MCP pin | Goes to |
|---|---|---|---|
| MCP23017 | SDA / SCL | GPIO 2 (3) / GPIO 3 (5) | MCP chip 13 / 12 |
| MCP23017 | VDD, RESET | 3.3 V (1 or 17) | MCP chip 9, 18 |
| MCP23017 | VSS, A0-A2 | GND | MCP chip 10, 15-17 |
| HC-SR04 | VCC | 5 V (2/4) | VCC |
| HC-SR04 | TRIG | GPIO 5 (29) | TRIG |
| HC-SR04 | ECHO | GPIO 6 (31) | ECHO via 1 kΩ; 2 kΩ to GND |
| Boba-station HC-SR04 | TRIG / ECHO | GPIO 4 (7) / GPIO 17 (11) | TRIG / ECHO via 1 kΩ; 2 kΩ to GND |
| Turntable DRV8833 | AIN1 / AIN2 | GPIO 23 (16) / GPIO 27 (13) | AIN1 / AIN2 |
| Turntable DRV8833 | BIN1 / BIN2 | GPIO 22 (15) / GPIO 26 (37) | BIN1 / BIN2 |
| Boba dispenser DRV8833 | AIN1 / AIN2 / BIN1 / BIN2 | GPIO 20 (38) / 21 (40) / 24 (18) / 25 (22) | AIN1 / AIN2 / BIN1 / BIN2 |
| Claw servo | signal | GPIO 12 (32) | MG90S signal |
| MCP9808 | SDA / SCL | GPIO 2 (3) / GPIO 3 (5) | MCP9808 pin 1 / 2 (A0-A2 to GND, 0x18) |
| Heating pad | gate | GPIO 18 (12) | MOSFET gate, 10 kΩ to GND |
| Red LED | anode | GPIO 16 (36) | 220 Ω → LED, cathode to GND |
| Drink pump | gate | GPIO 7 (26) | 1 kΩ → IRL640A gate, 100 kΩ gate to GND |
| Arm base | AIN1 / AIN2 / BIN1 / BIN2 | MCP GPA0-3 (21-24) | DRV8833 #3 |
| Arm shoulder | AIN1 / AIN2 / BIN1 / BIN2 | MCP GPA4-7 (25-28) | DRV8833 #4 |
| Arm elbow | AIN1 / AIN2 / BIN1 / BIN2 | MCP GPB0-3 (1-4) | DRV8833 #5 |
| Reserved, leave unwired | old LCD SPI | GPIO 8 (24), 9 (21), 10 (19), 11 (23) | nothing |
| Free | — | GPIO 13 (33), 14 (8), 15 (10), 19 (35); MCP GPB4-7 | — |

## 11. Check with the team

1. **Boba dispenser:** a second DRV8833. Tune `BOBA_STEPS` for one serving; it has no current limit, so match VM to the motor.
2. **Pump:** GPIO high runs it (active-high). Keep the 100 kΩ gate pull-down so it stays off at boot.
3. **Arm:** motors, supply and current limits aren't documented, and the DRV8833 can't limit current. Confirm the full-step 3:1 / 4:1 gearing matches the build and VM suits the motors.
4. **Start pose:** it only exists as angles in `settings.py` (`ARM_START_DEG`). Agree on a physical mark or jig so everyone homes the arm the same way.
5. **Turntable:** there's no motor spec, and the DRV8833 can't limit current. The table is released after each turn, so check that it doesn't drift.
6. **Servo power:** an MG90S can pull close to 1 A when it stalls, so keep it off the Pi's 5 V pin.
7. **Heater, light and MCP9808** were dropped in Final-Demo and are back in this version (§7b). The sugar shaker stays out.
8. **MCP outputs float at power-on** until a program runs. The arm DRV8833s may twitch until the program starts; power the arm supply after the program is running.
