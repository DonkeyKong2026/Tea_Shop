"""The Hội An street scene: one QPainter widget at a fixed 480x320 logical size.

The static backdrop and counter are drawn once into a cached pixmap; each frame
only blits that and paints the moving parts (lanterns, cup, particles, text).
On a bigger window everything is scaled up evenly (x2 in --sim).
"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QWidget

from gui import look
from gui.cup import TOTAL_STEPS, CupAnimation, CupArt, draw_cup
from gui.effects import Fireflies, Fireworks
from gui.icons import draw_icon
from gui.lanterns import LanternRow, idle_glow, idle_lit, lantern_at, select_kick, wire_y
from gui.screens import Screen

# Frame rates on the Pi. The 3.5-inch SPI screen can't show much more than 12 fps,
# and drawing less often on the idle and pay screens leaves the CPU free to time
# the range finder's echoes accurately. --sim passes its own, higher rates.
IDLE_FPS = 8          # idle, pay and error screens
ACTIVE_FPS = 12       # welcome, menu, making, ready

COUNTER_TOP = 214     # things stand on the counter at this height
BREW_RECT = QRectF(338, 244, 126, 52)
CANCEL_RECT = QRectF(338, 244, 126, 52)
CONTINUE_RECT = QRectF(170, 270, 140, 42)
RESET_RECT = QRectF(180, 204, 120, 46)

# Sleeping cat sprite (cat_sheet.png frames are 111x90).
CAT_SIZE = (55.5, 45)
CAT_STILL_BOX = (13, 16, 84, 70)
CAT_X = 472 - 55.5   # asleep at the right end of the counter
FIREWORK_TIMES = [0.0, 0.7, 1.5, 2.3, 3.1, 3.9]
FIREWORK_SPOTS = [(240, 72), (120, 88), (360, 80), (240, 96), (120, 64), (360, 100)]   # gaps between lanterns


def fps_for(screen, active_fps=ACTIVE_FPS, idle_fps=IDLE_FPS):
    """Frame rate for a screen: full rate while something is moving, lower while waiting."""
    return active_fps if screen in (Screen.WELCOME, Screen.MENU, Screen.MAKING, Screen.READY) else idle_fps


class NightMarketScene(QWidget):
    touched = Signal()               # any tap, anywhere
    continue_clicked = Signal()      # welcome: Continue
    lantern_tapped = Signal(int)     # menu: a lantern (or its label) was tapped
    brew_clicked = Signal()          # menu: ORDER
    cancel_clicked = Signal()        # pay: Cancel
    reset_clicked = Signal()

    def __init__(self, menu, fps=(ACTIVE_FPS, IDLE_FPS), parent=None):
        super().__init__(parent)
        self.menu = menu
        self.active_fps, self.idle_fps = fps
        self.screen = Screen.SLEEP
        self.selected = None
        self.select_time = None
        self.chosen = 0
        self.error_text = ""
        self.cup = CupAnimation()
        self.cup_art = CupArt()
        self.cat_sheet = None
        self.cat_still = None
        self.lanterns = LanternRow(menu)
        self.fireflies = Fireflies()
        self.fireworks = Fireworks()
        self.next_burst = 0
        self.t0 = time.monotonic()
        self.last = 0.0
        self.screen_since = 0.0
        self.cache = None
        self.cache_scale = None

        self.setMinimumSize(look.WIDTH, look.HEIGHT)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000 // self.idle_fps)

    # ---- state from the window -------------------------------------------
    def now(self):
        return time.monotonic() - self.t0

    def set_screen(self, screen):
        if screen is self.screen:
            return
        self.screen = screen
        self.screen_since = self.now()
        self.timer.setInterval(1000 // fps_for(screen, self.active_fps, self.idle_fps))
        if screen is not Screen.MENU:
            self.selected = None
        if screen is Screen.READY:
            self.fireworks.clear()
            self.next_burst = 0
            self.cup.finish()
        self.update()

    def select(self, index):
        self.selected = index
        self.select_time = self.now()
        self.update()

    def start_making(self, index):
        self.chosen = index
        self.cup.reset()

    # ---- animation clock ----------------------------------------------------
    def tick(self):
        t = self.now()
        dt = max(0.0, min(0.25, t - self.last))
        self.last = t
        self.lanterns.ease_towards(self.glow_targets(t), dt)
        if self.screen in (Screen.SLEEP, Screen.WELCOME, Screen.MENU):
            self.fireflies.update(dt, t)
        if self.screen in (Screen.MAKING, Screen.READY):
            self.cup.advance(dt)
        if self.screen is Screen.READY:
            age = t - self.screen_since
            while self.next_burst < len(FIREWORK_TIMES) and age >= FIREWORK_TIMES[self.next_burst]:
                x, y = FIREWORK_SPOTS[self.next_burst % len(FIREWORK_SPOTS)]
                self.fireworks.burst(x, y, self.menu[self.chosen].glow)
                self.next_burst += 1
            self.fireworks.update(dt)
        self.update()

    def glow_targets(self, t):
        n = len(self.menu)
        if self.screen is Screen.SLEEP:
            lit = idle_lit(t, n)
            return [idle_glow(t) if i == lit else 0.0 for i in range(n)]
        if self.screen is Screen.WELCOME:
            return [0.55] * n
        if self.screen is Screen.PAY:
            return [1.0 if i == self.chosen else 0.15 for i in range(n)]
        if self.screen is Screen.MENU:
            if self.selected is None:
                return [0.55] * n
            return [1.0 if i == self.selected else 0.22 for i in range(n)]
        if self.screen is Screen.MAKING:
            return [1.0 if i == self.chosen else 0.0 for i in range(n)]
        if self.screen is Screen.READY:
            return [1.0 if i == self.chosen else 0.3 for i in range(n)]
        return [0.0] * n

    # ---- geometry -----------------------------------------------------------
    def _geometry(self):
        s = min(self.width() / look.WIDTH, self.height() / look.HEIGHT)
        return s, (self.width() - look.WIDTH * s) / 2, (self.height() - look.HEIGHT * s) / 2

    def to_logical(self, pos):
        s, ox, oy = self._geometry()
        return (pos.x() - ox) / s, (pos.y() - oy) / s

    def mousePressEvent(self, event):
        x, y = self.to_logical(event.position())
        action = None
        if self.screen is Screen.WELCOME and CONTINUE_RECT.adjusted(-6, -6, 6, 6).contains(x, y):
            action = self.continue_clicked.emit
        elif self.screen is Screen.PAY and CANCEL_RECT.adjusted(-6, -6, 6, 6).contains(x, y):
            action = self.cancel_clicked.emit
        elif self.screen is Screen.MENU:
            index = lantern_at(x, y, len(self.menu))
            if index is not None:
                action = lambda: self.lantern_tapped.emit(index)
            elif self.selected is not None and BREW_RECT.adjusted(-6, -6, 6, 6).contains(x, y):
                action = self.brew_clicked.emit
        elif self.screen is Screen.ERROR and RESET_RECT.adjusted(-6, -6, 6, 6).contains(x, y):
            action = self.reset_clicked.emit
        self.touched.emit()        # a tap in idle only wakes; it never selects
        if action is not None:
            action()

    # ---- painting -----------------------------------------------------------
    def paintEvent(self, event):
        s, ox, oy = self._geometry()
        if s != self.cache_scale:
            self._prepare(s)
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.black)
        p.translate(ox, oy)
        p.scale(s, s)
        p.drawPixmap(0, 0, self.cache)
        p.setRenderHint(QPainter.Antialiasing)
        t = self.now()
        kicks = [select_kick(t - self.select_time) if i == self.selected and self.select_time is not None
                 else 0.0 for i in range(len(self.menu))]
        draw = {
            Screen.SLEEP: self._paint_idle, Screen.WELCOME: self._paint_welcome,
            Screen.MENU: self._paint_menu, Screen.PAY: self._paint_pay,
            Screen.MAKING: self._paint_making, Screen.READY: self._paint_ready, Screen.ERROR: self._paint_error,
        }[self.screen]
        draw(p, t, kicks)
        p.end()

    def _prepare(self, s):
        """Everything static or image-based, pre-scaled once for this screen scale."""
        self.cache = self._build_backdrop(s)
        self.lanterns.prepare(s)
        self.fireflies.prepare(s)
        self.cup_art.prepare(s)
        self.cat_sheet = look.Sheet("cat", *CAT_SIZE, s)
        cat = look.load_asset("cat.png")
        self.cat_still = look.scaled(cat, CAT_SIZE[0], CAT_SIZE[1] - 4, s, CAT_STILL_BOX) if cat is not None else None
        self.cache_scale = s

    @staticmethod
    def _sprite(sheet, still, t):
        frame = sheet.frame(t) if sheet is not None else None
        return frame if frame is not None else still

    def _draw_cat(self, p, t):
        cat = self._sprite(self.cat_sheet, self.cat_still, t)
        if cat is not None:
            h = cat.height() / cat.devicePixelRatio()
            p.drawPixmap(QPointF(CAT_X, COUNTER_TOP + 3 - h), cat)

    def _paint_idle(self, p, t, kicks):
        self._draw_cat(p, t)
        self.fireflies.draw(p, t)
        self.lanterns.draw(p, t, kicks, show_labels=True)
        breathe = 0.5 + 0.5 * math.sin(2 * math.pi * t / 4.0)
        self._caption(p, "Come closer to order a drink", 0.45 + 0.55 * breathe)
        lit = idle_lit(t, len(self.menu))
        self._tea_card(p, self.menu[lit], centred=True, alpha=self.lanterns.glow[lit])

    def _paint_welcome(self, p, t, kicks):
        self._draw_cat(p, t)
        self.fireflies.draw(p, t, 0.8)
        self.lanterns.draw(p, t, kicks, show_labels=True)
        self._text(p, QRectF(0, 226, 480, 28), "Welcome!", look.font("display", 24, True), look.PAPER)
        self._text(p, QRectF(0, 252, 480, 16), "Vietnamese coffee and milk tea, made fresh",
                   look.font("sans", 12), look.GOLD)
        self._button(p, CONTINUE_RECT, "Continue")

    def _paint_pay(self, p, t, kicks):
        tea = self.menu[self.chosen]
        self.lanterns.draw(p, t, kicks, show_labels=False)
        breathe = 0.5 + 0.5 * math.sin(2 * math.pi * t / 2.0)
        self._caption(p, "Tap your card on the sensor", 0.55 + 0.45 * breathe)
        self._tea_card(p, tea, centred=False, alpha=1.0)
        self._button(p, CANCEL_RECT, "Cancel")

    def _paint_menu(self, p, t, kicks):
        self._draw_cat(p, t)
        self.fireflies.draw(p, t, 0.6)
        self.lanterns.draw(p, t, kicks, show_labels=True)
        self._caption(p, "Tap a lantern to choose your drink", 1.0)
        if self.selected is None:
            self._text(p, QRectF(0, 236, 480, 32), "Tea Shop", look.font("display", 26, True), look.PAPER)
            self._text(p, QRectF(0, 270, 480, 18), "Vietnamese coffee  ·  milk tea",
                       look.font("sans", 12), look.GOLD)
        else:
            self._tea_card(p, self.menu[self.selected], centred=False, alpha=1.0)
            self._button(p, BREW_RECT, "Order")

    def _paint_making(self, p, t, kicks):
        tea = self.menu[self.chosen]
        self.lanterns.draw(p, t, kicks, show_labels=False)
        draw_cup(p, self.cup, tea, self.cup_art)
        label = self.cup.label or "Starting your drink"
        self._text(p, QRectF(0, 230, 480, 24), label, look.font("sans", 16, True), look.PAPER)
        self._dots(p, 268, self.cup.steps_done, QColor(tea.glow))
        self._text(p, QRectF(0, 284, 480, 20), f"Making {tea.name}  ·  {tea.local}",
                   look.font("sans", 12), look.with_alpha(look.PAPER, 0.7))

    def _paint_ready(self, p, t, kicks):
        tea = self.menu[self.chosen]
        self.lanterns.draw(p, t, kicks, show_labels=False)
        self.fireworks.draw(p)          # over the market, in front of the lanterns
        draw_cup(p, self.cup, tea, self.cup_art)
        self._text(p, QRectF(0, 230, 480, 30), "Your drink is ready!", look.font("display", 22, True), look.PAPER)
        self._text(p, QRectF(0, 260, 480, 22), "Enjoy!", look.font("display", 16, True), look.GOLD)
        self._text(p, QRectF(0, 286, 480, 18), f"Please take your {tea.name} from the stand",
                   look.font("sans", 12), look.with_alpha(look.PAPER, 0.75))

    def _paint_error(self, p, t, kicks):
        self.lanterns.draw(p, 0.0, kicks, show_labels=False)    # still: no animation here
        p.fillRect(QRectF(0, 0, look.WIDTH, look.HEIGHT), QColor(6, 4, 10, 175))
        panel = QRectF(36, 52, 408, 214)
        p.setPen(QPen(look.BREW, 2))
        p.setBrush(QColor(29, 22, 32, 240))
        p.drawRoundedRect(panel, 10, 10)
        self._text(p, QRectF(36, 64, 408, 18), "Machine stopped",
                   look.font("sans", 12), look.GOLD)
        self._text(p, QRectF(56, 86, 368, 60), self.error_text or "Something went wrong",
                   look.font("sans", 18, True), look.PAPER, wrap=True)
        self._text(p, QRectF(56, 148, 368, 50), "Staff: turn the turntable back to the start, then press Reset.",
                   look.font("sans", 13), look.with_alpha(look.PAPER, 0.85), wrap=True)
        self._button(p, RESET_RECT, "Reset")

    # ---- pieces ---------------------------------------------------------------
    @staticmethod
    def _text(p, rect, text, font, colour, align=Qt.AlignCenter, wrap=False):
        p.setFont(font)
        p.setPen(colour)
        p.drawText(rect, align | (Qt.TextWordWrap if wrap else 0), text)

    def _caption(self, p, text, alpha):
        """One line of instructions on a dark pill, above the counter."""
        caption_f = look.font("sans", 15, True)
        w = QFontMetricsF(caption_f).horizontalAdvance(text) + 32
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(16, 10, 24, 170))
        p.drawRoundedRect(QRectF((look.WIDTH - w) / 2, 170, w, 30), 15, 15)
        self._text(p, QRectF(0, 170, 480, 30), text, caption_f, look.with_alpha(look.PAPER, alpha))

    def _tea_card(self, p, tea, centred, alpha):
        """The drink's badge (its icon in a ring of its colour), with its name, Vietnamese name and blurb."""
        if alpha <= 0.02:
            return
        name_f, local_f, blurb_f = look.font("display", 20, True), look.font("sans", 12), look.font("sans", 12)
        text_w = max(QFontMetricsF(name_f).horizontalAdvance(tea.name),
                     QFontMetricsF(local_f).horizontalAdvance(tea.local))
        if centred:
            x0 = (look.WIDTH - (56 + 14 + text_w)) / 2
            ring_y, name_y = 270, 244
        else:
            x0 = 22
            ring_y, name_y = 270, 234
        p.setOpacity(alpha)
        centre = QPointF(x0 + 28, ring_y)
        p.setPen(QPen(QColor(tea.silk), 2.4))
        p.setBrush(QColor(255, 246, 230, 40))
        p.drawEllipse(centre, 27, 27)
        draw_icon(p, tea.icon, centre.x(), centre.y(), 34)
        tx = x0 + 70
        self._text(p, QRectF(tx, name_y, 300, 28), tea.name, name_f, look.PAPER, Qt.AlignLeft | Qt.AlignVCenter)
        self._text(p, QRectF(tx, name_y + 27, 300, 18), tea.local, local_f, QColor(tea.glow),
                   Qt.AlignLeft | Qt.AlignVCenter)
        if not centred:
            self._text(p, QRectF(tx, name_y + 46, 236, 20), tea.blurb, blurb_f,
                       look.with_alpha(look.PAPER, 0.85), Qt.AlignLeft | Qt.AlignVCenter)
        p.setOpacity(1.0)

    def _button(self, p, rect, label):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRoundedRect(rect.translated(0, 3), 10, 10)
        grad = QLinearGradient(0, rect.top(), 0, rect.bottom())
        grad.setColorAt(0, look.BREW.lighter(115))
        grad.setColorAt(1, look.BREW.darker(110))
        p.setBrush(grad)
        p.setPen(QPen(look.with_alpha(look.GOLD, 0.8), 1.2))
        p.drawRoundedRect(rect, 10, 10)
        self._text(p, rect, label, look.font("display", 18, True), look.PAPER)

    def _dots(self, p, y, done, colour):
        gap = 18
        x0 = look.WIDTH / 2 - gap * (TOTAL_STEPS - 1) / 2
        for i in range(TOTAL_STEPS):
            c = QPointF(x0 + i * gap, y)
            if i < done - 1:
                p.setPen(Qt.NoPen)
                p.setBrush(look.GOLD)
                p.drawEllipse(c, 4, 4)
            elif i == done - 1:
                p.setPen(Qt.NoPen)
                p.setBrush(colour)
                p.drawEllipse(c, 5.5, 5.5)
            else:
                p.setPen(QPen(look.with_alpha(look.PAPER, 0.5), 1.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, 4, 4)

    # ---- the cached backdrop -----------------------------------------------------
    def _build_backdrop(self, s):
        """Sky, old-town street and counter, drawn once per screen scale."""
        pix = QPixmap(int(look.WIDTH * s), int(look.HEIGHT * s))
        pix.setDevicePixelRatio(s)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        rng = random.Random(11)
        self._draw_sky(p, rng)
        self._draw_far_roofs(p, rng)
        self._draw_lantern_strings(p, rng, y=104, alpha=110)
        self._draw_shophouses(p, rng)
        self._draw_lantern_strings(p, rng, y=128, alpha=200)
        self._draw_wire(p)
        self._draw_counter(p)
        p.end()
        return pix

    @staticmethod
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

    @staticmethod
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

    @staticmethod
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

    @staticmethod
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

    @staticmethod
    def _draw_wire(p):
        """The wire the big drink lanterns hang from."""
        wire = QPainterPath(QPointF(0, wire_y(0)))
        for x in range(8, look.WIDTH + 1, 8):
            wire.lineTo(QPointF(x, wire_y(x)))
        p.setPen(QPen(QColor("#0C0C14"), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(wire)

    @staticmethod
    def _draw_counter(p):
        """Teak counter top over a band of patterned cement tiles, dark wood below for the text."""
        top = COUNTER_TOP
        p.setPen(Qt.NoPen)
        plank = QLinearGradient(0, top - 5, 0, top + 2)
        plank.setColorAt(0, QColor("#B9824F"))
        plank.setColorAt(1, QColor("#8A5A33"))
        p.fillRect(QRectF(0, top - 5, look.WIDTH, 7), plank)
        NightMarketScene._draw_tiles(p, top + 2, 12)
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

    @staticmethod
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
