"""EventSink for the tablet display: keeps the latest machine state and pushes it to browsers.

Background threads call the EventSink methods; the web server's threads call
order()/reset()/touch() and subscribe(). Everything shared is guarded by one lock.

Screen choice happens HERE, with gui/screens.choose_screen (the same function the Qt
GUI uses), so the page never decides which screen to show: it just draws `state.screen`.
That keeps one source of truth.

Every message sent to a browser is one JSON object:
    {"event": "<name>", "args": {...}, "state": {...full state...}}
The first message on every new connection is {"event": "snapshot", ...}.
"""
import json
import queue
import threading
import time

from gui.screens import Screen, choose_screen

READY_SECONDS = 5      # the "drink ready" screen shows this long (same as the Qt GUI)
TOUCH_AWAKE_S = 60.0   # a tap keeps the screen awake this long, like a sensor wake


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

        # State the screen choice is made from (mirrors gui/boba_gui.py)
        self.sensor_awake = False
        self.touched_at = None
        self.reading = None
        self.busy = False
        self.ready = False
        self.fault = None      # error message (named fault: `error` is the EventSink method)
        self.drink = None      # index of the drink being made / just made
        self.steps = []        # step names started since the current order

    # ---- EventSink (called from controller threads) -------------------------
    def presence_changed(self, awake):
        with self._lock:
            self.sensor_awake = awake
        self._publish("presence_changed", {"awake": awake})

    def temperature_changed(self, reading):
        with self._lock:
            self.reading = reading
        self._publish("temperature_changed", self._reading_json(reading))

    def step_started(self, name):
        with self._lock:
            self.steps.append(name)
            index = len(self.steps)
        self._publish("step_started", {"name": name, "index": index})

    def drink_ready(self):
        with self._lock:
            self.busy = False
            self.ready = self.fault is None
            self._ready_generation += 1
            generation = self._ready_generation
        self._later(self.ready_seconds, lambda: self._clear_ready(generation))
        self._publish("drink_ready", {})

    def drink_failed(self, message):
        with self._lock:
            self.busy = False
            self.fault = message
        self._publish("drink_failed", {"message": message})

    def error(self, message):
        with self._lock:
            self.fault = message
        self._publish("error", {"message": message})

    # ---- requests from the page (called from server threads) ----------------
    def order(self, drink, submit):
        """Hand `drink` to the controller if the menu is showing. Returns True if accepted."""
        with self._lock:
            # Held while submitting so the first step_started can't arrive before busy is set.
            if self._screen_locked() is not Screen.MENU:
                accepted = False
            else:
                accepted = bool(submit(drink))
                if accepted:
                    self.busy = True
                    self.ready = False
                    self.drink = drink.index
                    self.steps = []
        if accepted:
            self._publish("order_accepted", {"index": drink.index, "name": drink.name})
        return accepted

    def reset(self):
        """Staff pressed Reset on the error screen."""
        with self._lock:
            self.fault = None
            self.reading = None   # wait for a fresh temperature before taking orders
        self._publish("reset", {})

    def touch(self):
        """Someone tapped the screen: counts as 'someone is here' for TOUCH_AWAKE_S."""
        with self._lock:
            was_awake = self._awake_locked()
            self.touched_at = self.clock()
        self._later(self.touch_awake_s + 0.2, lambda: self._publish("tick", {}))
        if not was_awake:
            self._publish("touch", {})

    # ---- state ----------------------------------------------------------------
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
        orders_open = self.reading is not None and self.reading.orders_open
        return choose_screen(self._awake_locked(), orders_open, self.busy, self.ready, self.fault)

    def _state_locked(self):
        state = {
            "screen": self._screen_locked().value,
            "awake": self._awake_locked(),
            "sensor_awake": self.sensor_awake,
            "busy": self.busy,
            "ready": self.ready,
            "error": self.fault,
            "drink": self.drink,
            "step": self.steps[-1] if self.steps else None,
            "step_index": len(self.steps),
            "steps": list(self.steps),
            "sim": self.sim,
        }
        state.update(self._reading_json(self.reading))
        return state

    @staticmethod
    def _reading_json(reading):
        if reading is None:
            return {"temp_f": None, "band": None, "minutes_left": None,
                    "heater_on": None, "orders_open": False}
        return {"temp_f": round(reading.temp_f, 1), "band": reading.band.value,
                "minutes_left": reading.minutes_left, "heater_on": reading.heater_on,
                "orders_open": reading.orders_open}

    def _clear_ready(self, generation):
        with self._lock:
            if generation != self._ready_generation or not self.ready:
                return
            self.ready = False
        self._publish("ready_cleared", {})

    # ---- pushing to browsers ------------------------------------------------
    def subscribe(self):
        """A queue of JSON strings for one browser. Its first item is the snapshot.
        A None item means the server is shutting down."""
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
