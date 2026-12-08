"""Boba tea maker touchscreen (PySide6), driven by the master controller.

The window only displays and collects input. It never calls hardware: it learns
what's happening from QtBridge signals and hands orders to `submit`.
"""
import subprocess

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from gui.screens import Screen, choose_screen
from interfaces import Drink

KANJI = ["一", "二", "三", "四"]
READY_SECONDS = 5

STYLE = """
QWidget#root { background: #F5EFE0; }
QWidget#sleep { background: #000000; }
QLabel { color: #2B2A33; }
QLabel#sun { color: #C73E3A; font-size: 54px; }
QLabel#title { font-size: 46px; font-weight: bold; letter-spacing: 6px; }
QLabel#subtitle { font-size: 18px; color: #6B6257; letter-spacing: 4px; }
QLabel#status { font-size: 22px; color: #264E70; }
QLabel#big { font-size: 40px; font-weight: bold; color: #264E70; }
QLabel#detail { font-size: 24px; color: #6B6257; }
QLabel#errortext { font-size: 34px; font-weight: bold; color: #C73E3A; }

QPushButton#drink {
    background: #FFFDF7;
    color: #264E70;
    border: 3px solid #264E70;
    border-radius: 18px;
    font-size: 34px;
    font-weight: bold;
}
QPushButton#drink:checked {
    background: #264E70;
    color: #FFFDF7;
    border: 3px solid #E8A6B3;
}

QPushButton#brew, QPushButton#reset {
    background: #C73E3A;
    color: #FFFDF7;
    border: none;
    border-radius: 18px;
    font-size: 30px;
    font-weight: bold;
    padding: 0 40px;
}
QPushButton#brew:disabled { background: #D9CFC0; color: #F5EFE0; }
QPushButton#brew:pressed, QPushButton#reset:pressed { background: #9E2F2C; }
"""


def _label(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    label.setAlignment(Qt.AlignCenter)
    label.setWordWrap(True)
    return label


class BobaWindow(QWidget):
    def __init__(self, bridge, submit, drinks, screen_on_cmd=None, screen_off_cmd=None, keys=None):
        super().__init__()
        self.submit = submit
        self.drinks = drinks
        self.screen_on_cmd = screen_on_cmd
        self.screen_off_cmd = screen_off_cmd
        self.keys = keys or {}   # extra key handlers, e.g. P in --sim mode

        # State the screen choice is made from
        self.awake = False
        self.reading = None
        self.busy = False
        self.ready = False
        self.error = None
        self.current = None

        self.setObjectName("root")
        self.setWindowTitle("Boba")
        self.setStyleSheet(STYLE)

        self.stack = QStackedWidget()
        self.pages = {
            Screen.SLEEP: self._sleep_page(),
            Screen.WAIT: self._wait_page(),
            Screen.MENU: self._menu_page(),
            Screen.MAKING: self._making_page(),
            Screen.READY: self._ready_page(),
            Screen.ERROR: self._error_page(),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

        bridge.presence.connect(self.on_presence)
        bridge.temperature.connect(self.on_temperature)
        bridge.step.connect(self.on_step)
        bridge.ready.connect(self.on_ready)
        bridge.drink_failed_signal.connect(self.on_drink_failed)
        bridge.failed.connect(self.on_failed)

        self.refresh()

    # ---- pages ------------------------------------------------------------
    def _header(self):
        sun = QLabel("●")
        sun.setObjectName("sun")
        title = QLabel("ボバ茶屋")
        title.setObjectName("title")
        subtitle = QLabel("BOBA TEA HOUSE  ·  お好みをどうぞ")
        subtitle.setObjectName("subtitle")
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header = QHBoxLayout()
        header.addWidget(sun)
        header.addSpacing(12)
        header.addLayout(titles)
        header.addStretch()
        return header

    def _page(self, *widgets):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 22, 32, 26)
        layout.setSpacing(18)
        layout.addLayout(self._header())
        layout.addStretch()
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch()
        return page

    def _sleep_page(self):
        page = QWidget()
        page.setObjectName("sleep")
        page.setAttribute(Qt.WA_StyledBackground, True)
        return page

    def _wait_page(self):
        self.wait_title = _label("Please wait - tea is heating\n少々お待ちください", "big")
        self.wait_detail = _label("", "detail")
        return self._page(self.wait_title, self.wait_detail)

    def _menu_page(self):
        page = QWidget()
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        grid = QGridLayout()
        grid.setSpacing(18)
        for i, name in enumerate(self.drinks):
            btn = QPushButton(f"{KANJI[i % len(KANJI)]}\n{name}")
            btn.setObjectName("drink")
            btn.setCheckable(True)
            btn.setMinimumHeight(120)
            btn.setSizePolicy(btn.sizePolicy().horizontalPolicy(), btn.sizePolicy().Policy.Expanding)
            self.group.addButton(btn, i)
            grid.addWidget(btn, i // 2, i % 2)
        self.group.idClicked.connect(self.on_select)

        self.status = QLabel("Tap a drink to begin")
        self.status.setObjectName("status")
        self.brew = QPushButton("作る  BREW")
        self.brew.setObjectName("brew")
        self.brew.setMinimumHeight(84)
        self.brew.setEnabled(False)
        self.brew.clicked.connect(self.on_brew)

        footer = QHBoxLayout()
        footer.addWidget(self.status)
        footer.addStretch()
        footer.addWidget(self.brew)

        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 22, 32, 26)
        layout.setSpacing(18)
        layout.addLayout(self._header())
        layout.addLayout(grid, 1)
        layout.addLayout(footer)
        return page

    def _making_page(self):
        self.making_title = _label("", "big")
        self.making_step = _label("", "detail")
        return self._page(self.making_title, self.making_step)

    def _ready_page(self):
        return self._page(_label("Your drink is ready!\nお待たせしました", "big"))

    def _error_page(self):
        self.error_text = _label("", "errortext")
        reset = QPushButton("Reset")
        reset.setObjectName("reset")
        reset.setMinimumHeight(84)
        reset.clicked.connect(self.on_reset)
        return self._page(self.error_text,
                          _label("Staff: turn the turntable back to the start, then press Reset.", "detail"),
                          reset)

    # ---- events -----------------------------------------------------------
    def on_presence(self, awake):
        self.awake = awake
        self.refresh()

    def on_temperature(self, reading):
        self.reading = reading
        self.refresh()

    def on_step(self, name):
        self.making_step.setText(name)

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
        # Machine fault (temperature). If a drink is still being made, the error
        # shows as soon as it finishes, instead of "drink ready".
        self.error = message
        self.refresh()

    def on_select(self, index):
        self.status.setText(f"Selected: {self.drinks[index]}")
        self.brew.setEnabled(True)

    def on_brew(self):
        index = self.group.checkedId()
        if index < 0:
            return
        drink = Drink(index, self.drinks[index])
        if self.submit(drink):
            self.busy = True
            self.making_title.setText(f"Making {drink.name}…")
            self.making_step.setText("")
            self.clear_selection()
        self.refresh()

    def on_reset(self):
        self.error = None
        self.reading = None   # wait for a fresh temperature before taking orders
        self.refresh()

    def clear_selection(self):
        self.group.setExclusive(False)
        for btn in self.group.buttons():
            btn.setChecked(False)
        self.group.setExclusive(True)
        self.status.setText("Tap a drink to begin")
        self.brew.setEnabled(False)

    # ---- screen choice ----------------------------------------------------
    def refresh(self):
        orders_open = self.reading is not None and self.reading.orders_open
        screen = choose_screen(self.awake, orders_open, self.busy, self.ready, self.error)

        if screen is Screen.WAIT:
            if self.reading is None:
                self.wait_detail.setText("Checking temperature…")
            elif self.reading.minutes_left is None:
                self.wait_detail.setText(f"Heating…   {self.reading.temp_f:.1f} °F")
            else:
                self.wait_detail.setText(
                    f"Ready in about {self.reading.minutes_left} min   {self.reading.temp_f:.1f} °F")
        if screen is Screen.ERROR:
            self.error_text.setText(self.error)

        if screen is not self.current:
            if screen is Screen.SLEEP:
                self._run(self.screen_off_cmd)
            elif self.current is Screen.SLEEP or self.current is None:
                self._run(self.screen_on_cmd)
            self.current = screen
            self.stack.setCurrentWidget(self.pages[screen])

    @staticmethod
    def _run(cmd):
        if cmd:
            subprocess.run(cmd, check=False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        elif event.key() in self.keys:
            self.keys[event.key()]()
