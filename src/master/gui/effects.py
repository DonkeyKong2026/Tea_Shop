"""Tiny particle systems: fireflies, fireworks, steam. Kept small for the Pi."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRadialGradient

from gui import look

MAX_EMBERS = 18          # fireflies in the idle loop (limit 30)
MAX_SPARKS = 120         # firework particles alive at once


def make_dot_pixmap(colour, scale, radius=5):
    pix = QPixmap(int(2 * radius * scale), int(2 * radius * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    grad = QRadialGradient(QPointF(radius, radius), radius)
    c = QColor(colour)
    grad.setColorAt(0.0, QColor(255, 250, 220, 255))
    grad.setColorAt(0.25, QColor(c.red(), c.green(), c.blue(), 200))
    grad.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QRectF(0, 0, 2 * radius, 2 * radius))
    p.end()
    return pix


class Fireflies:
    """Warm motes drifting slowly over the market."""

    def __init__(self, count=MAX_EMBERS, area=QRectF(10, 40, 460, 160), seed=7):
        rng = random.Random(seed)
        self.area = area
        self.motes = [[rng.uniform(area.left(), area.right()), rng.uniform(area.top(), area.bottom()),
                       rng.uniform(-6, 6), rng.uniform(-5, -1), rng.uniform(0, 6.28)]
                      for _ in range(min(count, 30))]
        self.dot = None

    def prepare(self, scale):
        self.dot = make_dot_pixmap(look.GOLD, scale)

    def update(self, dt, t):
        a = self.area
        for m in self.motes:
            m[0] += (m[2] + 4 * math.sin(t * 0.7 + m[4])) * dt
            m[1] += m[3] * dt
            if m[1] < a.top():
                m[1] = a.bottom()
            if m[0] < a.left():
                m[0] = a.right()
            elif m[0] > a.right():
                m[0] = a.left()

    def draw(self, p, t, strength=1.0):
        r = self.dot.width() / self.dot.devicePixelRatio() / 2
        for x, y, _, _, phase in self.motes:
            p.setOpacity(strength * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 1.9 + phase))))
            p.drawPixmap(QPointF(x - r, y - r), self.dot)
        p.setOpacity(1.0)


class Fireworks:
    """Hanabi bursts. Each burst is a ring of sparks that slows, falls and fades."""

    LIFE = 1.7

    def __init__(self, seed=3):
        self.rng = random.Random(seed)
        self.sparks = []      # [x, y, vx, vy, age, QColor]

    def clear(self):
        self.sparks.clear()

    def burst(self, x, y, colour, count=36):
        count = min(count, MAX_SPARKS - len(self.sparks))
        gold = look.GOLD
        for k in range(count):
            a = 2 * math.pi * k / max(1, count) + self.rng.uniform(-0.08, 0.08)
            v = self.rng.uniform(55, 85)
            c = QColor(colour) if self.rng.random() > 0.25 else QColor(gold)
            self.sparks.append([x, y, v * math.cos(a), v * math.sin(a), 0.0, c])

    def update(self, dt):
        drag = math.exp(-1.6 * dt)
        for s in self.sparks:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[2] *= drag
            s[3] = s[3] * drag + 28 * dt
            s[4] += dt
        self.sparks = [s for s in self.sparks if s[4] < self.LIFE]

    def draw(self, p):
        for x, y, vx, vy, age, c in self.sparks:
            fade = 1 - age / self.LIFE
            p.setPen(QPen(look.with_alpha(c, fade * 0.55), 1.2))
            p.drawLine(QPointF(x, y), QPointF(x - vx * 0.09, y - vy * 0.09))
            p.setPen(QPen(look.with_alpha(c.lighter(130), fade), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawPoint(QPointF(x, y))


def draw_steam(p, x, y, t, strength):
    """Soft puffs rising from (x, y); stronger = more and brighter puffs. Stateless."""
    n = 4 + int(round(4 * strength))
    p.setPen(Qt.NoPen)
    for k in range(n):
        life = (t * 0.45 + k / n) % 1.0
        px = x - life * 10 + math.sin(life * 5 + k) * 4
        py = y - life * 56
        r = 2.5 + life * 9
        p.setBrush(QColor(245, 242, 236, int(255 * (0.22 + 0.38 * strength) * (1 - life) ** 0.8)))
        p.drawEllipse(QPointF(px, py), r, r)
