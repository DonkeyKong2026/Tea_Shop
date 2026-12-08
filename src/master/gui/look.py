"""Palette, fonts and image assets shared by the scene's painters.

The look is a Hội An evening: ochre shophouses under silk lanterns, a dusk sky,
and a café counter faced with patterned cement tiles. Text is English, set in
Be Vietnam Pro (bundled in gui/assets/fonts, SIL Open Font License).
"""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPixmap

WIDTH, HEIGHT = 480, 320          # logical size of the 3.5-inch screen
ASSETS = Path(__file__).parent / "assets"
FONTS = ASSETS / "fonts"

DUSK_TOP = QColor("#1B2142")      # indigo night at the top of the sky
DUSK_MID = QColor("#43305E")      # plum
DUSK_LOW = QColor("#D9774A")      # last warm light on the horizon
WALL = QColor("#D9A441")          # Hội An ochre
ROOF = QColor("#7E3324")          # terracotta tiles
SHUTTER = QColor("#2F6F6A")       # teal wooden shutters
WOOD = QColor("#5A3622")          # counter timber
PAPER = QColor("#FFF6E6")         # text
GOLD = QColor("#F4B942")          # accents, progress dots
BREW = QColor("#C8372D")          # lacquer-red buttons
JADE = QColor("#2F8F83")
INK = QColor("#1B1220")

FONT_FAMILY = "Be Vietnam Pro"
FALLBACK_FAMILIES = ["DejaVu Sans", "Liberation Sans"]

_fonts = {}
_family = None


def _font_family():
    """Load the bundled fonts once and return the family to use."""
    global _family
    if _family is None:
        for path in sorted(FONTS.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(path))
        installed = set(QFontDatabase.families())
        choices = [FONT_FAMILY] + FALLBACK_FAMILIES
        _family = next((name for name in choices if name in installed), "")
    return _family


def font(kind, px, bold=False):
    """kind: 'display' (headings, drink names) or 'sans' (everything else). Cached."""
    key = (kind, px, bold)
    if key not in _fonts:
        f = QFont(_font_family())
        f.setPixelSize(px)
        if kind == "display":
            f.setWeight(QFont.ExtraBold if bold else QFont.DemiBold)
        else:
            f.setWeight(QFont.Bold if bold else QFont.Normal)
        _fonts[key] = f
    return _fonts[key]


def with_alpha(color, alpha):
    """Copy of color with alpha 0..1."""
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


_assets = {}


def has_asset(name):
    return (ASSETS / name).is_file()


def load_asset(name):
    """Optional PNG from gui/assets/ (e.g. 'backdrop.png'), loaded once.
    None means 'draw it in code'."""
    if name not in _assets:
        pix = QPixmap(str(ASSETS / name)) if has_asset(name) else None
        _assets[name] = pix if pix is not None and not pix.isNull() else None
    return _assets[name]


def scaled(pix, w, h, scale, source=None):
    """Pre-scale (part of) pix to w x h logical pixels for a screen at `scale`.
    The result is drawn 1:1 every frame, so no per-frame image scaling."""
    if source is not None:
        pix = pix.copy(*source)
    out = pix.scaled(max(1, round(w * scale)), max(1, round(h * scale)),
                     Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out.setDevicePixelRatio(scale)
    return out


class Sheet:
    """A horizontal sprite sheet (name_sheet.png + name_sheet.json), pre-scaled per frame."""

    def __init__(self, name, w, h, scale):
        pix = load_asset(f"{name}_sheet.png")
        meta = ASSETS / f"{name}_sheet.json"
        self.frames = []
        self.fps = 8
        if pix is None or not meta.is_file():
            return
        info = json.loads(meta.read_text())
        fw, fh, self.fps = info["frame_width"], info["frame_height"], info.get("fps", 8)
        self.frames = [scaled(pix, w, h, scale, (i * fw, 0, fw, fh)) for i in range(info["frames"])]

    def frame(self, t):
        return self.frames[int(t * self.fps) % len(self.frames)] if self.frames else None
