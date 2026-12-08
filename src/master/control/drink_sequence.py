"""The drink-making sequence: a list of Steps run in order.

Each step's run(drink) must return True before the next one starts. To add a
station, write a Step class with a `name` and a `run(drink) -> True`, and put
it in the list in build_default_steps.
"""

PAYMENT_STEP = "Payment"
SERVE_STEP = "Serving"


class PaymentStep:
    name = PAYMENT_STEP

    def __init__(self, card):
        self.card = card

    def run(self, drink):
        """Wait for a card tap. Raises PaymentCancelled if the customer cancels or walks off."""
        self.card.arm()
        return self.card.wait_for_tap()


class MoveStep:
    """Any part with a move() that returns True when it has finished."""

    def __init__(self, name, mover):
        self.name = name
        self.mover = mover

    def run(self, drink):
        return self.mover.move()


class RotateStep:
    def __init__(self, rotator, name="Turning"):
        self.rotator = rotator
        self.name = name

    def run(self, drink):
        return self.rotator.rotate_quarter()


class PourStep:
    """Runs the pump for the chosen drink: drink 1 -> pump 1, and so on."""

    name = "Pouring drink"

    def __init__(self, pumps):
        self.pumps = pumps

    def run(self, drink):
        return self.pumps[drink.index].move()


class ServeStep:
    name = SERVE_STEP

    def __init__(self, sink):
        self.sink = sink

    def run(self, drink):
        self.sink.drink_ready()
        return True


def build_default_steps(card, screw, turntable, pumps, milk, arm, sink):
    """Pay, drop a cup, turn it to the pumps, pour the drink and milk, carry it to the stand."""
    return [
        PaymentStep(card),
        MoveStep("Dispensing cup", screw),
        RotateStep(turntable),
        PourStep(pumps),
        MoveStep("Adding milk", milk),
        MoveStep("Moving cup to stand", arm),
        ServeStep(sink),
    ]


class DrinkSequence:
    def __init__(self, steps, sink):
        self.steps = steps
        self.sink = sink

    def run(self, drink, should_stop=lambda: False):
        """Run every step in order. Each step must return True before the next starts."""
        for step in self.steps:
            if should_stop():
                raise RuntimeError("Stopped before " + step.name)
            self.sink.step_started(step.name)
            if step.run(drink) is not True:
                raise RuntimeError(f"{step.name} did not finish")
        return True
