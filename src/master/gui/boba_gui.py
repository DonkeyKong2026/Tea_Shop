"""Tea maker touchscreen (PySide6), driven by the master controller.

Flow: sleep -> welcome (Continue) -> menu (pick a tea, ORDER) -> pay (tap a card)
-> making -> ready -> welcome for the next customer.

The window only displays and collects input. It never calls hardware: it learns
what's happening from QtBridge signals and hands orders to `submit`. All drawing
is done by the night-market scene (gui/scene.py); this file keeps the state and
picks the screen with choose_screen.
"""
import subprocess
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QVBoxLayout, QWidget

from control.drink_sequence import PAYMENT_STEP
from gui.scene import NightMarketScene
from gui.screens import awake_or_touched, choose_screen
from interfaces import Drink

READY_SECONDS = 5


class BobaWindow(QWidget):
    def __init__(self, bridge, submit, cancel_payment, drinks, screen_on_cmd=None, keys=None, fps=None):
        super().__init__()
        self.submit = submit
        self.cancel_payment = cancel_payment
        self.drinks = list(drinks)
        self.screen_on_cmd = screen_on_cmd
        self.keys = keys or {}   # extra key handlers, e.g. P and T in --sim mode

        # State the screen choice is made from
        self.awake = False          # what the wake sensor says
        self.last_touch = None      # monotonic time of the last tap
        self.welcomed = False       # this customer pressed Continue on the welcome screen
        self.paying = False         # the machine is waiting for a card tap
        self.busy = False
        self.ready = False
        self.error = None
        self.current = None

        self.setWindowTitle("Tea Shop")
        self.setStyleSheet("background: black;")
        self.scene = NightMarketScene(self.drinks, fps) if fps else NightMarketScene(self.drinks)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scene)

        self.scene.touched.connect(self.on_touched)
        self.scene.continue_clicked.connect(self.on_continue)
        self.scene.lantern_tapped.connect(self.on_select)
        self.scene.brew_clicked.connect(self.on_brew)
        self.scene.cancel_clicked.connect(self.on_cancel_clicked)
        self.scene.reset_clicked.connect(self.on_reset)

        bridge.presence.connect(self.on_presence)
        bridge.step.connect(self.on_step)
        bridge.ready.connect(self.on_ready)
        bridge.cancelled.connect(self.on_cancelled)
        bridge.drink_failed_signal.connect(self.on_drink_failed)

        self.awake_timer = QTimer(self)      # notices when the 60 s touch window runs out
        self.awake_timer.timeout.connect(self.refresh)
        self.awake_timer.start(1000)

        self._run(self.screen_on_cmd)
        self.refresh()

    # events from the machine
    def on_presence(self, awake):
        self.awake = awake
        self.refresh()

    def on_step(self, name):
        """A step started: payment shows the pay screen, every other step moves the cup on."""
        self.paying = name == PAYMENT_STEP
        self.scene.cup.on_step(name)
        self.refresh()

    def on_ready(self):
        self.busy = False
        self.paying = False
        self.ready = self.error is None
        QTimer.singleShot(READY_SECONDS * 1000, self.clear_ready)
        self.refresh()

    def clear_ready(self):
        """The next customer starts at the welcome screen."""
        self.ready = False
        self.welcomed = False
        self.refresh()

    def on_cancelled(self):
        """Payment was cancelled or timed out: back to the menu, nothing was made."""
        self.busy = False
        self.paying = False
        self.refresh()

    def on_drink_failed(self, message):
        self.busy = False
        self.paying = False
        self.error = message
        self.refresh()

    # taps
    def on_touched(self):
        self.last_touch = time.monotonic()
        self.refresh()

    def on_continue(self):
        self.welcomed = True
        self.refresh()

    def on_select(self, index):
        self.scene.select(index)

    def on_brew(self):
        """Order the selected drink. The machine first asks for payment."""
        index = self.scene.selected
        if index is None:
            return
        drink = Drink(index, self.drinks[index].name)
        if self.submit(drink):
            self.busy = True
            self.paying = True
            self.scene.start_making(index)
        self.refresh()

    def on_cancel_clicked(self):
        self.cancel_payment()

    def on_reset(self):
        self.error = None
        self.refresh()

    # screen choice
    def refresh(self):
        awake = awake_or_touched(self.awake, self.last_touch, time.monotonic())
        if not awake and not self.busy:
            self.welcomed = False
        screen = choose_screen(awake, self.welcomed, self.paying, self.busy, self.ready, self.error)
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
