"""The still parts of the Hội An street: sky, shophouses, lantern strings and the counter.

build_backdrop draws them once into a pixmap at the screen's scale. the scene
then only copies that pixmap each frame and paints the moving parts on top.
"""
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient

from gui import look
from gui.lanterns import wire_y

COUNTER_TOP = 214
FAR_STRING_Y, NEAR_STRING_Y = 104, 128
BACKDROP_SEED = 11


def build_backdrop(s):
    """Sky, old-town street and counter, drawn once per screen scale."""
    pix = QPixmap(int(look.WIDTH * s), int(look.HEIGHT * s))
    pix.setDevicePixelRatio(s)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    rng = random.Random(BACKDROP_SEED)
    _draw_sky(p, rng)
    _draw_far_roofs(p, rng)
    _draw_lantern_strings(p, rng, y=FAR_STRING_Y, alpha=110)
    _draw_shophouses(p, rng)
    _draw_lantern_strings(p, rng, y=NEAR_STRING_Y, alpha=200)
    _draw_wire(p)
    _draw_counter(p)
    p.end()
    return pix


def _draw_sky(p, rng):
    """Dusk over the river: indigo at the top, plum, then a warm glow at the horizon."""
    sky = QLinearGradient(0, 0, 0, COUNTER_TOP)
    sky.setColorAt(0.0, look.DUSK_TOP)
    sky.setColorAt(0.5, look.DUSK_MID)
    sky.setColorAt(0.78, QColor("#9A4A62"))
    sky.setColorAt(1.0, look.DUSK_LOW)
    p.fillRect(QRectF(0, 0, look.WIDTH, COUNTER_TOP), sky)
    p.setPen(Qt.NoPen)
    for _ in range(30):
        p.setBrush(QColor(255, 245, 225, rng.randint(50, 140)))
        p.drawEllipse(QPointF(rng.uniform(0, 480), rng.uniform(4, 80)), 0.7, 0.7)
    moon = QPainterPath()
    moon.addEllipse(QPointF(446, 34), 11, 11)
    bite = QPainterPath()
    bite.addEllipse(QPointF(452, 30), 10, 10)
    p.setBrush(QColor("#FBE9B7"))
    p.drawPath(moon.subtracted(bite))


def _draw_far_roofs(p, rng):
    """A dim row of roofs further down the street, for depth."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#3A2A4E"))
    x = -10
    while x < look.WIDTH:
        w, top = rng.uniform(50, 80), rng.uniform(96, 116)
        p.drawPolygon(QPolygonF([QPointF(x - 4, top + 8), QPointF(x + 8, top), QPointF(x + w - 8, top),
                                 QPointF(x + w + 4, top + 8), QPointF(x + w + 4, COUNTER_TOP),
                                 QPointF(x - 4, COUNTER_TOP)]))
        x += w + rng.uniform(-4, 6)


def _draw_lantern_strings(p, rng, y, alpha):
    """Strings of small silk lanterns across the street; nearer strings are brighter."""
    colours = ["#E8473F", "#F4B942", "#E8862A", "#C2398F", "#3E9B57", "#E8473F"]
    p.setPen(QPen(QColor(20, 12, 20, alpha), 0.8))
    sag = QPainterPath(QPointF(0, y))
    sag.quadTo(QPointF(240, y + 16), QPointF(480, y))
    p.drawPath(sag)
    p.setPen(Qt.NoPen)
    for k in range(17):
        x = 10 + k * 28 + rng.uniform(-3, 3)
        u = x / 480
        line_y = y + 32 * u * (1 - u)
        colour = QColor(rng.choice(colours))
        glow = QRadialGradient(QPointF(x, line_y + 7), 9)
        glow.setColorAt(0, look.with_alpha(colour.lighter(140), alpha / 400))
        glow.setColorAt(1, look.with_alpha(colour, 0))
        p.setBrush(glow)
        p.drawEllipse(QPointF(x, line_y + 7), 9, 9)
        colour.setAlpha(alpha + 40 if alpha < 215 else 255)
        p.setBrush(colour)
        p.drawEllipse(QPointF(x, line_y + 7), 3.2, 4.2)


def _draw_shophouses(p, rng):
    """Hội An shophouses: ochre walls, terracotta tile roofs, teal shutters, warm doorways."""
    walls = [look.WALL, QColor("#E3B656"), QColor("#C99236"), QColor("#E8C36A")]
    x = -14
    while x < look.WIDTH:
        w, h = rng.uniform(78, 104), rng.uniform(64, 84)
        top = COUNTER_TOP - h
        wall = rng.choice(walls).darker(135)
        p.setPen(Qt.NoPen)
        p.setBrush(wall)
        p.drawRect(QRectF(x, top, w, h))

        roof = QPolygonF([QPointF(x - 7, top + 2), QPointF(x + 9, top - 15), QPointF(x + w - 9, top - 15),
                          QPointF(x + w + 7, top + 2)])
        p.setBrush(look.ROOF.darker(115))
        p.drawPolygon(roof)
        p.setPen(QPen(look.ROOF.darker(160), 0.9))
        for tx in range(int(x - 2), int(x + w + 4), 5):
            p.drawLine(QPointF(tx, top + 1), QPointF(tx + 3, top - 13))
        p.setPen(Qt.NoPen)
        p.setBrush(look.ROOF.darker(170))
        p.drawRect(QRectF(x + 7, top - 17, w - 14, 3))

        eave_y = top + h * 0.48
        p.setBrush(look.ROOF.darker(130))
        p.drawPolygon(QPolygonF([QPointF(x - 3, eave_y + 6), QPointF(x + 4, eave_y), QPointF(x + w - 4, eave_y),
                                 QPointF(x + w + 3, eave_y + 6)]))

        for k in range(2):
            wx = x + w * (0.22 + 0.42 * k)
            p.setBrush(QColor(255, 196, 110, 200))
            p.drawRect(QRectF(wx, top + 10, 14, 15))
            p.setBrush(look.SHUTTER.darker(120))
            p.drawRect(QRectF(wx - 6, top + 10, 6, 15))
            p.drawRect(QRectF(wx + 14, top + 10, 6, 15))

        door_w = w * 0.42
        door_x = x + (w - door_w) / 2
        light = QLinearGradient(0, eave_y + 8, 0, COUNTER_TOP)
        light.setColorAt(0, QColor("#FFCB7A"))
        light.setColorAt(1, QColor("#E58E3C"))
        p.setBrush(light)
        p.drawRect(QRectF(door_x, eave_y + 10, door_w, COUNTER_TOP - eave_y - 10))
        p.setBrush(look.SHUTTER.darker(110))
        p.drawRect(QRectF(door_x - 8, eave_y + 10, 8, COUNTER_TOP - eave_y - 10))
        p.drawRect(QRectF(door_x + door_w, eave_y + 10, 8, COUNTER_TOP - eave_y - 10))

        if rng.random() < 0.6:
            corner = x + (w - 6 if rng.random() < 0.5 else 6)
            for _ in range(26):
                bx = corner + rng.uniform(-14, 14)
                by = top + rng.uniform(-4, 26)
                green = rng.random() < 0.35
                p.setBrush(QColor("#2E6B3A") if green else QColor(rng.choice(["#D6307E", "#E0459A", "#B8266A"])))
                p.drawEllipse(QPointF(bx, by), 2.4, 2.1)
        x += w + rng.uniform(4, 10)


def _draw_wire(p):
    """The wire the big drink lanterns hang from."""
    wire = QPainterPath(QPointF(0, wire_y(0)))
    for x in range(8, look.WIDTH + 1, 8):
        wire.lineTo(QPointF(x, wire_y(x)))
    p.setPen(QPen(QColor("#0C0C14"), 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawPath(wire)


def _draw_counter(p):
    """Teak counter top over a band of patterned cement tiles, dark wood below for the text."""
    top = COUNTER_TOP
    p.setPen(Qt.NoPen)
    plank = QLinearGradient(0, top - 5, 0, top + 2)
    plank.setColorAt(0, QColor("#B9824F"))
    plank.setColorAt(1, QColor("#8A5A33"))
    p.fillRect(QRectF(0, top - 5, look.WIDTH, 7), plank)
    _draw_tiles(p, top + 2, 12)
    p.fillRect(QRectF(0, top + 14, look.WIDTH, 1.5), look.GOLD.darker(130))
    body = QLinearGradient(0, top + 15, 0, look.HEIGHT)
    body.setColorAt(0, QColor("#3A2216"))
    body.setColorAt(1, QColor("#1E120C"))
    p.fillRect(QRectF(0, top + 15.5, look.WIDTH, look.HEIGHT - top), body)
    p.setPen(QPen(QColor(0, 0, 0, 70), 1))
    for x in range(80, look.WIDTH, 80):
        p.drawLine(QPointF(x, top + 18), QPointF(x, look.HEIGHT))
    p.setPen(QPen(QColor(255, 230, 190, 70), 1))
    p.drawLine(QPointF(0, top - 5), QPointF(look.WIDTH, top - 5))


def _draw_tiles(p, y, size):
    """A row of Vietnamese encaustic cement tiles (gạch bông): cream, teal petals, red corners."""
    p.save()
    p.setClipRect(QRectF(0, y, look.WIDTH, size))
    p.setPen(Qt.NoPen)
    for i in range(int(look.WIDTH // size) + 1):
        x = i * size
        c = QPointF(x + size / 2, y + size / 2)
        p.setBrush(QColor("#EFE3C8"))
        p.drawRect(QRectF(x, y, size, size))
        p.setBrush(QColor("#B8442F"))
        for cx, cy in ((x, y), (x + size, y), (x, y + size), (x + size, y + size)):
            p.drawEllipse(QPointF(cx, cy), size * 0.28, size * 0.28)
        p.setBrush(look.JADE)
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            p.drawEllipse(QPointF(c.x() + dx * size * 0.2, c.y() + dy * size * 0.2), size * 0.14, size * 0.14)
        p.setBrush(look.GOLD)
        p.drawEllipse(c, size * 0.1, size * 0.1)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawRect(QRectF(x + size - 0.6, y, 0.6, size))
    p.setBrush(QColor(10, 6, 12, 60))
    p.drawRect(QRectF(0, y, look.WIDTH, size))
    p.restore()
