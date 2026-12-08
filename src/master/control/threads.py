"""The background threads"""
import queue
import threading
import time


class _LoopThread(threading.Thread):
    """A daemon thread that can be asked to stop."""

    def __init__(self):
        super().__init__(daemon=True)
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _wait(self, seconds):
        """Sleep, but wake early if stop() is called. Returns True if stopping."""
        return self._stop_event.wait(seconds)


class PresenceThread(_LoopThread):
    """Every period: one distance reading -> tracker -> publish wake/sleep changes."""

    def __init__(self, sensor, tracker, sink, is_busy, period_s=0.06):
        super().__init__()
        self.sensor = sensor
        self.tracker = tracker
        self.sink = sink
        self.is_busy = is_busy
        self.period_s = period_s

    def run(self):
        while not self._stop_event.is_set():
            change = self.tracker.update(self.sensor.is_close(), time.monotonic(), self.is_busy())
            if change is not None:
                self.sink.presence_changed(change)
            if self._wait(self.period_s):   # 60 ms so old echoes aren't counted
                return


class SequenceThread(_LoopThread):
    """Makes one drink at a time. The GUI calls submit(); everything else runs here."""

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
        """Queue a drink. Returns False if a drink is already being made."""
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
            except Exception:
                self.sink.drink_failed("Something went wrong - please call staff")
                try:
                    self.safe_stop()
                except Exception:
                    pass   # safe_stop already tries every action it can
            finally:
                self._busy = False
