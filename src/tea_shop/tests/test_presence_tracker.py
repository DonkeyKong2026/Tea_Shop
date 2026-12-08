import time

from control.payment import CardTap
from control.presence_tracker import PresenceTracker
from control.threads import RangeThread
from hardware.sim import RecordingSink, SimRange


def new_tracker():
    """A tracker that wakes after 5 close readings and sleeps after 60 s."""
    return PresenceTracker(needed=5, sleep_after_s=60.0)


def new_card(needed=3):
    """A card tap at 5 cm with a minute to pay."""
    return CardTap(0.05, needed, 60.0)


def feed(tracker, readings, start=0.0, busy=False):
    """Feed readings 60 ms apart; return the results."""
    return [tracker.update(close, start + 0.06 * i, busy) for i, close in enumerate(readings)]


def wake(tracker):
    results = feed(tracker, [True] * 5)   # last close reading at t=0.24
    assert results[-1] is True


def test_wakes_after_five_close_readings():
    tracker = new_tracker()
    results = feed(tracker, [True] * 5)
    assert results[:4] == [None] * 4
    assert results[4] is True
    assert tracker.awake


def test_none_reading_resets_streak():
    tracker = new_tracker()
    results = feed(tracker, [True, True, True, True, False, True])
    assert True not in results
    assert not tracker.awake


def test_sleeps_after_60s_without_presence():
    tracker = new_tracker()
    wake(tracker)
    assert tracker.update(False, 60.2, busy=False) is None
    assert tracker.update(False, 60.3, busy=False) is False
    assert not tracker.awake


def test_no_sleep_while_busy():
    tracker = new_tracker()
    wake(tracker)
    assert tracker.update(False, 200.0, busy=True) is None
    assert tracker.update(False, 201.0, busy=False) is False


def run_range_thread(sensor, card, seconds=0.1, wake_distance_m=0.5):
    """Run a RangeThread on one sensor for a moment; return the recorded events."""
    sink = RecordingSink()
    thread = RangeThread(sensor, sensor, new_tracker(), card, sink,
                         is_busy=lambda: False, wake_distance_m=wake_distance_m, period_s=0.001)
    thread.start()
    time.sleep(seconds)
    thread.stop()
    thread.join(timeout=1)
    return sink.events


def test_someone_inside_wake_distance_wakes_the_screen():
    assert ("presence_changed", (True,)) in run_range_thread(SimRange(0.3), new_card())


def test_someone_outside_wake_distance_does_not():
    assert run_range_thread(SimRange(0.8), new_card()) == []


def test_the_same_reading_pays_while_a_payment_waits():
    sensor, card = SimRange(0.3), new_card(needed=3)
    card.arm()
    sensor.tap(readings=5)
    run_range_thread(sensor, card)
    assert card.paid.is_set()
