"""The night-market scene: one QPainter widget at a fixed 480x320 logical size.

The static backdrop and counter are drawn once into a cached pixmap; each frame
only blits that and paints the moving parts (lanterns, cup, particles, text).
On a bigger window everything is scaled up evenly (x2 in --sim).
"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QWidget

from gui import look
from gui.cup import TOTAL_STEPS, CupAnimation, CupArt, draw_cup
from gui.effects import Fireflies, Fireworks, draw_steam
from gui.lanterns import LanternRow, idle_glow, idle_lit, lantern_at, select_kick
from gui.screens import Screen

IDLE_FPS = 8          # idle, heating and error screens (protects the wake sensor timing)
ACTIVE_FPS = 12       # menu, making, ready (the SPI screen can't show more)

COUNTER_TOP = 214     # things stand on the counter at this height
BREW_RECT = QRectF(338, 244, 126, 52)
RESET_RECT = QRectF(180, 204, 120, 46)
BRAZIER_X = 236       # centred, so the steam rises in the gap between lanterns 2 and 3

# Art placement (image pixels -> screen). See gui/assets/spritecook-assets.json.
BACKDROP_SCALE = 0.53                         # 960x540 -> 509x286, sides cropped, stalls above the counter
COUNTER_BOX = (21, 114, 917, 233)             # visible stall front in counter.png
COUNTER_ART_TOP = 204                         # its plank top lands here
BRAZIER_SIZE = (60, 94)                       # brazier sheet frame (89x140) on screen
BRAZIER_STILL_BOX = (39, 2, 108, 169)
BRAZIER_SPOUT = (55, 29)                      # spout tip inside the sprite, screen pixels
CAT_SIZE = (55.5, 45)                         # cat sheet frame (111x90) on screen
CAT_STILL_BOX = (13, 16, 84, 70)
CAT_X = 472 - 55.5                            # asleep at the right end of the counter
COLD_F, READY_F = 50.0, 90.0
FIREWORK_TIMES = [0.0, 0.7, 1.5, 2.3, 3.1, 3.9]
FIREWORK_SPOTS = [(240, 72), (120, 88), (360, 80), (240, 96), (120, 64), (360, 100)]   # gaps between lanterns


def heat_progress(temp_f, cold=COLD_F, ready=READY_F):
    """How far the tea is from cold to ready, 0..1."""
    return max(0.0, min(1.0, (temp_f - cold) / (ready - cold)))


def fps_for(screen):
    return ACTIVE_FPS if screen in (Screen.MENU, Screen.MAKING, Screen.READY) else IDLE_FPS


class NightMarketScene(QWidget):
    touched = Signal()               # any tap, anywhere
    lantern_tapped = Signal(int)     # menu: a lantern (or its label) was tapped
    brew_clicked = Signal()
    reset_clicked = Signal()

    def __init__(self, menu, parent=None):
        super().__init__(parent)
        self.menu = menu
        self.screen = Screen.SLEEP
        self.selected = None
        self.select_time = None
        self.chosen = 0
        self.reading = None
        self.error_text = ""
        self.cup = CupAnimation()
        self.cup_art = CupArt()
        self.brazier_sheet = self.cat_sheet = None
        self.brazier_still = self.cat_still = None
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
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000 // IDLE_FPS)

    # ---- state from the window -------------------------------------------
    def now(self):
        return time.monotonic() - self.t0

    def set_screen(self, screen):
        if screen is self.screen:
            return
        self.screen = screen
        self.screen_since = self.now()
        self.timer.setInterval(1000 // fps_for(screen))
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
        if self.screen in (Screen.SLEEP, Screen.MENU):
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
        if self.screen is Screen.MENU:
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
            Screen.SLEEP: self._paint_idle, Screen.MENU: self._paint_menu, Screen.WAIT: self._paint_wait,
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
        self.brazier_sheet = look.Sheet("brazier", *BRAZIER_SIZE, s)
        self.cat_sheet = look.Sheet("cat", *CAT_SIZE, s)
        still = look.load_asset("brazier.png")
        self.brazier_still = look.scaled(still, *BRAZIER_SIZE, s, BRAZIER_STILL_BOX) if still is not None else None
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
        self._caption(p, "Come closer to pick your tea", "どうぞ、お近くへ", 0.45 + 0.55 * breathe)
        lit = idle_lit(t, len(self.menu))
        self._tea_card(p, self.menu[lit], centred=True, alpha=self.lanterns.glow[lit])

    def _paint_menu(self, p, t, kicks):
        self._draw_cat(p, t)
        self.fireflies.draw(p, t, 0.6)
        self.lanterns.draw(p, t, kicks, show_labels=True)
        self._caption(p, "Tap a lantern to choose your tea", "お好きな提灯をどうぞ", 1.0)
        if self.selected is None:
            self._text(p, QRectF(0, 234, 480, 34), "ボバ茶屋", look.font("serif", 26, True), look.PAPER)
            self._text(p, QRectF(0, 272, 480, 18), "BOBA TEA HOUSE  ·  お好みをどうぞ",
                       look.font("sans", 12), look.GOLD)
        else:
            self._tea_card(p, self.menu[self.selected], centred=False, alpha=1.0)
            self._button(p, BREW_RECT, "BREW  作る")

    def _paint_wait(self, p, t, kicks):
        self.lanterns.draw(p, t, kicks, show_labels=False)
        temp = self.reading.temp_f if self.reading is not None else COLD_F
        progress = heat_progress(temp)
        self._draw_cat(p, t)
        self._draw_brazier(p, t, progress)
        self._text(p, QRectF(0, 230, 480, 28), "Warming the tea", look.font("serif", 20, True), look.PAPER)
        self._text(p, QRectF(0, 258, 480, 18), "お茶を温めています", look.font("sans", 12), look.GOLD)
        if self.reading is None:
            status = "Checking the temperature…"
        elif self.reading.minutes_left is None:
            status = f"Almost ready…   {self.reading.temp_f:.1f} °F"
        else:
            status = f"Ready in about {self.reading.minutes_left} min   {self.reading.temp_f:.1f} °F"
        self._text(p, QRectF(0, 282, 480, 22), status, look.font("sans", 14), look.with_alpha(look.PAPER, 0.85))

    def _paint_making(self, p, t, kicks):
        tea = self.menu[self.chosen]
        self.lanterns.draw(p, t, kicks, show_labels=False)
        draw_cup(p, self.cup, tea, t, self.cup_art)
        label = self.cup.label or "Starting your drink / はじめます"
        self._text(p, QRectF(0, 230, 480, 24), label, look.font("sans", 16, True), look.PAPER)
        self._dots(p, 268, self.cup.steps_done, QColor(tea.glow))
        self._text(p, QRectF(0, 284, 480, 20), f"Making {tea.name}  ·  {tea.jp}",
                   look.font("sans", 12), look.with_alpha(look.PAPER, 0.7))

    def _paint_ready(self, p, t, kicks):
        tea = self.menu[self.chosen]
        self.lanterns.draw(p, t, kicks, show_labels=False)
        self.fireworks.draw(p)          # over the market, in front of the lanterns
        draw_cup(p, self.cup, tea, t, self.cup_art)
        self._text(p, QRectF(0, 230, 480, 30), "Your drink is ready!", look.font("serif", 22, True), look.PAPER)
        self._text(p, QRectF(0, 260, 480, 22), "お待たせしました", look.font("serif", 16, True), look.GOLD)
        self._text(p, QRectF(0, 286, 480, 18), f"Please take your {tea.name}",
                   look.font("sans", 12), look.with_alpha(look.PAPER, 0.75))

    def _paint_error(self, p, t, kicks):
        self.lanterns.draw(p, 0.0, kicks, show_labels=False)    # still: no animation here
        p.fillRect(QRectF(0, 0, look.WIDTH, look.HEIGHT), QColor(6, 4, 10, 175))
        panel = QRectF(36, 52, 408, 214)
        p.setPen(QPen(look.BREW, 2))
        p.setBrush(QColor(29, 22, 32, 240))
        p.drawRoundedRect(panel, 10, 10)
        self._text(p, QRectF(36, 64, 408, 18), "Machine stopped  ·  申し訳ございません",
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

    def _caption(self, p, english, japanese, alpha):
        main_f = look.font("sans", 15, True)
        w = QFontMetricsF(main_f).horizontalAdvance(english) + 28
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(10, 8, 22, 150))        # scrim: the market lights sit right behind the caption
        p.drawRoundedRect(QRectF((look.WIDTH - w) / 2, 167, w, 36), 10, 10)
        self._text(p, QRectF(0, 168, 480, 20), english, main_f, look.with_alpha(look.PAPER, alpha))
        self._text(p, QRectF(0, 187, 480, 14), japanese, look.font("sans", 11), look.with_alpha(look.GOLD, alpha))

    def _tea_card(self, p, tea, centred, alpha):
        """Kanji in a ring of the tea's glow colour, with name, Japanese name (and blurb)."""
        if alpha <= 0.02:
            return
        name_f, jp_f, blurb_f = look.font("serif", 22, True), look.font("sans", 12), look.font("sans", 13)
        text_w = max(QFontMetricsF(name_f).horizontalAdvance(tea.name), QFontMetricsF(jp_f).horizontalAdvance(tea.jp))
        if centred:
            x0 = (look.WIDTH - (56 + 14 + text_w)) / 2
            ring_y, name_y = 270, 244
        else:
            x0 = 22
            ring_y, name_y = 270, 234
        p.setOpacity(alpha)
        centre = QPointF(x0 + 28, ring_y)
        p.setPen(QPen(QColor(tea.glow), 2.2))
        p.setBrush(QColor(20, 12, 10, 150))
        p.drawEllipse(centre, 27, 27)
        self._text(p, QRectF(centre.x() - 27, centre.y() - 27, 54, 54), tea.kanji,
                   look.font("serif", 30, True), look.PAPER)
        tx = x0 + 70
        self._text(p, QRectF(tx, name_y, 300, 28), tea.name, name_f, look.PAPER, Qt.AlignLeft | Qt.AlignVCenter)
        self._text(p, QRectF(tx, name_y + 28, 300, 18), tea.jp, jp_f, QColor(tea.glow), Qt.AlignLeft | Qt.AlignVCenter)
        if not centred:
            self._text(p, QRectF(tx, name_y + 48, 250, 20), tea.blurb, blurb_f,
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
        self._text(p, rect, label, look.font("sans", 18, True), look.PAPER)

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

    def _draw_brazier(self, p, t, progress):
        bx = BRAZIER_X
        pulse = 0.5 + 0.5 * math.sin(t * 2.6) * math.sin(t * 1.3 + 1)
        # progress arc
        ring = QRectF(bx - 52, 168 - 52, 104, 104)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(look.with_alpha(look.PAPER, 0.15), 2))
        p.drawEllipse(ring)
        p.setPen(QPen(look.GOLD, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, 90 * 16, -int(progress * 360 * 16))
        sprite = self._sprite(self.brazier_sheet, self.brazier_still, t)
        if sprite is not None:
            left, top = bx - BRAZIER_SIZE[0] / 2, COUNTER_TOP + 2 - BRAZIER_SIZE[1]
            p.drawPixmap(QPointF(left, top), sprite)
            draw_steam(p, left + BRAZIER_SPOUT[0], top + BRAZIER_SPOUT[1], t, progress)
            return
        # code-drawn brazier body
        p.setPen(Qt.NoPen)
        body = QPolygonF([QPointF(bx - 34, 188), QPointF(bx + 34, 188), QPointF(bx + 27, 216), QPointF(bx - 27, 216)])
        grad = QLinearGradient(bx - 34, 0, bx + 34, 0)
        grad.setColorAt(0, QColor("#1E1A1A"))
        grad.setColorAt(0.4, QColor("#3A3030"))
        grad.setColorAt(1, QColor("#181414"))
        p.setBrush(grad)
        p.drawPolygon(body)
        p.setBrush(QColor("#4A3C38"))
        p.drawRoundedRect(QRectF(bx - 37, 184, 74, 6), 2, 2)
        ember = QColor.fromRgbF(0.55 + 0.45 * pulse, 0.22 + 0.33 * pulse, 0.06 + 0.1 * pulse)
        p.setBrush(look.with_alpha(QColor("#FF9A40"), 0.25 + 0.3 * pulse))
        p.drawEllipse(QPointF(bx, 201), 30, 12)
        p.setBrush(ember)
        p.drawRoundedRect(QRectF(bx - 19, 196, 38, 10), 3, 3)
        for k, dx in enumerate((-22, -12, -2, 8, 18)):
            glow = 0.5 + 0.5 * math.sin(t * 3.1 + k * 1.9)
            p.setBrush(QColor.fromRgbF(0.9, 0.35 + 0.35 * glow, 0.1, 0.9))
            p.drawEllipse(QPointF(bx + dx + 2, 184), 3.2, 2.2)
        # kettle
        p.setPen(QPen(QColor("#141418"), 2.6))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(bx - 20, 130, 40, 34), 20 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
        spout = QPolygonF([QPointF(bx + 22, 176), QPointF(bx + 25, 163), QPointF(bx + 41, 147),
                           QPointF(bx + 45, 150), QPointF(bx + 31, 178)])
        p.setBrush(QColor("#2E2E35"))
        p.drawPolygon(spout)
        kg = QLinearGradient(bx - 28, 150, bx + 20, 184)
        kg.setColorAt(0, QColor("#62626C"))
        kg.setColorAt(0.5, QColor("#34343C"))
        kg.setColorAt(1, QColor("#1C1C22"))
        p.setBrush(kg)
        p.drawEllipse(QRectF(bx - 28, 149, 56, 36))
        p.setBrush(QColor("#2A2A30"))
        p.drawEllipse(QRectF(bx - 14, 145, 28, 8))
        p.drawEllipse(QPointF(bx, 143), 3, 3)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawEllipse(QRectF(bx - 20, 155, 14, 8))
        draw_steam(p, bx + 44, 145, t, progress)

    # ---- the cached backdrop -----------------------------------------------------
    def _build_backdrop(self, s):
        pix = QPixmap(int(look.WIDTH * s), int(look.HEIGHT * s))
        pix.setDevicePixelRatio(s)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        art = look.load_asset("backdrop.png")
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if art is not None:
            # cover the width, crop the sides evenly, top of the sky at the top
            w, h = art.width() * BACKDROP_SCALE, art.height() * BACKDROP_SCALE
            p.fillRect(QRectF(0, 0, look.WIDTH, look.HEIGHT), look.DUSK_TOP)
            p.drawPixmap(QRectF((look.WIDTH - w) / 2, 0, w, h), art, QRectF(art.rect()))
        else:
            self._draw_sky_and_stalls(p)
        # the lantern wire
        from gui.lanterns import wire_y
        wire = QPainterPath(QPointF(0, wire_y(0)))
        for x in range(8, look.WIDTH + 1, 8):
            wire.lineTo(QPointF(x, wire_y(x)))
        p.setPen(QPen(QColor("#0C0C14"), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(wire)
        counter = look.load_asset("counter.png")
        if counter is not None:
            # full width; the bottom of the stall front runs off the screen
            x, y, w, h = COUNTER_BOX
            k = look.WIDTH / w
            p.fillRect(QRectF(0, COUNTER_ART_TOP + 20, look.WIDTH, look.HEIGHT), QColor("#140C14"))
            p.drawPixmap(QRectF(0, COUNTER_ART_TOP, look.WIDTH, h * k), counter, QRectF(x, y, w, h))
            scrim = QLinearGradient(0, COUNTER_TOP + 12, 0, COUNTER_TOP + 30)   # calm the noren under the text
            scrim.setColorAt(0, QColor(8, 5, 12, 0))
            scrim.setColorAt(1, QColor(8, 5, 12, 95))
            p.fillRect(QRectF(0, COUNTER_TOP + 12, look.WIDTH, look.HEIGHT), scrim)
        else:
            self._draw_counter(p)
        p.end()
        return pix

    @staticmethod
    def _draw_sky_and_stalls(p):
        sky = QLinearGradient(0, 0, 0, COUNTER_TOP)
        sky.setColorAt(0.0, look.DUSK_TOP)
        sky.setColorAt(0.55, QColor("#2E3358"))
        sky.setColorAt(0.85, look.DUSK_LOW)
        sky.setColorAt(1.0, QColor("#5E4A6C"))
        p.fillRect(QRectF(0, 0, look.WIDTH, COUNTER_TOP), sky)
        rng = random.Random(11)
        p.setPen(Qt.NoPen)
        for _ in range(26):
            p.setBrush(QColor(255, 245, 225, rng.randint(40, 120)))
            p.drawEllipse(QPointF(rng.uniform(0, 480), rng.uniform(4, 110)), 0.7, 0.7)
        # far stalls with pointed roofs and warm windows
        x = -10
        while x < look.WIDTH:
            w, h = rng.uniform(46, 70), rng.uniform(42, 66)
            top = COUNTER_TOP - h
            p.setBrush(QColor("#2A2B4A"))
            p.drawRect(QRectF(x, top, w, h))
            p.drawPolygon(QPolygonF([QPointF(x - 6, top), QPointF(x + w / 2, top - 11), QPointF(x + w + 6, top)]))
            p.setBrush(QColor(240, 170, 90, 70))
            for wx in range(int(x + 8), int(x + w - 8), 14):
                if rng.random() < 0.55:
                    p.drawRect(QRectF(wx, top + 10, 6, 7))
            x += w + rng.uniform(2, 10)
        # a distant string of tiny lanterns
        for k in range(30):
            lx = 8 + k * 16
            ly = 132 + 6 * math.sin(lx / 70)
            p.setBrush(QColor(255, 150, 80, 110))
            p.drawEllipse(QPointF(lx, ly), 1.6, 1.6)
        # near stalls: dark awnings (the caption sits on these)
        x = -20
        while x < look.WIDTH:
            w, h = rng.uniform(80, 110), rng.uniform(40, 50)
            top = COUNTER_TOP - h
            p.setBrush(QColor("#151A2D"))
            p.drawRect(QRectF(x, top, w, h))
            p.setBrush(QColor("#1E2440"))
            p.drawPolygon(QPolygonF([QPointF(x - 4, top + 6), QPointF(x + 6, top - 6),
                                     QPointF(x + w - 6, top - 6), QPointF(x + w + 4, top + 6)]))
            x += w + rng.uniform(6, 16)

    @staticmethod
    def _draw_counter(p):
        top = COUNTER_TOP
        p.setPen(Qt.NoPen)
        plank = QLinearGradient(0, top - 4, 0, top + 2)
        plank.setColorAt(0, QColor("#B07E55"))
        plank.setColorAt(1, QColor("#8E6142"))
        p.fillRect(QRectF(0, top - 4, look.WIDTH, 6), plank)
        p.fillRect(QRectF(0, top + 2, look.WIDTH, 8), QColor("#6E4630"))
        p.fillRect(QRectF(0, top + 10, look.WIDTH, look.HEIGHT - top - 10), QColor("#3B251B"))
        p.setPen(QPen(QColor("#2B1A13"), 1.2))
        for x in range(60, look.WIDTH, 60):
            p.drawLine(QPointF(x, top + 10), QPointF(x, look.HEIGHT))
        rng = random.Random(5)
        p.setPen(QPen(QColor(255, 220, 180, 14), 1))
        for _ in range(18):
            y = rng.uniform(top + 16, look.HEIGHT - 4)
            x = rng.uniform(0, 440)
            p.drawLine(QPointF(x, y), QPointF(x + rng.uniform(20, 50), y + rng.uniform(-1, 1)))
        shadow = QLinearGradient(0, top + 10, 0, top + 20)
        shadow.setColorAt(0, QColor(0, 0, 0, 110))
        shadow.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(0, top + 10, look.WIDTH, 10), shadow)
        p.setPen(QPen(QColor(255, 230, 190, 60), 1))
        p.drawLine(QPointF(0, top - 4), QPointF(look.WIDTH, top - 4))
