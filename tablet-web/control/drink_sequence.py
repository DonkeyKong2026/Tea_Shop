"""The drink sequence: a list of steps that run one after another.

A step's run(drink) has to return True before the next one starts. To add a
station, write a Step class with a `kind`, a `label` and a `run(drink)` that
returns True, then put it in the list in build_default_steps. The touchscreen
follows the StepKind and the progress count follows the list, so nothing else
needs to change.
"""
from interfaces import NOT_PROGRESS_STEPS, StepEvent, StepKind


class PaymentStep:
    kind = StepKind.PAYMENT
    label = "Payment"

    def __init__(self, card):
        self.card = card

    def run(self, drink):
        """Wait for a card tap. Raises PaymentCancelled if the customer cancels or walks off."""
        self.card.arm()
        return self.card.wait_for_tap()


class MoveStep:
    """Wraps any part whose move() returns True when it's done."""

    def __init__(self, kind, label, mover):
        self.kind = kind
        self.label = label
        self.mover = mover

    def run(self, drink):
        """Run the part's movement."""
        return self.mover.move()


class RotateStep:
    """Turns the turntable a quarter turn."""

    kind = StepKind.TURN
    label = "Turning"

    def __init__(self, rotator):
        self.rotator = rotator

    def run(self, drink):
        """Turn the table 90 degrees."""
        return self.rotator.rotate_quarter()


class PourStep:
    """Runs the drink pump. There's only one pump, so every drink pours the same thing
    and the choice on the screen just changes what the screen shows.
    """

    kind = StepKind.POUR
    label = "Pouring drink"

    def __init__(self, pump):
        self.pump = pump

    def run(self, drink):
        return self.pump.move()


class ServeStep:
    """Tells the screen the drink is ready."""

    kind = StepKind.SERVE
    label = "Serving"

    def __init__(self, sink):
        self.sink = sink

    def run(self, drink):
        """Report the finished drink."""
        self.sink.drink_ready()
        return True


def build_default_steps(card, boba, turntable, pump, arm, sink):
    """Pay, pour, turn the cup to the boba dispenser, add boba, carry it to the stand.

    The cup is put under the pump by hand, since nothing dispenses cups. If there's a
    cup sensor, the turn stops when the cup reaches the boba station (GuidedTurn).
    """
    return [
        PaymentStep(card),
        PourStep(pump),
        RotateStep(turntable),
        MoveStep(StepKind.ADD_BOBA, "Adding boba", boba),
        MoveStep(StepKind.MOVE_TO_STAND, "Moving cup to stand", arm),
        ServeStep(sink),
    ]


class DrinkSequence:
    """Runs the steps for one drink and reports each one as it starts."""

    def __init__(self, steps, sink):
        self.steps = steps
        self.sink = sink
        self.total = sum(1 for step in steps if step.kind not in NOT_PROGRESS_STEPS)

    def run(self, drink, should_stop=lambda: False):
        """Run the steps in order, moving on only once each one returns True."""
        number = 0
        for step in self.steps:
            if should_stop():
                raise RuntimeError("Stopped before " + step.label)
            if step.kind not in NOT_PROGRESS_STEPS:
                number += 1
            shown = number if step.kind not in NOT_PROGRESS_STEPS else 0
            self.sink.step_started(StepEvent(step.kind, step.label, shown, self.total))
            if step.run(drink) is not True:
                raise RuntimeError(f"{step.label} did not finish")
        return True
