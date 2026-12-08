"""The coil sequence for a stepper on a DRV8833 dual H-bridge.

A DRV8833 has no STEP or DIR input: the controller switches the motor's two
coils itself through IN1-IN4 (IN1/IN2 = coil A, IN3/IN4 = coil B). Walking
forwards through FULL_STEPS turns the motor one way, backwards the other way.
Which way is "forwards" for a joint depends on how its coils are wired, so each
motor has a `reversed` setting in settings.py.
"""
FULL_STEPS = ((1, 0, 1, 0),
              (0, 1, 1, 0),
              (0, 1, 0, 1),
              (1, 0, 0, 1))
OFF = (0, 0, 0, 0)


def coil_levels(phase):
    """IN1-IN4 levels for a step phase; any integer, it wraps every 4 steps."""
    return FULL_STEPS[phase % len(FULL_STEPS)]
