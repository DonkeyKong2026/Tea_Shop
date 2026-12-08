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

## Tablet display (Galaxy Tab S7 over Wi-Fi)

Instead of a screen on the Pi, the Pi serves the GUI as a web page and a tablet shows it.
Python standard library only: nothing new to install.

```bash
cd src/master
python3 main_web.py          # on the Pi (port 8000)
python3 main_web.py --sim    # anywhere (Windows too): then open http://localhost:8000/?debug=1
```

`?debug=1` adds Walk up / Walk away buttons (sim presence) and a live state readout.
Ctrl+C shuts down and turns everything off, same as `main.py`.

**Wi-Fi:** make the Pi its own hotspot so the demo doesn't depend on campus Wi-Fi:

```bash
sudo nmcli device wifi hotspot ifname wlan0 ssid TeaShop password teashop351
```

The Pi is then at `10.42.0.1`. Join `TeaShop` on the tablet.

**Tablet setup:**
1. Open `http://10.42.0.1:8000` in Chrome (or `http://<pi-ip>:8000` on another network).
2. Chrome menu → *Add to Home screen*, then launch it from the icon (opens full screen, landscape).
3. Pin it: Settings → Security → *Pin windows* (Android screen pinning), or use a kiosk browser app.
4. Keep it plugged in and set Display → Screen timeout to the longest value
   (Developer options → *Stay awake* keeps it on while charging).

If Wi-Fi drops, the page shows a small "Reconnecting…" badge and catches up by itself.

**How it fits:** `web/web_bridge.py` is the `EventSink`. It keeps the latest state and decides the
screen with `gui/screens.choose_screen` (the one source of truth), then pushes every change to the
tablet as JSON over Server-Sent Events (`GET /events`). The page (`web/static/`) only draws
`state.screen` and sends taps back: `POST /order`, `/reset`, `/touch` (a tap keeps it awake 60 s).
The tea list is `menu.py` (served at `/menu.json`); both GUIs use it. The SpriteCook art lives in
`web/static/assets/` (backdrop, lantern, counter, cup, pearl, brazier and cat sheets; ids in
`spritecook-assets.json`). It all loads before it's shown, and any missing file falls back to the
code-drawn version.

## Wiring changes from the old scripts

- Wake sensor TRIG: GPIO 23 → **GPIO 25** (ECHO stays on 24, keep the voltage divider).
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
BIN2       stepper      PI 17      turntable coil B-
WAKE_TRIG  wake sensor  PI 25      HC-SR04 trigger
WAKE_ECHO  wake sensor  PI 24      HC-SR04 echo (voltage divider!)
HEATER     heater       PI 18      heating pad driver
SHAKER     shaker       PI 13      sugar shaker servo
RGB_R      rgb          PI 16      status LED red
RGB_G      rgb          PI 20      status LED green
RGB_B      rgb          PI 21      status LED blue
SPARE_5    spare        PI 5       tap-to-pay HC-SR04 trigger (future)
SPARE_6    spare        PI 6       tap-to-pay HC-SR04 echo (future)
SPARE_12   spare        PI 12      stir arm servo, if it is one (future)
POUR       pour         MCP GPA0   pour pump/valve enable
BOBA       boba         MCP GPA1   boba dispenser enable
ARM        arm          MCP GPA2   stir arm enable
```

## How it fits together

| Folder | What's in it |
|---|---|
| `pins.py` | every pin, in one place |
| `interfaces.py` | the small interfaces every part uses (`Switch`, `Rotator`, `Mover`, `Step`, ...) |
| `hardware/` | one class per real part, plus placeholders and simulated parts |
| `control/` | temperature rules, wake/sleep rules, the drink sequence, the three threads |
| `gui/` | the touchscreen and the bridge that passes thread updates to it |
| `web/` | the tablet version: web bridge, small web server, the page (`static/`) |
| `menu.py` | the teas (name, kanji, colours, one-liner) |
| `main.py` | builds the parts and connects everything |
| `main_web.py` | same as `main.py`, but with the tablet display |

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
