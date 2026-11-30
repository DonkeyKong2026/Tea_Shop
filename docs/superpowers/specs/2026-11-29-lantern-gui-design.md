# Lantern Night-Market GUI — Design

Date: 2026-11-29
Status: draft for review
Builds on: `docs/superpowers/specs/2026-11-29-master-controller-design.md` (branch `feature/master-controller`)

## 1. Intent

The touchscreen should sell the tea. David wants the **idle moment**, when someone walks
past and nobody is ordering, to grab people most and pull them into choosing a tea.
The GUI keeps a Japanese style, adds loading animations, shows a **boba filling
animation after BREW**, and stays engaging the whole time. David picked the **lantern
row** direction: a dusk night-market scene with four paper lanterns, one per tea.

Success: someone walking past notices the glowing lanterns, comes over, taps a lantern,
and watches their cup fill while the machine works.

## 1a. Target hardware (David)

- **Raspberry Pi 5.**
- **KLYSTR 3.5" 480×320 SPI TFT resistive touch screen** (plugs onto the 40-pin header).
  The listing couldn't be read. Boards of this kind are almost always the common
  "3.5inch RPi LCD (A)" / goodtft LCD35 design (ILI9486-type panel, XPT2046/ADS7846 touch,
  `waveshare35a` overlay). That design uses physical pins 11, 18, 19, 21, 22, 23, 24 and 26:
  - **GPIO 17** = touch IRQ
  - **GPIO 24** = LCD data/command
  - **GPIO 25** = LCD reset
  - **GPIO 7–11** = SPI0 (MOSI, MISO, SCLK, CE0 for the LCD, CE1 for touch)

  Bring-up must confirm this against the labels on the board's back.
- Consequences that shape this design:
  - **Tiny canvas:** 480×320 (3:2). Everything is laid out for that size.
  - **Slow refresh:** SPI screens manage roughly 10–20 full frames per second. Animation is
    capped at **12 fps** and designed to look good at that rate: slow sway, glow fades,
    rising tea, dropping pearls. No fast motion.
  - **Pin clashes** with the master controller's pin map (§1b).

## 1b. Pin changes required in `src/master/pins.py` *(my call)*

| Part | Was | Now | Why |
|---|---|---|---|
| Stepper BIN2 | GPIO 17 | **GPIO 26** | 17 is the touch IRQ |
| Wake HC-SR04 TRIG | GPIO 25 | **GPIO 5** | 25 is the LCD reset |
| Wake HC-SR04 ECHO | GPIO 24 | **GPIO 6** (keep the voltage divider) | 24 is the LCD data/command |
| Spare (future tap-to-pay sensor) | GPIO 5 / 6 | **GPIO 4 / 19** | 5/6 now used by the wake sensor |

- Add the display's pins to `PINS` with owner `"display"` (GPIO 7, 8, 9, 10, 11, 17, 24, 25)
  so `find_duplicates` catches any future clash. Add a test that no other part uses them.
- The screen covers the header, so other parts connect through the pin extender / a
  stacking header. The README gets the new wiring.

## 2. Screens and behaviour

The machine logic is unchanged: same threads, same `EventSink`, same `choose_screen`
priorities (busy > error > ready > sleep > wait > menu). Only the look and what is shown
in each state change.

### 2.1 One continuous scene

Everything happens in **one night-market scene**: a dusk sky, a market backdrop, a
wire of four lanterns along the top and a stall counter along the bottom. Screens
change what's lit, what's on the counter and the caption. The picture never jumps to
an unrelated page *(my call: it keeps the mood and is cheaper to draw)*.

### 2.2 Idle (was SLEEP): "nobody near"

- **The screen no longer goes black** (David's decision: idle should grab people most).
  `Screen.SLEEP` now shows the attract loop. `SCREEN_OFF_CMD` stays available but unused.
- The lanterns sway gently, out of step with each other. They **light up one at a time**,
  about 3 s each, cycling: glow fades in, holds, fades out.
- While a lantern is lit, its tea name shows large on the counter (kanji plus English).
- Caption: "Come closer to pick your tea" with a slow breathing fade.
- **A tap anywhere in idle wakes the menu** *(my call)*, so someone who walks straight up and
  taps before the sensor's 5 readings isn't ignored. The GUI treats "touched in the last
  60 s" the same as "sensor says someone is here" (awake = sensor awake OR touched within
  60 s). The tap only wakes; it does not select a lantern. The presence thread is unchanged.
- Small ambient life *(my call)*: a few drifting embers or fireflies, kept light.

### 2.3 Someone walks up (MENU): the lanterns are the menu

- Same scene. The idle cycle stops, all four lanterns glow softly, and the caption
  becomes "Tap a lantern to choose your tea".
- **Tapping a lantern selects it**: it brightens fully and sways once in response, and the
  others dim. Its name, kanji and a short one-line description show on the counter, with
  a **BREW** button (vermilion, large).
- Tapping another lantern moves the selection. There's no cancel button; walking away
  returns to idle via the existing 60 s rule.
- Touch targets are the whole lantern plus its label (big, finger-friendly).

### 2.4 Heating (WAIT): loading animation

- Lanterns are unlit (dark paper, faint outline).
- On the counter, a small **charcoal brazier with a kettle**: embers pulse, and steam
  rises from the kettle spout and gets stronger as the temperature nears 90 °F.
- Text: "Warming the tea" plus "Ready in about N min" or "Almost ready…" (when there's no
  estimate), and the current °F in small type.
- A thin progress arc around the brazier *(my call)* shows how far from cold (50 °F) to
  ready (90 °F) the tea is, clamped 0–100 %.

### 2.5 Making (MAKING): boba filling animation

- The chosen lantern stays lit above. A **large clear cup** on the counter fills as the
  real machine works. The fill follows `step_started` names, not a timer:

| Step name (from controller) | Cup animation |
|---|---|
| Turning (1st) | empty cup slides to centre, caption "Starting your drink" |
| Pouring tea | tea rises smoothly to about 75 %, in the tea's colour |
| Turning (2nd) | holds |
| Adding boba and sugar | pearls drop in one by one and settle with a small bounce; a sparkle of sugar |
| Turning (3rd) | holds |
| Stirring | the liquid swirls and the pearls circle |
| Turning (4th) | lid seals on and the straw drops in |
| Serving | handled by READY |

  Each animation runs over a fixed duration (pour about 2.5 s, pearls about 2 s, swirl
  loops until the next step). If the machine is faster or slower, the next step's
  animation starts from wherever the cup is. The cup never runs backwards.
- A row of 7 small dots *(my call)* shows progress through the steps, and the current step
  name shows under the cup (e.g. "Pouring tea / 注いでいます").

### 2.6 Ready (READY)

- A **firework (hanabi) burst** over the market in the tea's colour, plus "Your drink is
  ready! お待たせしました". Lasts the existing 5 s, then returns.

### 2.7 Error (ERROR)

- The lanterns go dark and the market dims. The message stays plain and readable, with the
  staff instruction and the **Reset** button (unchanged behaviour). No decorative
  animation here.

## 3. Menu data (example teas)

There's no real menu yet. These are examples, held in **one list** so changing them is a
one-line edit each:

| Kanji | Name | Tea colour (cup liquid) | Glow colour (accents, firework) | One-liner |
|---|---|---|---|---|
| 抹 | Matcha milk tea | #8DA35A | #B9D27A | Grassy, creamy green tea |
| 焙 | Hojicha milk tea | #9A6B45 | #E0A86E | Roasted, toasty tea |
| 黒 | Brown sugar | #5B3A28 | #E9B949 | Caramel syrup with fresh milk |
| 桜 | Sakura | #E8A6B3 | #FFC4D0 | Light cherry-blossom tea |

**Lantern colour** *(my call)*: all lanterns are classic red paper (the look David picked in the mockup). The tea shows through the kanji written on the lantern, a ring in the tea's glow colour on the counter, the cup's liquid colour and the firework. Glow colours are lighter versions so they read on the dark dusk sky (the dark brown sugar colour would vanish).

`main.py`'s `DRINKS` list becomes this list of menu entries (name, kanji, tea colour,
glow colour, one-liner). `Drink(index, name)` is unchanged, so the controller and tests don't change.

## 4. Art: generated pieces + code motion (approach chosen)

### 4.1 Approaches considered

1. **Generated art plus code-driven motion. CHOSEN** (David left detail to Claude). SpriteCook
   makes the high-detail painted stills, and Qt animates on top (sway, glow, embers,
   fireworks, cup fill). This gives detail while the cup still tracks the real machine.
2. Everything drawn in code. Fully editable and free, but flatter and less detailed.
3. Fully generated frame animations. Richest motion, but it can't follow the machine's
   real steps, it's heavy for the Pi's memory, and it's hard to change.

### 4.2 Asset split *(my call; David bought credits, about 520 available, 1K max resolution on his plan)*

Rule: **anything that follows the real machine is code; everything else can be generated.**

| Asset | Source | Notes |
|---|---|---|
| Dusk night-market backdrop (sky, distant stalls, wire) | SpriteCook still | sized to the screen's aspect; plain counter area |
| Blank red paper lantern (no writing) | SpriteCook still, transparent | reused ×4; code draws glow and kanji |
| Stall counter (wooden stall front) | SpriteCook still, transparent | bottom strip |
| Brazier + kettle | SpriteCook still **plus a short SpriteCook animation** (ember flicker) | ambient loop, not tied to steps |
| Clear glass cup (empty, with highlights) | SpriteCook still, transparent | drawn **over** the code-drawn liquid and pearls so the glass looks real |
| Tapioca pearl | SpriteCook still, transparent, small | code places and moves each pearl |
| Optional ambient life (e.g. a sleeping cat on the counter, fireflies) | SpriteCook animation | only if it stays light on the Pi; experiment budget |
| Tea liquid, fill level, swirl, lid/straw motion, lantern sway and glow, steam, fireworks | **Code** | must follow the machine or the touch, or is cheaper and smoother in code |

- Expected spend about 100–150 credits including retries. The rest is headroom for experimentation.
- **Show David the style first.** Generate the backdrop and one lantern, get his OK, then
  generate the rest using the approved images as style references so everything matches.
- Animation sheets are kept small (≤ 8 frames, shown at ≤ 128 px on screen) and loaded once.
- Art is generated at 1K and downscaled to the 480×320 layout. Prompts ask for **bold, readable
  shapes and strong silhouettes**, because fine detail disappears on a 3.5" screen.
- Backdrop is generated at a 3:2 aspect to match the screen.
- The GUI must work with **no image files present**: each asset has a simple code-drawn
  fallback, so a missing or rejected asset never breaks the screen.
- Generated PNGs live in `src/master/gui/assets/` and are committed.

### 4.3 Look

- Palette: dusk indigo `#1B2A44` → `#46406A`, lantern red `#E8473F` (lit) / `#7A2B2A`
  (unlit), warm paper text `#F3E9DA`, gold `#E9B949`, BREW vermilion `#C73E3A`.
- Type: a Japanese mincho (serif) for kanji and headings and a gothic (sans) for UI text.
  On the Pi that's `fonts-noto-cjk` (Noto Serif CJK JP / Noto Sans CJK JP). The code falls
  back to whatever is installed.

## 5. Constraints

- PySide6 only. Animation uses `QPainter` on a custom widget at a fixed **480×320** logical
  size, driven by one `QTimer` capped at **12 fps** (the SPI screen can't show more). No QML, no
  OpenGL, no video, no new Python packages. In `--sim` the window is 480×320, scaled ×2 so it's
  easy to see on a laptop.
- Type sizes for 480×320 *(my call)*: lantern kanji about 34 px, tea name on the counter
  about 22 px, body and captions 13–15 px, BREW button at least 120×48 px. Tap targets of at
  least 48 px (each lantern column is about 110 px wide).
- Must stay smooth on the Raspberry Pi. Cache scaled images and pre-rendered glows as
  `QPixmap`s; no per-frame blur; keep particle counts small (embers ≤ 30, firework ≤ 120).
- **Protect the wake sensor** *(my call)*. The HC-SR04 echo is timed by a Python busy-wait,
  and heavy GUI work can delay it (about 5 ms reads as about 0.86 m too far). So:
  - The backdrop and counter are pre-rendered once into one cached pixmap. Each frame only
    draws the cached layer plus the moving parts.
  - The idle and wait screens run at **8 fps**; making and ready run at 12 fps.
  - The Pi checklist gets a step: walk up 5 times during the idle loop and confirm each
    wakes within about 1 s, and note the frame rate. If wake misses, the first fallback is
    idle at 10 fps, then dropping the embers.
- Respect existing behaviour: `choose_screen`, the Reset flow, the BREW → `submit(drink)`
  contract, and all 49 existing tests keep passing.
- `--sim` mode must show everything on a laptop. P still toggles presence.
- Japanese-style copy stays bilingual (Japanese + English) as now.

## 6. Structure *(my call)*

```
src/master/gui/
  boba_gui.py        # window: state, choose_screen, routes events to the scene
  scene.py           # NightMarketScene(QWidget): paints the scene, owns the 30 fps timer
  lanterns.py        # Lantern objects: sway, glow level, tint, hit-testing
  cup.py             # CupAnimation: fill level, pearls, swirl, lid; step -> target state
  effects.py         # Embers, Fireworks, Steam (tiny particle systems)
  menu.py            # MENU list (name, kanji, colour, one-liner)
  assets/            # backdrop.png, lantern.png (optional)
```

Pure, testable pieces: `CupAnimation` (step name → target fill/pearls/lid, never goes
backwards), lantern idle cycle (which lantern is lit at time t), hit-testing (tap point →
lantern index), heating progress (°F → 0–1). The painting is checked by eye in `--sim`
and by screenshots.

## 6a. Display bring-up notes (for the Pi checklist)

- Driver: the board's `waveshare35a`-style overlay with `dtparam=spi=on`. Confirm the pin
  labels on the back first.
- Run the GUI fullscreen on the TFT. If Qt doesn't land on it, use
  `QT_QPA_PLATFORM=linuxfb:fb=/dev/fb1` (or the framebuffer the overlay creates).
- Install `fonts-noto-cjk` and `rpi-lgpio`.
- Calibrate touch, then check that a tap on each lantern selects that lantern.

## 7. Left to the builder

- Exact animation curves, timings within the ranges above, particle looks.
- Exact layout positions (lantern spacing, counter height), keeping touch targets large.
- The exact SpriteCook prompts and model (after David approves the style).
