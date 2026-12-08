"""The drink-making sequence: a list of Steps run in order.

Each step's run(drink) must return True before the next one starts. To add a
station, write a Step class with a `kind`, a `label` and a `run(drink) -> True`,
and put it in the list in build_default_steps. The touchscreen follows the
StepKind, and the progress count follows the list, so nothing else needs to change.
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
    """Any part with a move() that returns True when it has finished."""

    def __init__(self, kind, label, mover):
        self.kind = kind
        self.label = label
        self.mover = mover

    def run(self, drink):
        """Run the part's movement."""
        return self.mover.move()


class RotateStep:
    """A quarter turn of the turntable."""

    kind = StepKind.TURN
    label = "Turning"

    def __init__(self, rotator):
        self.rotator = rotator

    def run(self, drink):
        """Turn the table 90 degrees."""
        return self.rotator.rotate_quarter()


class PourStep:
    """Runs the pump for the chosen drink: drink 1 -> pump 1, and so on."""

    kind = StepKind.POUR
    label = "Pouring drink"

    def __init__(self, pumps, drink_count):
        if len(pumps) != drink_count:
            raise ValueError(f"{drink_count} drinks on the menu but {len(pumps)} drink pumps: "
                             "every drink needs its own pump")
        self.pumps = pumps

    def run(self, drink):
        """Run the chosen drink's pump."""
        return self.pumps[drink.index].move()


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


def build_default_steps(card, screw, turntable, pumps, milk, arm, sink, drink_count):
    """Pay, drop a cup, turn it to the pumps, pour the drink and milk, carry it to the stand.

    Raises ValueError if there isn't exactly one pump per drink.
    """
    return [
        PaymentStep(card),
        MoveStep(StepKind.DISPENSE_CUP, "Dispensing cup", screw),
        RotateStep(turntable),
        PourStep(pumps, drink_count),
        MoveStep(StepKind.ADD_MILK, "Adding milk", milk),
        MoveStep(StepKind.MOVE_TO_STAND, "Moving cup to stand", arm),
        ServeStep(sink),
    ]


class DrinkSequence:
    """Runs a list of steps for one drink, reporting each step as it starts."""

    def __init__(self, steps, sink):
        self.steps = steps
        self.sink = sink
        self.total = sum(1 for step in steps if step.kind not in NOT_PROGRESS_STEPS)

    def run(self, drink, should_stop=lambda: False):
        """Run every step in order. Each step must return True before the next starts."""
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
