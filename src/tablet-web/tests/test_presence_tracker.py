import time

from control.presence_tracker import PresenceTracker
from control.threads import PresenceThread
from hardware.sim import RecordingSink, SimPresence


def feed(tracker, readings, start=0.0, busy=False):
    """Feed readings 60 ms apart; return the results."""
    return [tracker.update(close, start + 0.06 * i, busy) for i, close in enumerate(readings)]


def wake(tracker):
    results = feed(tracker, [True] * 5)   # last close reading at t=0.24
    assert results[-1] is True


def test_wakes_after_five_close_readings():
    tracker = PresenceTracker()
    results = feed(tracker, [True] * 5)
    assert results[:4] == [None] * 4
    assert results[4] is True
    assert tracker.awake


def test_none_reading_resets_streak():
    tracker = PresenceTracker()
    results = feed(tracker, [True, True, True, True, False, True])
    assert True not in results
    assert not tracker.awake


def test_sleeps_after_60s_without_presence():
    tracker = PresenceTracker()
    wake(tracker)
    assert tracker.update(False, 60.2, busy=False) is None
    assert tracker.update(False, 60.3, busy=False) is False
    assert not tracker.awake


def test_no_sleep_while_busy():
    tracker = PresenceTracker()
    wake(tracker)
    assert tracker.update(False, 200.0, busy=True) is None
    assert tracker.update(False, 201.0, busy=False) is False


def test_presence_thread_reports_wake():
    sink = RecordingSink()
    thread = PresenceThread(SimPresence(close=True), PresenceTracker(), sink,
                            is_busy=lambda: False, period_s=0.001)
    thread.start()
    time.sleep(0.1)
    thread.stop()
    thread.join(timeout=1)
    assert ("presence_changed", (True,)) in sink.events
