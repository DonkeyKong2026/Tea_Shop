"""EventSink that turns controller events into Qt signals.

Background threads call these methods; Qt delivers the signals on the GUI
thread, so only the GUI thread ever touches widgets.
"""
from PySide6.QtCore import QObject, Signal


class QtBridge(QObject):
    presence = Signal(bool)
    step = Signal(str)
    ready = Signal()
    cancelled = Signal()
    drink_failed_signal = Signal(str)

    def presence_changed(self, awake):
        self.presence.emit(awake)

    def step_started(self, name):
        self.step.emit(name)

    def drink_ready(self):
        self.ready.emit()

    def drink_cancelled(self):
        self.cancelled.emit()

    def drink_failed(self, message):
        self.drink_failed_signal.emit(message)
