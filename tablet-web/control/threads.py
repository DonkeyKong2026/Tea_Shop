"""The background threads: one reads the range finder, one keeps the tea warm, and one makes drinks."""
import queue
import threading
import time

from interfaces import PaymentCancelled


class _LoopThread(threading.Thread):
    """A daemon thread you can ask to stop."""

    def __init__(self):
        super().__init__(daemon=True)
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _wait(self, seconds):
        """Sleep, but wake early if stop() is called. Returns True if it's stopping."""
        return self._stop_event.wait(seconds)


class RangeThread(_LoopThread):
    """Every period, takes one range reading and uses it both to wake the screen and to catch card taps."""

    def __init__(self, wake_sensor, card_sensor, tracker, card, sink, is_busy,
                 wake_distance_m: float, period_s: float):
        super().__init__()
        self.wake_sensor = wake_sensor
        self.card_sensor = card_sensor
        self.tracker = tracker
        self.card = card
        self.sink = sink
        self.is_busy = is_busy
        self.wake_distance_m = wake_distance_m
        self.period_s = period_s

    def run(self):
        while not self._stop_event.is_set():
            distance = self.wake_sensor.distance_m()
            if self.card_sensor is self.wake_sensor:
                card_distance = distance
            else:
                card_distance = self.card_sensor.distance_m()
            close = distance is not None and distance < self.wake_distance_m
            change = self.tracker.update(close, time.monotonic(), self.is_busy())
            if change is not None:
                self.sink.presence_changed(change)
            self.card.update(card_distance)
            # The gap between readings lets old echoes die away so they aren't counted.
            if self._wait(self.period_s):
                return


class TemperatureThread(_LoopThread):
    """Every period, reads the tea temperature, lets the monitor set the heater and light, and publishes the reading."""

    def __init__(self, sensor, monitor, sink, heater, period_s: float):
        super().__init__()
        self.sensor = sensor
        self.monitor = monitor
        self.sink = sink
        self.heater = heater
        self.period_s = period_s

    def run(self):
        while not self._stop_event.is_set():
            try:
                reading = self.monitor.update(self.sensor.read_f(), time.monotonic())
                self.sink.temperature_changed(reading)
            except Exception:
                # Any failure means the heater is no longer controlled: switch it off and stop.
                try:
                    self.heater.off()
                finally:
                    self.sink.drink_failed("Temperature control failed - please call staff")
                return
            if self._wait(self.period_s):
                return


class SequenceThread(_LoopThread):
    """Makes one drink at a time. The GUI calls submit() and everything else runs on this thread."""

    def __init__(self, sequence, sink, safe_stop):
        super().__init__()
        self.sequence = sequence
        self.sink = sink
        self.safe_stop = safe_stop
        self.orders = queue.Queue(maxsize=1)
        self._busy = False
        self._lock = threading.Lock()

    @property
    def busy(self):
        return self._busy

    def submit(self, drink):
        """Queue a drink. Returns False if one is already being made."""
        with self._lock:
            if self._busy:
                return False
            self._busy = True
        self.orders.put(drink)
        return True

    def run(self):
        while not self._stop_event.is_set():
            try:
                drink = self.orders.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self.sequence.run(drink, should_stop=self._stop_event.is_set)
            except PaymentCancelled:
                self.sink.drink_cancelled()
            except Exception:
                self.sink.drink_failed("Something went wrong - please call staff")
                try:
                    self.safe_stop()
                except Exception:
                    pass   # safe_stop already tries every action it can
            finally:
                self._busy = False
