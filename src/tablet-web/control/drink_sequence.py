"""The drink-making sequence: a list of Steps run in order.

To add a station (the real arm, payment, music...), write a new Step class with
a `name` and a `run(drink) -> True`, and put it in the list in build_default_steps.
DrinkSequence itself never changes.
"""


class RotateStep:
    def __init__(self, rotator, name="Turning"):
        self.rotator = rotator
        self.name = name

    def run(self, drink):
        return self.rotator.rotate_quarter()


class PourStep:
    name = "Pouring tea"

    def __init__(self, pour):
        self.pour = pour

    def run(self, drink):
        return self.pour.move()


class DispenseStep:
    name = "Adding boba and sugar"

    def __init__(self, boba, shaker):
        self.boba = boba
        self.shaker = shaker

    def run(self, drink):
        return self.boba.move() and self.shaker.move()


class StirStep:
    name = "Stirring"

    def __init__(self, arm):
        self.arm = arm

    def run(self, drink):
        return self.arm.move()


class ServeStep:
    name = "Serving"

    def __init__(self, sink):
        self.sink = sink

    def run(self, drink):
        self.sink.drink_ready()
        return True


def build_default_steps(turntable, pour, boba, shaker, arm, sink):
    return [
        RotateStep(turntable),
        PourStep(pour),
        RotateStep(turntable),
        DispenseStep(boba, shaker),
        RotateStep(turntable),
        StirStep(arm),
        RotateStep(turntable),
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
