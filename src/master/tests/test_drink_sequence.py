import time

import pytest

from control.drink_sequence import DrinkSequence, MoveStep, build_default_steps
from control.threads import SequenceThread
from hardware.pumps import Pump
from hardware.sim import RecordingSink, SimMover, SimRotator
from interfaces import Drink, PaymentCancelled, StepEvent, StepKind

DRINK = Drink(1, "Drink 2")


class FakeCard:
    """Card reader that pays at once, or cancels if told to."""

    def __init__(self, cancel=False):
        self.cancel = cancel
        self.armed = 0

    def arm(self):
        self.armed += 1

    def wait_for_tap(self):
        if self.cancel:
            raise PaymentCancelled("Payment cancelled")
        return True


def default_steps(sink, mover_delay=0.0, card=None):
    """The real step list with simulated parts; returns the steps and the parts."""
    parts = {
        "card": card or FakeCard(),
        "screw": SimMover(mover_delay),
        "turntable": SimRotator(delay_s=0),
        "pumps": [SimMover(0), SimMover(0), SimMover(0)],
        "milk": SimMover(0),
        "arm": SimMover(0),
    }
    steps = build_default_steps(parts["card"], parts["screw"], parts["turntable"], parts["pumps"],
                                parts["milk"], parts["arm"], sink, drink_count=3)
    return steps, parts


def started(sink):
    """The StepEvents a sink received, in order."""
    return [args[0] for name, args in sink.events if name == "step_started"]


def test_default_steps_order():
    steps, _ = default_steps(RecordingSink())
    assert [s.kind for s in steps] == [StepKind.PAYMENT, StepKind.DISPENSE_CUP, StepKind.TURN, StepKind.POUR,
                                       StepKind.ADD_MILK, StepKind.MOVE_TO_STAND, StepKind.SERVE]
    assert all(s.label for s in steps)


def test_progress_counts_only_the_making_steps():
    sink = RecordingSink()
    steps, _ = default_steps(sink)
    DrinkSequence(steps, sink).run(DRINK)
    events = started(sink)
    assert events[0] == StepEvent(StepKind.PAYMENT, "Payment", 0, 5)
    assert [e.number for e in events] == [0, 1, 2, 3, 4, 5, 0]
    assert {e.total for e in events} == {5}


def test_adding_a_station_updates_the_total_without_other_changes():
    sink = RecordingSink()
    steps, _ = default_steps(sink)
    steps.insert(5, MoveStep(StepKind.TURN, "Turning back", SimMover(0)))
    DrinkSequence(steps, sink).run(DRINK)
    assert {e.total for e in started(sink)} == {6}


def test_menu_and_pump_count_must_match():
    with pytest.raises(ValueError, match="every drink needs its own pump"):
        build_default_steps(FakeCard(), SimMover(0), SimRotator(0), [SimMover(0)] * 3,
                            SimMover(0), SimMover(0), RecordingSink(), drink_count=4)


def test_sequence_runs_every_part_once_and_reports_ready():
    sink = RecordingSink()
    steps, parts = default_steps(sink)
    assert DrinkSequence(steps, sink).run(DRINK) is True
    assert parts["card"].armed == 1
    assert parts["screw"].moves == 1
    assert parts["turntable"].turns == 1
    assert parts["milk"].moves == 1
    assert parts["arm"].moves == 1
    assert sink.events[-1] == ("drink_ready", ())


def test_pour_uses_the_pump_for_the_chosen_drink():
    for index in range(3):
        steps, parts = default_steps(RecordingSink())
        DrinkSequence(steps, RecordingSink()).run(Drink(index, "x"))
        assert [pump.moves for pump in parts["pumps"]] == [1 if i == index else 0 for i in range(3)]


class FalseStep:
    kind = StepKind.TURN
    label = "Broken"

    def run(self, drink):
        return False


class RaisingStep:
    kind = StepKind.TURN
    label = "Exploding"

    def run(self, drink):
        raise OSError("motor stalled")


def test_step_returning_false_raises():
    with pytest.raises(RuntimeError):
        DrinkSequence([FalseStep()], RecordingSink()).run(DRINK)


class RecordingSwitch:
    def __init__(self):
        self.calls = []

    def on(self):
        self.calls.append("on")

    def off(self):
        self.calls.append("off")


def test_pump_switches_output_on_then_off():
    output = RecordingSwitch()
    assert Pump("milk", output, 0).move() is True
    assert output.calls == ["on", "off"]


def wait_idle(thread):
    deadline = time.monotonic() + 2
    while thread.busy and time.monotonic() < deadline:
        time.sleep(0.01)


def test_submit_rejects_second_order_while_busy():
    sink = RecordingSink()
    steps, _ = default_steps(sink, mover_delay=0.2)
    thread = SequenceThread(DrinkSequence(steps, sink), sink, safe_stop=lambda: None)
    thread.start()
    assert thread.submit(DRINK) is True
    assert thread.submit(DRINK) is False
    thread.stop()


def test_cancelled_payment_reports_cancel_and_moves_nothing():
    sink = RecordingSink()
    steps, parts = default_steps(sink, card=FakeCard(cancel=True))
    stops = []
    thread = SequenceThread(DrinkSequence(steps, sink), sink, safe_stop=lambda: stops.append(1))
    thread.start()
    thread.submit(DRINK)
    wait_idle(thread)
    thread.stop()
    names = [n for n, _ in sink.events]
    assert "drink_cancelled" in names and "drink_failed" not in names
    assert parts["screw"].moves == 0
    assert stops == []


def test_failure_calls_safe_stop_and_reports_error():
    sink = RecordingSink()
    stops = []
    thread = SequenceThread(DrinkSequence([RaisingStep()], sink), sink, safe_stop=lambda: stops.append(1))
    thread.start()
    assert thread.submit(DRINK) is True
    wait_idle(thread)
    thread.stop()
    assert stops == [1]
    assert "drink_failed" in [n for n, _ in sink.events]
    assert thread.busy is False


def test_failing_safe_stop_still_reports_and_keeps_thread_alive():
    sink = RecordingSink()

    def bad_safe_stop():
        raise OSError("I2C gone")

    thread = SequenceThread(DrinkSequence([RaisingStep()], sink), sink, safe_stop=bad_safe_stop)
    thread.start()
    thread.submit(DRINK)
    wait_idle(thread)
    assert "drink_failed" in [n for n, _ in sink.events]
    assert thread.is_alive()
    assert thread.submit(DRINK) is True   # a second order is still processed
    wait_idle(thread)
    assert [n for n, _ in sink.events].count("drink_failed") == 2
    thread.stop()


def test_stop_interrupts_drink_between_steps():
    sink = RecordingSink()
    steps, parts = default_steps(sink, mover_delay=0.2)
    stops = []
    thread = SequenceThread(DrinkSequence(steps, sink), sink, safe_stop=lambda: stops.append(1))
    thread.start()
    thread.submit(DRINK)
    time.sleep(0.05)
    thread.stop()
    thread.join(timeout=1)
    assert not thread.is_alive()
    assert parts["turntable"].turns == 0
    assert stops == [1]
