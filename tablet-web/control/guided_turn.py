"""Turntable turn that stops when the cup reaches the boba station.

The second HC-SR04 watches the boba station. The table spins at full speed for
`fast_steps`, then creeps one step at a time and pings the sensor between steps
(60 ms apart, so old echoes don't get counted). It stops once the cup reads
target +/- tolerance for `readings` pings in a row, then runs `extra_steps` to
center it. If the cup still hasn't shown up after `max_steps`, the table stops
and the drink fails instead of spinning forever.
"""


class GuidedTurn:
    def __init__(self, stepper, sensor, target_m, tolerance_m, fast_steps=40, max_steps=65,
                 readings=2, creep_delay_s=0.06, extra_steps=0, log=print):
        self.stepper = stepper
        self.sensor = sensor
        self.target_m = target_m
        self.tolerance_m = tolerance_m
        self.fast_steps = fast_steps
        self.max_steps = max_steps
        self.readings = readings
        self.creep_delay_s = creep_delay_s
        self.extra_steps = extra_steps
        self.log = log
        self.last_steps = 0     # how many steps the last turn took (for tuning)

    def cup_in_place(self, distance_m):
        return distance_m is not None and abs(distance_m - self.target_m) <= self.tolerance_m

    def rotate_quarter(self):
        """Turn until the cup is at the boba station. Returns True when it gets there and
        raises if it never does.
        """
        stepper = self.stepper
        stepper.hold()
        try:
            for _ in range(self.fast_steps):
                stepper.step()
            steps, good = self.fast_steps, 0
            while steps < self.max_steps:
                stepper.step(self.creep_delay_s)
                steps += 1
                good = good + 1 if self.cup_in_place(self.sensor.distance_m()) else 0
                if good >= self.readings:
                    for _ in range(self.extra_steps):
                        stepper.step(self.creep_delay_s)
                    self.last_steps = steps + self.extra_steps
                    self.log(f"Turntable stopped at the cup after {self.last_steps} steps")
                    return True
            self.last_steps = steps
            raise RuntimeError(f"Turntable: no cup at the boba station after {steps} steps")
        finally:
            stepper.release()

    def release(self):
        self.stepper.release()
