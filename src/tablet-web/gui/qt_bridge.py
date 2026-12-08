"""EventSink that turns controller events into Qt signals.

Background threads call these methods; Qt delivers the signals on the GUI
thread, so only the GUI thread ever touches widgets.
"""
from PySide6.QtCore import QObject, Signal


class QtBridge(QObject):
    presence = Signal(bool)
    temperature = Signal(object)
    step = Signal(str)
    ready = Signal()
    drink_failed_signal = Signal(str)
    failed = Signal(str)

    def presence_changed(self, awake):
        self.presence.emit(awake)

    def temperature_changed(self, reading):
        self.temperature.emit(reading)

    def step_started(self, name):
        self.step.emit(name)

    def drink_ready(self):
        self.ready.emit()

    def drink_failed(self, message):
        self.drink_failed_signal.emit(message)

    def error(self, message):
        self.failed.emit(message)
