"""The wire of paper lanterns: layout, idle cycle, sway, hit-testing, and drawing.

The pure functions at the top (no Qt needed to call them) are what the tests check.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from gui import look
from gui.menu import MENU

COLUMN_W = look.WIDTH / len(MENU)     # each lantern owns an equal column of the screen

# lantern.png: content box in the image, and where its paper body is (image pixels)
ART_BOX = (42, 0, 65, 149)            # x, y, w, h of the visible lantern
ART_BODY_TOP, ART_BODY_BOTTOM, ART_BODY_W = 24, 104, 64
ART_SCALE = 0.72                      # image pixels -> screen pixels
USE_ART = look.has_asset("lantern.png")

if USE_ART:
    CORD = 4
    ART_W, ART_H = ART_BOX[2] * ART_SCALE, ART_BOX[3] * ART_SCALE
    BODY_W = ART_BODY_W * ART_SCALE
    BODY_H = (ART_BODY_BOTTOM - ART_BODY_TOP) * ART_SCALE
    BODY_CY = CORD + (ART_BODY_TOP + ART_BODY_BOTTOM) / 2 * ART_SCALE   # body centre below hang point
    HANG_H = CORD + ART_H
else:
    CORD, CAP_H, BODY_W, BODY_H, TASSEL = 10, 5, 56, 64, 14
    BODY_CY = CORD + CAP_H + BODY_H / 2
    HANG_H = CORD + CAP_H + BODY_H + CAP_H + TASSEL     # hang point to tassel tip
CAP_H, TASSEL = 5, 14
HIT_TOP, HIT_BOTTOM = 8, 168                         # lantern + label tap area (y)
IDLE_PERIOD = 3.0         # seconds each lantern stays lit in the attract loop
IDLE_FADE = 0.8           # fade-in / fade-out time inside that period


# layout and timing
def column_centre(i):
    return COLUMN_W / 2 + COLUMN_W * i


def wire_y(x):
    """The wire sags towards the middle of the screen."""
    u = (x - look.WIDTH / 2) / (look.WIDTH / 2)
    return 16 + 18 * (1 - u * u)


def body_centre_y(i):
    return wire_y(column_centre(i)) + BODY_CY


def label_y(i):
    """Top of the name label under lantern i."""
    return wire_y(column_centre(i)) + HANG_H + 3


def lantern_at(x, y, count=len(MENU)):
    """Index of the lantern whose column (lantern + label) contains the tap, else None."""
    if not (HIT_TOP <= y <= HIT_BOTTOM) or not (0 <= x < COLUMN_W * count):
        return None
    return int(x // COLUMN_W)


def idle_lit(t, count=len(MENU), period=IDLE_PERIOD):
    """Which lantern is lit at time t in the attract loop."""
    return int(t // period) % count


def idle_glow(t, period=IDLE_PERIOD, fade=IDLE_FADE):
    """Glow 0..1 of the lit lantern: fades in, holds, fades out."""
    s = t % period
    if s < fade:
        x = s / fade
    elif s > period - fade:
        x = (period - s) / fade
    else:
        return 1.0
    return x * x * (3 - 2 * x)      # smoothstep


def sway_angle(i, t):
    """Gentle sway in degrees; each lantern has its own period and phase."""
    return 3.2 * math.sin(2 * math.pi * t / (3.4 + 0.45 * i) + 1.7 * i)


def select_kick(dt):
    """Extra sway (degrees) for one swing after a lantern is tapped, dt seconds ago."""
    if dt is None or dt < 0 or dt > 3:
        return 0.0
    return 9 * math.exp(-dt / 0.6) * math.sin(2 * math.pi * dt / 1.0)


# draw
def _body_path():
    path = QPainterPath()
    top = CORD + CAP_H
    path.addRoundedRect(QRectF(-BODY_W / 2, top, BODY_W, BODY_H), BODY_W * 0.46, BODY_H * 0.42)
    return path


def make_lantern_pixmap(kanji, lit, scale):
    """One lantern hanging from (0, 0), pre-rendered so each frame only blits + rotates."""
    art = look.load_asset("lantern.png") if USE_ART else None
    w, h = (ART_W if art is not None else BODY_W) + 8, HANG_H + 2
    pix = QPixmap(int(w * scale), int(h * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(w / 2, 0)
    p.setPen(QPen(QColor("#141014"), 1.2))
    p.drawLine(QPointF(0, 0), QPointF(0, CORD + 2))

    if art is not None:
        p.drawPixmap(QRectF(-ART_W / 2, CORD, ART_W, ART_H), art, QRectF(*ART_BOX))
        if not lit:
            # unlit: the same lantern, darkened (only where the lantern is opaque)
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.fillRect(QRectF(-w / 2, 0, w, h), QColor(30, 10, 20, 215))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setFont(look.font("serif", 28, bold=True))
        p.setPen(QColor("#240C0C") if lit else QColor(10, 2, 4, 150))
        p.drawText(QRectF(-BODY_W / 2, BODY_CY - BODY_H / 2, BODY_W, BODY_H), Qt.AlignCenter, kanji)
        p.end()
        return pix

    top = CORD + CAP_H
    body = _body_path()
    centre = QPointF(0, top + BODY_H * 0.45)
    grad = QRadialGradient(centre, BODY_W * 0.62)
    if lit:
        grad.setColorAt(0.0, QColor("#FFC27A"))
        grad.setColorAt(0.45, QColor("#F2683F"))
        grad.setColorAt(0.85, look.LANTERN_LIT)
        grad.setColorAt(1.0, QColor("#A8302B"))
    else:
        grad.setColorAt(0.0, look.LANTERN_UNLIT)
        grad.setColorAt(0.75, QColor("#5E2121"))
        grad.setColorAt(1.0, QColor("#3C1415"))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawPath(body)
    # paper ribs
    p.save()
    p.setClipPath(body)
    rib = QColor(90, 20, 18, 120) if lit else QColor(40, 10, 12, 140)
    p.setPen(QPen(rib, 1.0))
    for k in range(1, 8):
        y = top + k * BODY_H / 8
        path = QPainterPath(QPointF(-BODY_W / 2, y - 2))
        path.quadTo(QPointF(0, y + 2), QPointF(BODY_W / 2, y - 2))
        p.drawPath(path)
    p.restore()

    # kanji in black ink
    p.setFont(look.font("serif", 32, bold=True))
    p.setPen(QColor("#240C0C") if lit else QColor(30, 8, 10, 170))
    p.drawText(QRectF(-BODY_W / 2, top + 4, BODY_W, BODY_H - 8), Qt.AlignCenter, kanji)

    # black caps with a gold rim
    p.setPen(Qt.NoPen)
    for y in (CORD, top + BODY_H):
        p.setBrush(QColor("#1E1618"))
        p.drawRoundedRect(QRectF(-16, y, 32, CAP_H), 1.5, 1.5)
        p.setBrush(look.with_alpha(look.GOLD, 0.8 if lit else 0.35))
        p.drawRect(QRectF(-16, y + (CAP_H - 1 if y == CORD else 0), 32, 1))

    # tassel
    tassel_top = top + BODY_H + CAP_H
    p.setPen(QPen(QColor("#C73E3A") if lit else QColor("#5A2222"), 1.2))
    for dx in (-3, -1, 1, 3):
        p.drawLine(QPointF(dx * 0.6, tassel_top), QPointF(dx, tassel_top + TASSEL))
    p.end()
    return pix


def make_halo_pixmap(scale, radius=72):
    pix = QPixmap(int(2 * radius * scale), int(2 * radius * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    grad = QRadialGradient(QPointF(radius, radius), radius)
    grad.setColorAt(0.0, QColor(255, 170, 90, 150))
    grad.setColorAt(0.35, QColor(255, 120, 60, 70))
    grad.setColorAt(1.0, QColor(255, 100, 50, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QRectF(0, 0, 2 * radius, 2 * radius))
    p.end()
    return pix


class LanternRow:
    """Holds the cached lantern images and each lantern's current glow."""

    def __init__(self, menu):
        self.menu = menu
        self.glow = [0.0] * len(menu)
        self.scale = None

    def prepare(self, scale):
        if scale == self.scale:
            return
        self.scale = scale
        self.lit = [make_lantern_pixmap(t.kanji, True, scale) for t in self.menu]
        self.unlit = [make_lantern_pixmap(t.kanji, False, scale) for t in self.menu]
        self.halo = make_halo_pixmap(scale)

    def ease_towards(self, targets, dt, rate=2.5):
        for i, target in enumerate(targets):
            g = self.glow[i]
            step = rate * dt
            self.glow[i] = min(target, g + step) if target > g else max(target, g - step)

    def draw(self, p, t, kicks, show_labels):
        for i, tea in enumerate(self.menu):
            cx = column_centre(i)
            g = self.glow[i]
            angle = sway_angle(i, t) + kicks[i]
            p.save()
            p.translate(cx, wire_y(cx))
            p.rotate(angle)
            if g > 0.02:
                p.setOpacity(g * 0.9)
                r = self.halo.width() / self.halo.devicePixelRatio() / 2
                p.drawPixmap(QPointF(-r, BODY_CY - r), self.halo)
            w = self.lit[i].width() / self.lit[i].devicePixelRatio()
            p.setOpacity(1.0)
            p.drawPixmap(QPointF(-w / 2, 0), self.unlit[i])
            if g > 0.02:
                p.setOpacity(g)
                p.drawPixmap(QPointF(-w / 2, 0), self.lit[i])
            p.restore()
            if show_labels:
                p.setOpacity(1.0)
                p.setFont(look.font("sans", 12, bold=g > 0.9))
                rect = QRectF(cx - COLUMN_W / 2, label_y(i), COLUMN_W, 16)
                p.setPen(QColor(8, 6, 16, 200))                    # shadow keeps it readable over the art
                p.drawText(rect.translated(1, 1), Qt.AlignHCenter | Qt.AlignTop, tea.name)
                p.setPen(look.with_alpha(look.PAPER, 0.7 + 0.3 * g))
                p.drawText(rect, Qt.AlignHCenter | Qt.AlignTop, tea.name)
        p.setOpacity(1.0)
