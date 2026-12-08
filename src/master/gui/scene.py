"""The Hội An street scene: one QPainter widget at a fixed 480x320 logical size.

The static backdrop and counter are drawn once into a cached pixmap; each frame
only blits that and paints the moving parts (lanterns, cup, particles, text).
On a bigger window everything is scaled up evenly (x2 in --sim).
"""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from gui import look
from gui.backdrop import COUNTER_TOP, build_backdrop
from gui.cup import CupAnimation, CupArt, draw_cup
from gui.effects import Fireflies, Fireworks
from gui.icons import draw_icon
from gui.lanterns import LanternRow, idle_glow, idle_lit, lantern_at, select_kick
from gui.screens import Screen

ACTIVE_SCREENS = (Screen.WELCOME, Screen.MENU, Screen.MAKING, Screen.READY)
BREW_RECT = QRectF(338, 244, 126, 52)
CANCEL_RECT = QRectF(338, 244, 126, 52)
CONTINUE_RECT = QRectF(170, 270, 140, 42)
RESET_RECT = QRectF(180, 204, 120, 46)

# Sleeping cat sprite (cat_sheet.png frames are 111x90).
CAT_SIZE = (55.5, 45)
CAT_STILL_BOX = (13, 16, 84, 70)
CAT_X = 472 - 55.5
FIREWORK_TIMES = [0.0, 0.7, 1.5, 2.3, 3.1, 3.9]
FIREWORK_SPOTS = [(240, 72), (120, 88), (360, 80), (240, 96), (120, 64), (360, 100)]
CAPTION_Y, LINE_Y = 170, 230
TAP_MARGIN = 6
DOT_GAP = 18


def fps_for(screen, active_fps, idle_fps):
    """Frame rate for a screen: full rate while something is moving, lower while waiting."""
    return active_fps if screen in ACTIVE_SCREENS else idle_fps


class StreetScene(QWidget):
    """The whole touchscreen: the street backdrop, the lanterns and whichever screen is showing.

    fps is (active, idle) frames per second, passed in from settings.py by main.py.
    Signals: touched (any tap, anywhere), continue_clicked (welcome screen),
    lantern_tapped(index) (menu: a lantern or its label), brew_clicked (menu:
    Order), cancel_clicked (pay screen), reset_clicked (error screen).
    """

    touched = Signal()
    continue_clicked = Signal()
    lantern_tapped = Signal(int)
    brew_clicked = Signal()
    cancel_clicked = Signal()
    reset_clicked = Signal()

    def __init__(self, menu, fps, parent=None):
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
        if self.screen is Screen.WELCOME and CONTINUE_RECT.adjusted(-TAP_MARGIN, -TAP_MARGIN, TAP_MARGIN, TAP_MARGIN).contains(x, y):
            action = self.continue_clicked.emit
        elif self.screen is Screen.PAY and CANCEL_RECT.adjusted(-TAP_MARGIN, -TAP_MARGIN, TAP_MARGIN, TAP_MARGIN).contains(x, y):
            action = self.cancel_clicked.emit
        elif self.screen is Screen.MENU:
            index = lantern_at(x, y, len(self.menu))
            if index is not None:
                action = lambda: self.lantern_tapped.emit(index)
            elif self.selected is not None and BREW_RECT.adjusted(-TAP_MARGIN, -TAP_MARGIN, TAP_MARGIN, TAP_MARGIN).contains(x, y):
                action = self.brew_clicked.emit
        elif self.screen is Screen.ERROR and RESET_RECT.adjusted(-TAP_MARGIN, -TAP_MARGIN, TAP_MARGIN, TAP_MARGIN).contains(x, y):
            action = self.reset_clicked.emit
        # A tap on the idle screen only wakes the machine; it never selects anything.
        self.touched.emit()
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
        self.cache = build_backdrop(s)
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
        self._text(p, QRectF(0, LINE_Y, look.WIDTH, 24), label, look.font("sans", 16, True), look.PAPER)
        self._dots(p, 268, self.cup.steps_done, self.cup.total_steps, QColor(tea.glow))
        self._text(p, QRectF(0, 284, 480, 20), f"Making {tea.name}  ·  {tea.local}",
                   look.font("sans", 12), look.with_alpha(look.PAPER, 0.7))

    def _paint_ready(self, p, t, kicks):
        tea = self.menu[self.chosen]
        self.lanterns.draw(p, t, kicks, show_labels=False)
        self.fireworks.draw(p)
        draw_cup(p, self.cup, tea, self.cup_art)
        self._text(p, QRectF(0, LINE_Y, look.WIDTH, 30), "Your drink is ready!", look.font("display", 22, True), look.PAPER)
        self._text(p, QRectF(0, 260, 480, 22), "Enjoy!", look.font("display", 16, True), look.GOLD)
        self._text(p, QRectF(0, 286, 480, 18), f"Please take your {tea.name} from the stand",
                   look.font("sans", 12), look.with_alpha(look.PAPER, 0.75))

    def _paint_error(self, p, t, kicks):
        self.lanterns.draw(p, 0.0, kicks, show_labels=False)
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
        p.drawRoundedRect(QRectF((look.WIDTH - w) / 2, CAPTION_Y, w, 30), 15, 15)
        self._text(p, QRectF(0, CAPTION_Y, look.WIDTH, 30), text, caption_f, look.with_alpha(look.PAPER, alpha))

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

    def _dots(self, p, y, done, total, colour):
        """One dot per progress step: finished steps gold, the current one in the drink's colour."""
        x0 = look.WIDTH / 2 - DOT_GAP * (total - 1) / 2
        for i in range(total):
            c = QPointF(x0 + i * DOT_GAP, y)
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
