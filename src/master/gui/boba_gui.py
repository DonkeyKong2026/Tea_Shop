"""Boba tea maker touchscreen (PySide6), driven by the master controller.

The window only displays and collects input. It never calls hardware: it learns
what's happening from QtBridge signals and hands orders to `submit`. All drawing
is done by the night-market scene (gui/scene.py); this file keeps the state and
picks the screen with choose_screen.
"""
import subprocess
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QVBoxLayout, QWidget

from gui.menu import MENU, Tea
from gui.scene import NightMarketScene
from gui.screens import awake_or_touched, choose_screen
from interfaces import Drink

READY_SECONDS = 5


def _as_tea(drink, index):
    """Accept menu entries or plain names (older callers pass names)."""
    if isinstance(drink, Tea):
        return drink
    base = MENU[index % len(MENU)]
    return Tea(base.kanji, str(drink), base.jp, base.tea, base.glow, base.blurb)


class BobaWindow(QWidget):
    def __init__(self, bridge, submit, drinks, screen_on_cmd=None, screen_off_cmd=None, keys=None):
        super().__init__()
        self.submit = submit
        self.drinks = [_as_tea(d, i) for i, d in enumerate(drinks)]
        self.screen_on_cmd = screen_on_cmd
        self.screen_off_cmd = screen_off_cmd   # unused
        self.keys = keys or {}   # extra key handlers, e.g. P in --sim mode

        # State the screen choice is made from
        self.awake = False          # what the wake sensor says
        self.last_touch = None      # monotonic time of the last tap
        self.reading = None
        self.busy = False
        self.ready = False
        self.error = None
        self.current = None

        self.setWindowTitle("Boba")
        self.setStyleSheet("background: black;")
        self.scene = NightMarketScene(self.drinks)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scene)

        self.scene.touched.connect(self.on_touched)
        self.scene.lantern_tapped.connect(self.on_select)
        self.scene.brew_clicked.connect(self.on_brew)
        self.scene.reset_clicked.connect(self.on_reset)

        bridge.presence.connect(self.on_presence)
        bridge.temperature.connect(self.on_temperature)
        bridge.step.connect(self.on_step)
        bridge.ready.connect(self.on_ready)
        bridge.drink_failed_signal.connect(self.on_drink_failed)
        bridge.failed.connect(self.on_failed)

        self.awake_timer = QTimer(self)      # notices when the 60 s touch window runs out
        self.awake_timer.timeout.connect(self.refresh)
        self.awake_timer.start(1000)

        self._run(self.screen_on_cmd)
        self.refresh()

    # events
    def on_presence(self, awake):
        self.awake = awake
        self.refresh()

    def on_temperature(self, reading):
        self.reading = reading
        self.refresh()

    def on_step(self, name):
        self.scene.cup.on_step(name)

    def on_ready(self):
        self.busy = False
        self.ready = self.error is None
        QTimer.singleShot(READY_SECONDS * 1000, self.clear_ready)
        self.refresh()

    def clear_ready(self):
        self.ready = False
        self.refresh()

    def on_drink_failed(self, message):
        self.busy = False
        self.error = message
        self.refresh()

    def on_failed(self, message):
        # If a drink is still being made, the error
        # shows as soon as it finishes, instead of "drink ready".
        self.error = message
        self.refresh()

    def on_touched(self):
        self.last_touch = time.monotonic()
        self.refresh()

    def on_select(self, index):
        self.scene.select(index)

    def on_brew(self):
        index = self.scene.selected
        if index is None:
            return
        drink = Drink(index, self.drinks[index].name)
        if self.submit(drink):
            self.busy = True
            self.scene.start_making(index)
        self.refresh()

    def on_reset(self):
        self.error = None
        self.reading = None   # wait for a fresh temperature before taking orders
        self.refresh()

    #screen choice
    def refresh(self):
        orders_open = self.reading is not None and self.reading.orders_open
        awake = awake_or_touched(self.awake, self.last_touch, time.monotonic())
        screen = choose_screen(awake, orders_open, self.busy, self.ready, self.error)
        self.scene.reading = self.reading
        self.scene.error_text = self.error or ""
        self.current = screen
        self.scene.set_screen(screen)
        self.scene.update()

    @staticmethod
    def _run(cmd):
        if cmd:
            subprocess.run(cmd, check=False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        elif event.key() in self.keys:
            self.keys[event.key()]()
