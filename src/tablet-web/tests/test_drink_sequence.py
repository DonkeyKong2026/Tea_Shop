import time

import pytest

from control.drink_sequence import DrinkSequence, build_default_steps
from control.threads import SequenceThread
from hardware.placeholders import PlaceholderMover
from hardware.sim import RecordingSink, SimMover, SimRotator
from interfaces import Drink

DRINK = Drink(0, "Drink 1")


def default_steps(sink, mover_delay=0.0):
    rotator = SimRotator(delay_s=0)
    steps = build_default_steps(rotator, SimMover(mover_delay), SimMover(0), SimMover(0), SimMover(0), sink)
    return steps, rotator


def test_default_steps_order():
    steps, _ = default_steps(RecordingSink())
    assert [s.name for s in steps] == ["Turning", "Pouring tea", "Turning", "Adding boba and sugar",
                                       "Turning", "Stirring", "Turning", "Serving"]


def test_every_step_returns_true():
    steps, _ = default_steps(RecordingSink())
    for step in steps:
        assert step.run(DRINK) is True


def test_sequence_runs_four_quarter_turns_and_reports_ready():
    sink = RecordingSink()
    steps, rotator = default_steps(sink)
    assert DrinkSequence(steps, sink).run(DRINK) is True
    assert rotator.turns == 4
    assert sink.events[-1] == ("drink_ready", ())
    assert [n for n, _ in sink.events].count("step_started") == 8


class FalseStep:
    name = "Broken"

    def run(self, drink):
        return False


class RaisingStep:
    name = "Exploding"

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


def test_placeholder_switches_output():
    output = RecordingSwitch()
    assert PlaceholderMover("pour", 0, output).move() is True
    assert output.calls == ["on", "off"]


def test_placeholder_without_output():
    assert PlaceholderMover("arm", 0).move() is True


def test_submit_rejects_second_order_while_busy():
    sink = RecordingSink()
    steps, _ = default_steps(sink, mover_delay=0.2)
    thread = SequenceThread(DrinkSequence(steps, sink), sink, safe_stop=lambda: None)
    thread.start()
    assert thread.submit(DRINK) is True
    assert thread.submit(DRINK) is False
    thread.stop()


def test_failure_calls_safe_stop_and_reports_error():
    sink = RecordingSink()
    stops = []
    thread = SequenceThread(DrinkSequence([RaisingStep()], sink), sink, safe_stop=lambda: stops.append(1))
    thread.start()
    assert thread.submit(DRINK) is True
    deadline = time.monotonic() + 1
    while thread.busy and time.monotonic() < deadline:
        time.sleep(0.01)
    thread.stop()
    assert stops == [1]
    assert "drink_failed" in [n for n, _ in sink.events]
    assert thread.busy is False


def wait_idle(thread):
    deadline = time.monotonic() + 2
    while thread.busy and time.monotonic() < deadline:
        time.sleep(0.01)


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
    steps, rotator = default_steps(sink, mover_delay=0.2)
    stops = []
    thread = SequenceThread(DrinkSequence(steps, sink), sink, safe_stop=lambda: stops.append(1))
    thread.start()
    thread.submit(DRINK)
    time.sleep(0.05)
    thread.stop()
    thread.join(timeout=1)
    assert not thread.is_alive()
    assert rotator.turns < 4
    assert stops == [1]
