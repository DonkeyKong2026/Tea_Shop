"""The wire of silk lanterns: layout, idle cycle, sway, hit-testing, and drawing.

Each drink has a Hội An silk lantern in its own colour: a round silk body on a
bamboo frame, with wooden caps and a tassel. The pure functions at the top (no
Qt needed to call them) are what the tests check.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from gui import look
from gui.icons import draw_icon

CORD, CAP_H, BODY_W, BODY_H, NECK, TASSEL = 10, 6, 58, 70, 10, 18
BODY_CY = CORD + CAP_H + BODY_H / 2                  # body centre below the hang point
HANG_H = CORD + CAP_H + BODY_H + CAP_H + TASSEL     # hang point to tassel tip
SUPERSAMPLE = 2           # lanterns are pre-rendered at twice the screen resolution so they stay crisp when rotated
EMBLEM_SIZE = 30
HIT_TOP, HIT_BOTTOM = 8, 168                         # lantern + label tap area (y)
IDLE_PERIOD = 3.0         # seconds each lantern stays lit in the attract loop
IDLE_FADE = 0.8           # fade-in / fade-out time inside that period


def column_width(count):
    """Width of each lantern's column: the lanterns share the screen equally."""
    return look.WIDTH / count


def column_centre(i, count):
    """x of lantern i's hang point when there are `count` lanterns."""
    width = column_width(count)
    return width / 2 + width * i


def wire_y(x):
    """The wire sags towards the middle of the screen."""
    u = (x - look.WIDTH / 2) / (look.WIDTH / 2)
    return 16 + 18 * (1 - u * u)


def label_y(i, count):
    """Top of the name label under lantern i."""
    return wire_y(column_centre(i, count)) + HANG_H + 3


def lantern_at(x, y, count):
    """Index of the lantern whose column (lantern + label) contains the tap, else None."""
    if not (HIT_TOP <= y <= HIT_BOTTOM) or not (0 <= x < look.WIDTH):
        return None
    return min(count - 1, int(x // column_width(count)))


def idle_lit(t, count, period=IDLE_PERIOD):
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
    """Gentle sway in degrees, like a breeze: a slow swing plus a smaller, faster one.

    Each lantern has its own periods and phase, so they never swing in step.
    """
    slow = 2.6 * math.sin(2 * math.pi * t / (3.6 + 0.5 * i) + 1.7 * i)
    quick = 0.9 * math.sin(2 * math.pi * t / (1.9 + 0.23 * i) + 0.6 * i)
    return slow + quick


def select_kick(dt):
    """Extra sway (degrees) for one swing after a lantern is tapped, dt seconds ago."""
    if dt is None or dt < 0 or dt > 3:
        return 0.0
    return 9 * math.exp(-dt / 0.6) * math.sin(2 * math.pi * dt / 1.0)


# draw
def _silk_outline(half_width_scale=1.0):
    """One side-to-side slice of the lantern's round silk body, from the top neck to the bottom neck."""
    top = CORD + CAP_H
    bottom = top + BODY_H
    neck = NECK * half_width_scale
    bulge = BODY_W * 0.62 * half_width_scale
    path = QPainterPath(QPointF(-neck, top))
    path.cubicTo(QPointF(-bulge, top + BODY_H * 0.10), QPointF(-bulge, bottom - BODY_H * 0.10),
                 QPointF(-neck, bottom))
    path.lineTo(QPointF(neck, bottom))
    path.cubicTo(QPointF(bulge, bottom - BODY_H * 0.10), QPointF(bulge, top + BODY_H * 0.10),
                 QPointF(neck, top))
    path.closeSubpath()
    return path


def make_emblem_pixmap(icon, colour, scale):
    """The drink's icon as a one-colour silhouette, as if painted on the silk."""
    size = EMBLEM_SIZE
    pix = QPixmap(int(size * scale), int(size * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    draw_icon(p, icon, size / 2, size / 2, size)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(QRectF(0, 0, size, size), colour)
    p.end()
    return pix


def make_lantern_pixmap(silk, icon, lit, scale):
    """One lantern hanging from (0, 0), pre-rendered so each frame only blits and rotates."""
    w, h = BODY_W + 10, HANG_H + 2
    scale *= SUPERSAMPLE
    pix = QPixmap(int(w * scale), int(h * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(w / 2, 0)
    p.setPen(QPen(QColor("#141014"), 1.2))
    p.drawLine(QPointF(0, 0), QPointF(0, CORD + 2))

    top = CORD + CAP_H
    bottom = top + BODY_H
    colour = QColor(silk)
    body = _silk_outline()
    grad = QRadialGradient(QPointF(0, top + BODY_H * 0.5), BODY_W * 0.62)
    if lit:
        grad.setColorAt(0.0, QColor("#FFF1C9"))
        grad.setColorAt(0.35, colour.lighter(150))
        grad.setColorAt(0.8, colour)
        grad.setColorAt(1.0, colour.darker(140))
    else:
        grad.setColorAt(0.0, colour.darker(190))
        grad.setColorAt(1.0, colour.darker(320))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawPath(body)

    # The bamboo frame shows through the silk as curved ribs.
    p.save()
    p.setClipPath(body)
    rib = colour.darker(170 if lit else 260)
    rib.setAlpha(170)
    p.setPen(QPen(rib, 1.1))
    p.setBrush(Qt.NoBrush)
    for fraction in (0.2, 0.5, 0.8):
        p.drawPath(_silk_outline(fraction))
    p.drawLine(QPointF(0, top), QPointF(0, bottom))
    p.restore()

    # The drink's emblem on a pale disc in the middle of the silk.
    centre = QPointF(0, top + BODY_H * 0.5)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 244, 214, 150) if lit else QColor(255, 244, 214, 28))
    p.drawEllipse(centre, EMBLEM_SIZE * 0.62, EMBLEM_SIZE * 0.62)
    ink = colour.darker(300)
    ink.setAlpha(235 if lit else 120)
    emblem = make_emblem_pixmap(icon, ink, scale)
    p.drawPixmap(QPointF(centre.x() - EMBLEM_SIZE / 2, centre.y() - EMBLEM_SIZE / 2), emblem)

    # Wooden caps with a gold band.
    p.setPen(Qt.NoPen)
    for y in (CORD, bottom):
        p.setBrush(QColor("#3A2414"))
        p.drawRoundedRect(QRectF(-NECK - 4, y, 2 * NECK + 8, CAP_H), 2, 2)
        p.setBrush(look.with_alpha(look.GOLD, 0.9 if lit else 0.35))
        p.drawRect(QRectF(-NECK - 4, y + CAP_H / 2 - 0.6, 2 * NECK + 8, 1.2))

    # Silk fringe and tassel.
    tassel_top = bottom + CAP_H
    thread = colour.lighter(115) if lit else colour.darker(250)
    p.setPen(QPen(thread, 1.1))
    for dx in range(-NECK, NECK + 1, 3):
        p.drawLine(QPointF(dx * 0.9, tassel_top), QPointF(dx * 0.5, tassel_top + TASSEL * 0.45))
    p.setPen(QPen(thread, 1.4))
    for dx in (-1.5, 0, 1.5):
        p.drawLine(QPointF(dx * 0.4, tassel_top), QPointF(dx, tassel_top + TASSEL))
    p.end()
    return pix


def make_halo_pixmap(silk, scale, radius=72):
    """Soft glow behind a lit lantern, tinted with the lantern's silk colour."""
    pix = QPixmap(int(2 * radius * scale), int(2 * radius * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    colour = QColor(silk).lighter(130)
    grad = QRadialGradient(QPointF(radius, radius), radius)
    grad.setColorAt(0.0, QColor(255, 220, 160, 150))
    grad.setColorAt(0.35, look.with_alpha(colour, 0.3))
    grad.setColorAt(1.0, look.with_alpha(colour, 0.0))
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
        self.lit = [make_lantern_pixmap(t.silk, t.icon, True, scale) for t in self.menu]
        self.unlit = [make_lantern_pixmap(t.silk, t.icon, False, scale) for t in self.menu]
        self.halo = [make_halo_pixmap(t.silk, scale) for t in self.menu]

    def ease_towards(self, targets, dt, rate=5.0):
        """Move each glow towards its target, fast at first and slowing as it arrives."""
        blend = 1 - math.exp(-rate * dt)
        for i, target in enumerate(targets):
            g = self.glow[i] + (target - self.glow[i]) * blend
            self.glow[i] = target if abs(target - g) < 0.002 else g

    def draw(self, p, t, kicks, show_labels):
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        count = len(self.menu)
        for i, tea in enumerate(self.menu):
            cx = column_centre(i, count)
            g = self.glow[i]
            angle = sway_angle(i, t) + kicks[i]
            hang_y = wire_y(cx)
            if g > 0.02:
                # The halo is round, so it only needs moving with the swing, not rotating.
                radians = math.radians(angle)
                halo = self.halo[i]
                r = halo.width() / halo.devicePixelRatio() / 2
                p.setOpacity(g * 0.9)
                p.drawPixmap(QPointF(cx - BODY_CY * math.sin(radians) - r,
                                     hang_y + BODY_CY * math.cos(radians) - r), halo)
            p.save()
            p.translate(cx, hang_y)
            p.rotate(angle)
            w = self.lit[i].width() / self.lit[i].devicePixelRatio()
            if g < 0.98:
                p.setOpacity(1.0)
                p.drawPixmap(QPointF(-w / 2, 0), self.unlit[i])
            if g > 0.02:
                p.setOpacity(g if g < 0.98 else 1.0)
                p.drawPixmap(QPointF(-w / 2, 0), self.lit[i])
            p.restore()
            if show_labels:
                p.setOpacity(1.0)
                label_f = look.font("sans", 12, bold=g > 0.9)
                p.setFont(label_f)
                text_w = QFontMetricsF(label_f).horizontalAdvance(tea.name)
                pill = QRectF(cx - text_w / 2 - 8, label_y(i, count) - 1, text_w + 16, 19)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(16, 10, 24, 175))
                p.drawRoundedRect(pill, 9.5, 9.5)
                p.setPen(look.with_alpha(look.PAPER, 0.75 + 0.25 * g))
                p.drawText(pill, Qt.AlignCenter, tea.name)
        p.setOpacity(1.0)
