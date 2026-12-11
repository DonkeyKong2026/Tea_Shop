"""EventSink for the tablet display: keeps the latest machine state and pushes it to browsers.

It does for the tablet what gui/window.py does for the 3.5-inch screen: it follows
the controller's events and the customer's taps and picks the screen with
gui/screens.choose_screen. That's the same function, so both displays agree. The
page never decides the screen. It just draws `state.screen`.

Background threads call the EventSink methods, and the web server's threads call
touch()/go_on()/order()/cancel()/reset() and subscribe(). One lock guards everything.

Every message sent to a browser is one JSON object:
    {"event": "<name>", "args": {...}, "seq": n, "state": {...full state...}}
The first message on every new connection is {"event": "snapshot", ...}.
"""
import json
import queue
import threading
import time

from gui.screens import TOUCH_AWAKE_S, Screen, choose_screen
from interfaces import StepKind

READY_SECONDS = 5      # "Your drink is ready!" shows this long (same as gui/window.py)


class WebBridge:
    def __init__(self, sim=False, ready_seconds=READY_SECONDS, touch_awake_s=TOUCH_AWAKE_S,
                 clock=time.monotonic):
        self.sim = sim
        self.ready_seconds = ready_seconds
        self.touch_awake_s = touch_awake_s
        self.clock = clock
        self._lock = threading.Lock()
        self._subscribers = []
        self._closed = False
        self._ready_generation = 0
        self._timers = []
        self._seq = 0

        # The same state gui/window.py keeps
        self.sensor_awake = False
        self.touched_at = None
        self.welcomed = False
        self.paying = False
        self.busy = False
        self.ready = False
        self.fault = None      # error message shown on the error screen
        self.drink = None      # index of the drink being made / just made
        self.step = None       # latest StepEvent as a dict
        self.temperature = None  # latest TemperatureReading as a dict

    # EventSink (called from controller threads)
    def presence_changed(self, awake):
        with self._lock:
            self.sensor_awake = awake
        self._publish("presence_changed", {"awake": awake})

    def step_started(self, event):
        step = {"kind": event.kind.value, "label": event.label,
                "number": event.number, "total": event.total}
        with self._lock:
            self.paying = event.kind is StepKind.PAYMENT
            self.step = step
        self._publish("step_started", step)

    def temperature_changed(self, reading):
        temperature = {"temp_f": round(reading.temp_f, 1), "band": reading.band.value,
                       "minutes_left": reading.minutes_left, "heater_on": reading.heater_on}
        with self._lock:
            changed = temperature != self.temperature
            self.temperature = temperature
        if changed:
            self._publish("temperature_changed", temperature)

    def drink_ready(self):
        with self._lock:
            self.busy = False
            self.paying = False
            self.ready = self.fault is None
            self._ready_generation += 1
            generation = self._ready_generation
        self._later(self.ready_seconds, lambda: self._clear_ready(generation))
        self._publish("drink_ready", {})

    def drink_cancelled(self):
        """Payment was cancelled or timed out. Back to the menu, nothing was made."""
        with self._lock:
            self.busy = False
            self.paying = False
        self._publish("drink_cancelled", {})

    def drink_failed(self, message):
        with self._lock:
            self.busy = False
            self.paying = False
            self.fault = message
        self._publish("drink_failed", {"message": message})

    # taps on the page (called from server threads)
    def touch(self):
        """Any tap counts as 'someone is here' for touch_awake_s, like the wake sensor."""
        with self._lock:
            self.touched_at = self.clock()
        self._later(self.touch_awake_s + 0.2, lambda: self._publish("tick", {}))
        self._publish("touch", {})

    def go_on(self):
        """Continue on the welcome screen."""
        with self._lock:
            if self._screen_locked() is not Screen.WELCOME:
                return False
            self.welcomed = True
        self._publish("continue", {})
        return True

    def order(self, drink, submit):
        """Hand `drink` to the controller if the menu is showing. Returns True if it was accepted."""
        with self._lock:
            # Held while submitting so the first step_started can't arrive before busy is set.
            if self._screen_locked() is not Screen.MENU:
                accepted = False
            else:
                accepted = bool(submit(drink))
                if accepted:
                    self.busy = True
                    self.paying = True
                    self.ready = False
                    self.drink = drink.index
                    self.step = None
        if accepted:
            self._publish("order_accepted", {"index": drink.index, "name": drink.name})
        return accepted

    def cancel(self, cancel_payment):
        """Cancel on the pay screen. The sequence thread then reports drink_cancelled."""
        with self._lock:
            paying = self.paying
        if paying:
            cancel_payment()
        return paying

    def reset(self):
        """Staff pressed Reset on the error screen."""
        with self._lock:
            self.fault = None
        self._publish("reset", {})

    # state
    def snapshot(self):
        with self._lock:
            return self._state_locked()

    def screen(self):
        with self._lock:
            return self._screen_locked()

    def _awake_locked(self):
        touched = self.touched_at is not None and self.clock() - self.touched_at < self.touch_awake_s
        return self.sensor_awake or touched

    def _screen_locked(self):
        awake = self._awake_locked()
        if not awake and not self.busy:
            self.welcomed = False      # the next customer starts at the welcome screen
        return choose_screen(awake, self.welcomed, self.paying, self.busy, self.ready, self.fault)

    def _state_locked(self):
        return {
            "screen": self._screen_locked().value,
            "awake": self._awake_locked(),
            "sensor_awake": self.sensor_awake,
            "welcomed": self.welcomed,
            "paying": self.paying,
            "busy": self.busy,
            "ready": self.ready,
            "error": self.fault,
            "drink": self.drink,
            "step": self.step,
            "temperature": self.temperature,
            "sim": self.sim,
        }

    def _clear_ready(self, generation):
        with self._lock:
            if generation != self._ready_generation or not self.ready:
                return
            self.ready = False
            self.welcomed = False
        self._publish("ready_cleared", {})

    # pushing to browsers
    def subscribe(self):
        """A queue of JSON strings for one browser, starting with the snapshot."""
        q = queue.Queue()
        with self._lock:
            q.put(self._message_locked("snapshot", {}))
            if self._closed:
                q.put(None)
            else:
                self._subscribers.append(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def close(self):
        """Tell every connected stream to finish, and cancel pending timers."""
        with self._lock:
            self._closed = True
            subscribers, self._subscribers = self._subscribers, []
            timers, self._timers = self._timers, []
        for timer in timers:
            timer.cancel()
        for q in subscribers:
            q.put(None)

    def _message_locked(self, event, args):
        self._seq += 1
        return json.dumps({"event": event, "args": args, "seq": self._seq,
                           "state": self._state_locked()})

    def _publish(self, event, args):
        with self._lock:
            message = self._message_locked(event, args)
            subscribers = list(self._subscribers)
        for q in subscribers:
            q.put(message)

    def _later(self, seconds, action):
        timer = threading.Timer(seconds, action)
        timer.daemon = True
        with self._lock:
            if self._closed:
                return
            self._timers = [t for t in self._timers if t.is_alive()]
            self._timers.append(timer)
        timer.start()
