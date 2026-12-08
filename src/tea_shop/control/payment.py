"""Card-tap payment: something held close to the range finder counts as a tap.

The range thread feeds every distance reading to update(). Only while a payment
is waiting (between arm() and the tap) do readings count.
"""
import threading
import time

from interfaces import PaymentCancelled


class CardTap:
    """A CardReader that counts something held close to the range finder as a card tap."""

    def __init__(self, tap_distance_m: float, needed: int, timeout_s: float):
        self.tap_distance_m = tap_distance_m
        self.needed = needed
        self.timeout_s = timeout_s
        self.armed = False
        self.streak = 0
        self.paid = threading.Event()
        self.cancelled = threading.Event()

    def arm(self):
        """Start waiting for a new tap, forgetting any earlier tap or cancel."""
        self.streak = 0
        self.paid.clear()
        self.cancelled.clear()
        self.armed = True

    def update(self, distance_m):
        """Count one reading. `needed` close readings in a row while armed is a tap."""
        if not self.armed:
            return
        close = distance_m is not None and distance_m < self.tap_distance_m
        self.streak = self.streak + 1 if close else 0
        if self.streak >= self.needed:
            self.armed = False
            self.paid.set()

    def cancel(self):
        """Give up on the payment that is waiting (Cancel button, or shutdown)."""
        self.cancelled.set()

    def wait_for_tap(self):
        """Block until a card is tapped. Raises PaymentCancelled on cancel or timeout."""
        deadline = time.monotonic() + self.timeout_s
        try:
            while not self.paid.wait(0.05):
                if self.cancelled.is_set():
                    raise PaymentCancelled("Payment cancelled")
                if time.monotonic() > deadline:
                    raise PaymentCancelled("No card was tapped")
            return True
        finally:
            self.armed = False
