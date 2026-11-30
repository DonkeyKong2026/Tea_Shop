"""The clear cup that fills while the machine works.

CupAnimation follows the controller's step names. Each step sets a
target stage. the cup's values only ever move forwards towards it, so a fast or
slow machine just makes the next animation start from wherever the cup is.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QPolygonF

from gui import look

FILL = 0.75          # tea fills the cup to about 75 %
PEARLS = 12
TOTAL_STEPS = 7      # four turns, pour, boba + sugar, stir (Serving is the READY screen)

# stage -> (slide, fill, pearls, lid, swirling)
TARGETS = [
    (0.0, 0.0, 0, 0.0, False),     # 0 nothing yet
    (1.0, 0.0, 0, 0.0, False),     # 1 cup slides to centre
    (1.0, FILL, 0, 0.0, False),    # 2 pouring tea
    (1.0, FILL, PEARLS, 0.0, False),   # 3 boba and sugar
    (1.0, FILL, PEARLS, 0.0, True),    # 4 stirring
    (1.0, FILL, PEARLS, 1.0, False),   # 5 lid and straw
]
STEP_STAGE = {"Pouring tea": 2, "Adding boba and sugar": 3, "Stirring": 4}
TURN_STAGE = {1: 1, 4: 5}          # turns 2 and 3 hold

# seconds for each animation
SLIDE_S, POUR_S, PEARLS_S, LID_S = 0.9, 2.5, 2.0, 1.2

JAPANESE = {
    "Pouring tea": "注いでいます",
    "Adding boba and sugar": "タピオカと砂糖",
    "Stirring": "かき混ぜています",
    "Serving": "お待たせしました",
}


def step_label(name, turns):
    """Bilingual caption for a step. `turns` counts this step if it is a turn."""
    if name.startswith("Turning"):
        if turns <= 1:
            return "Starting your drink / はじめます"
        if turns >= 4:
            return "Lid and straw / ふたとストロー"
        return "Turning / 回しています"
    jp = JAPANESE.get(name)
    return f"{name} / {jp}" if jp else name


class CupAnimation:
    def __init__(self):
        self.reset()

    def reset(self):
        self.stage = 0
        self.turns = 0
        self.steps_done = 0
        self.label = ""
        self.slide = 0.0
        self.fill = 0.0
        self.pearls = 0.0
        self.lid = 0.0
        self.swirl = 0.0          # accumulated swirl angle (radians)
        self.sugar_t = None       # seconds since the sugar went in

    @property
    def swirling(self):
        return TARGETS[self.stage][4]

    def on_step(self, name):
        stage = self.stage
        if name.startswith("Turning"):
            self.turns += 1
            stage = TURN_STAGE.get(self.turns, stage)
        else:
            stage = STEP_STAGE.get(name, stage)
        if name != "Serving":
            self.steps_done = min(TOTAL_STEPS, self.steps_done + 1)
        if stage >= 3 > self.stage:
            self.sugar_t = 0.0
        self.stage = max(self.stage, stage)    # never backwards
        self.label = step_label(name, self.turns)

    def targets(self):
        return TARGETS[self.stage]

    def advance(self, dt):
        slide, fill, pearls, lid, swirling = TARGETS[self.stage]
        self.slide = min(slide, self.slide + dt / SLIDE_S) if slide > self.slide else self.slide
        self.fill = min(fill, self.fill + dt * FILL / POUR_S) if fill > self.fill else self.fill
        self.pearls = min(pearls, self.pearls + dt * PEARLS / PEARLS_S) if pearls > self.pearls else self.pearls
        self.lid = min(lid, self.lid + dt / LID_S) if lid > self.lid else self.lid
        if swirling:
            self.swirl += dt * 2.6
        if self.sugar_t is not None:
            self.sugar_t += dt

    def finish(self):
        """Jump to the finished cup (used for the READY screen)."""
        self.stage = len(TARGETS) - 1
        self.slide, self.fill, self.pearls, self.lid = 1.0, FILL, float(PEARLS), 1.0


# compiling
CUP_BOTTOM = 217          # the cup stands on the counter here
CENTRE_X, START_X = 240, 560

# visible box in the image, and the inside of the cup (row, left x, right x)
CUP_ART_BOX = (14, 34, 84, 140)
CUP_ART_INSIDE = [(48, 18, 93), (60, 20, 91), (80, 22, 89), (100, 24, 87),
                  (120, 26, 85), (140, 28, 83), (160, 30, 81), (166, 32, 80)]
CUP_ART_RIM = (40, 14, 97)
CUP_ART_HEIGHT = 102      # screen pixels the cup image is scaled to
GLASS_INSET = 2.5         # image pixels between the outline and the liquid


class CupShape:
    """Outline of the cup in screen pixels, relative to the cup's centre x."""

    def __init__(self, inside, rim_y, rim_hw, top, width, height):
        self.inside = inside          # [(y, half width)] from top to bottom
        self.rim_y, self.rim_hw = rim_y, rim_hw
        self.top, self.width, self.height = top, width, height
        self.in_top, self.in_bottom = inside[0][0], inside[-1][0]

    def half_width(self, y):
        pts = self.inside
        if y <= pts[0][0]:
            return pts[0][1]
        for (y0, w0), (y1, w1) in zip(pts, pts[1:]):
            if y <= y1:
                return w0 + (w1 - w0) * (y - y0) / (y1 - y0)
        return pts[-1][1]

    def inside_path(self, cx):
        poly = [QPointF(cx - w, y) for y, w in self.inside]
        poly += [QPointF(cx + w, y) for y, w in reversed(self.inside)]
        path = QPainterPath()
        path.addPolygon(QPolygonF(poly))
        path.closeSubpath()
        return path


def art_shape():
    k = CUP_ART_HEIGHT / CUP_ART_BOX[3]
    top = CUP_BOTTOM - CUP_ART_HEIGHT

    def to_y(row):
        return top + (row - CUP_ART_BOX[1]) * k

    inside = [(to_y(row), ((right - left) / 2 - GLASS_INSET) * k) for row, left, right in CUP_ART_INSIDE]
    rim_row, rim_l, rim_r = CUP_ART_RIM
    return CupShape(inside, to_y(rim_row), (rim_r - rim_l) / 2 * k, top, CUP_ART_BOX[2] * k, CUP_ART_HEIGHT)


def code_shape():
    top = CUP_BOTTOM - 93
    return CupShape([(top + 3, 35), (CUP_BOTTOM - 3, 26)], top, 38, top, 76, 93)


class CupArt:
    """The cup's images, loaded once and pre-scaled for the screen (None: drawn in code)."""

    def __init__(self):
        self.scale = None
        cup = look.load_asset("cup.png")
        self.shape = art_shape() if cup is not None else code_shape()
        self.glass_src = cup.copy(*CUP_ART_BOX) if cup is not None else None
        self.glass = self.pearl = None

    def prepare(self, scale):
        if scale == self.scale:
            return
        self.scale = scale
        if self.glass_src is not None:
            self.glass = look.scaled(self.glass_src, self.shape.width, self.shape.height, scale)
        pearl = look.load_asset("pearl.png")
        if pearl is not None:
            self.pearl = look.scaled(pearl, 11, 11, scale, (4, 2, 12, 12))


def _ease_out(x):
    return 1 - (1 - x) ** 3


def _bounce(x):
    """easeOutBounce: falls and settles with a small bounce."""
    n, d = 7.5625, 2.75
    if x < 1 / d:
        return n * x * x
    if x < 2 / d:
        x -= 1.5 / d
        return n * x * x + 0.75
    if x < 2.5 / d:
        x -= 2.25 / d
        return n * x * x + 0.9375
    x -= 2.625 / d
    return n * x * x + 0.984375


def draw_cup(p, cup, tea, t, art):
    shape = art.shape
    cx = START_X + (CENTRE_X - START_X) * _ease_out(cup.slide)
    tea_col, glow_col = QColor(tea.tea), QColor(tea.glow)
    in_top, in_bottom = shape.in_top, shape.in_bottom

    # shadow on the counter (+ a faint glass body when drawn in code)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 80))
    p.drawEllipse(QRectF(cx - shape.width / 2, CUP_BOTTOM - 4, shape.width, 8))
    if art.glass is None:
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawPath(shape.inside_path(cx))

    p.save()
    p.setClipPath(shape.inside_path(cx))
    if cup.fill > 0.001:
        level = in_bottom - cup.fill * (in_bottom - in_top)
        grad = QLinearGradient(0, level, 0, in_bottom)
        grad.setColorAt(0, tea_col.lighter(122))      # light at the surface, deeper below
        grad.setColorAt(0.55, tea_col)
        grad.setColorAt(1, tea_col.darker(135))
        p.setBrush(grad)
        p.drawRect(QRectF(cx - shape.rim_hw, level, 2 * shape.rim_hw, in_bottom - level + 2))
        p.setBrush(look.with_alpha(QColor("#FFF6E8"), 0.35))
        hw = shape.half_width(level)
        p.drawEllipse(QRectF(cx - hw, level - 2, 2 * hw, 4))
        if cup.swirling:
            p.setPen(QPen(look.with_alpha(tea_col.darker(150), 0.75), 2.0, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            mid = (level + in_bottom) / 2 - 6
            for k, (w, h) in enumerate(((44, 26), (26, 14))):
                a = cup.swirl * 57.3 * (1 if k == 0 else 1.4) + k * 140
                p.drawArc(QRectF(cx - w / 2, mid - h / 2, w, h), int(a * 16), 120 * 16)
            p.setPen(Qt.NoPen)

    # pearls: fall from the rim and bounce, then circle while stirring
    pearls = []
    for i in range(min(int(math.ceil(cup.pearls)), PEARLS)):
        a = i * 2.39996 + cup.swirl
        rest_y = in_bottom - 5 - (i // 4) * 7 + math.sin(a) * 2
        reach = max(4.0, shape.half_width(rest_y) - 5)
        rest_x = cx + reach * (0.2 + 0.4 * (i % 3)) * math.cos(a)
        prog = max(0.0, min(1.0, cup.pearls - i))
        y = (in_top - 4) + (rest_y - (in_top - 4)) * _bounce(prog)
        pearls.append((math.sin(a), rest_x, y))
    for depth, x, y in sorted(pearls):
        if art.pearl is not None:
            p.setOpacity(0.8 + 0.2 * (depth + 1) / 2)
            p.drawPixmap(QPointF(x - 5.5, y - 5.5), art.pearl)
            p.setOpacity(1.0)
        else:
            shade = 0.75 + 0.25 * (depth + 1) / 2
            p.setBrush(QColor(int(48 * shade), int(28 * shade), int(22 * shade)))
            p.drawEllipse(QPointF(x, y), 4.2, 4.2)
            p.setBrush(QColor(255, 255, 255, 70))
            p.drawEllipse(QPointF(x - 1.3, y - 1.4), 1.2, 1.2)
    p.restore()

    # the straw goes in before the glass, so the glass sits over it
    straw_p = max(0.0, min(1.0, (cup.lid - 0.4) / 0.6))
    if straw_p > 0:
        _draw_straw(p, cx, straw_p, glow_col, in_bottom - 4)

    # glass on top of the tea
    if art.glass is not None:
        p.drawPixmap(QPointF(cx - shape.width / 2, shape.top), art.glass)
    else:
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(look.with_alpha(look.PAPER, 0.8), 1.6))
        p.drawPath(shape.inside_path(cx))
        p.setPen(QPen(QColor(255, 255, 255, 80), 3))
        p.drawLine(QPointF(cx - shape.rim_hw + 8, shape.rim_y + 10), QPointF(cx - shape.rim_hw + 14, in_bottom - 12))
        p.setPen(QPen(look.with_alpha(look.PAPER, 0.9), 2.2))
        p.drawLine(QPointF(cx - shape.rim_hw - 1, shape.rim_y), QPointF(cx + shape.rim_hw + 1, shape.rim_y))

    # lid seals on from above
    lid_p = max(0.0, min(1.0, cup.lid / 0.5))
    if lid_p > 0:
        hw = shape.rim_hw
        y = shape.rim_y - 30 * (1 - _ease_out(lid_p))
        p.setOpacity(lid_p)
        p.setPen(QPen(look.with_alpha(look.PAPER, 0.9), 1.4))
        p.setBrush(QColor(255, 255, 255, 50))
        dome = QPainterPath(QPointF(cx - hw - 1, y))
        dome.cubicTo(QPointF(cx - hw + 6, y - 18), QPointF(cx + hw - 6, y - 18), QPointF(cx + hw + 1, y))
        dome.closeSubpath()
        p.drawPath(dome)
        p.setBrush(look.with_alpha(look.PAPER, 0.85))
        p.drawRoundedRect(QRectF(cx - hw - 2, y - 2, 2 * hw + 4, 5), 2, 2)
        p.setOpacity(1.0)

    # sugar sparkle for a couple of seconds after the boba goes in
    if cup.sugar_t is not None and cup.sugar_t < 2.6:
        fade = 1 - cup.sugar_t / 2.6
        p.setPen(QPen(look.with_alpha(QColor("#FFFFFF"), 0.9 * fade), 1.2))
        for k in range(8):
            phase = (t * 1.7 + k * 0.37) % 1.0
            x = cx - 22 + (k * 37) % 44
            y = shape.rim_y - 18 + phase * 34
            s = 2.5 * (1 - abs(phase - 0.5) * 2)
            p.drawLine(QPointF(x - s, y), QPointF(x + s, y))
            p.drawLine(QPointF(x, y - s), QPointF(x, y + s))
    return cx


def _draw_straw(p, cx, prog, colour, bottom):
    top = 84
    drop = (1 - _ease_out(prog)) * -90
    p.save()
    p.setOpacity(min(1.0, prog * 2))
    p.translate(cx + 6, top + drop)
    p.rotate(7)
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    p.drawRoundedRect(QRectF(-3.5, 0, 7, bottom - top), 2, 2)
    p.setBrush(QColor(255, 255, 255, 90))
    p.drawRect(QRectF(-1.8, 0, 1.6, bottom - top))
    p.restore()


