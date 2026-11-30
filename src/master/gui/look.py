"""Palette, fonts and optional image assets shared by the scene's painters."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPixmap

WIDTH, HEIGHT = 480, 320          # logical size of the 3.5-inch screen
ASSETS = Path(__file__).parent / "assets"

DUSK_TOP = QColor("#1B2A44")
DUSK_LOW = QColor("#46406A")
LANTERN_LIT = QColor("#E8473F")
LANTERN_UNLIT = QColor("#7A2B2A")
PAPER = QColor("#F3E9DA")
GOLD = QColor("#E9B949")
BREW = QColor("#C73E3A")
INK = QColor("#160F12")

SERIF_FAMILIES = ["Noto Serif CJK JP", "Noto Serif JP", "Yu Mincho", "MS Mincho"]
SANS_FAMILIES = ["Noto Sans CJK JP", "Noto Sans JP", "Yu Gothic UI", "Meiryo", "MS Gothic"]

_fonts = {}


def _pick(candidates):
    installed = set(QFontDatabase.families())
    for name in candidates:
        if name in installed:
            return name
    return None


def font(kind, px, bold=False):
    """kind: 'serif' (kanji, headings) or 'sans' (UI text). Cached; falls back to the default font."""
    key = (kind, px, bold)
    if key not in _fonts:
        family = _pick(SERIF_FAMILIES if kind == "serif" else SANS_FAMILIES)
        f = QFont(family) if family else QFont()
        f.setPixelSize(px)
        f.setBold(bold)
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
