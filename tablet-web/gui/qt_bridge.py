"""EventSink that turns controller events into Qt signals.

Background threads call these methods; Qt delivers the signals on the GUI
thread, so only the GUI thread ever touches widgets.
"""
from PySide6.QtCore import QObject, Signal


class QtBridge(QObject):
    """EventSink whose methods re-emit each event as a Qt signal."""

    presence = Signal(bool)
    step = Signal(object)
    ready = Signal()
    cancelled = Signal()
    drink_failed_signal = Signal(str)
    temperature = Signal(object)

    def presence_changed(self, awake):
        self.presence.emit(awake)

    def step_started(self, event):
        """Pass a StepEvent on."""
        self.step.emit(event)

    def drink_ready(self):
        self.ready.emit()

    def drink_cancelled(self):
        self.cancelled.emit()

    def drink_failed(self, message):
        self.drink_failed_signal.emit(message)

    def temperature_changed(self, reading):
        """Pass a TemperatureReading on (the 3.5-inch screen doesn't show it yet)."""
        self.temperature.emit(reading)
