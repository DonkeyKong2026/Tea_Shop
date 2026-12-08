import threading
import time

import pytest

from control.payment import CardTap
from interfaces import PaymentCancelled


def card_tap(tap_distance_m=0.05, needed=3, timeout_s=60.0):
    """A CardTap with the machine's usual settings unless a test overrides one."""
    return CardTap(tap_distance_m, needed, timeout_s)


def test_readings_before_arm_are_ignored():
    card = card_tap(needed=3)
    for _ in range(5):
        card.update(0.01)
    assert not card.paid.is_set()


def test_three_close_readings_in_a_row_pay():
    card = card_tap(tap_distance_m=0.05, needed=3)
    card.arm()
    for distance in (0.03, 0.04, None, 0.03, 0.03):
        card.update(distance)
    assert not card.paid.is_set()
    card.update(0.02)
    assert card.paid.is_set()
    assert card.wait_for_tap() is True


def test_far_readings_never_pay():
    card = card_tap(tap_distance_m=0.05, needed=3)
    card.arm()
    for _ in range(10):
        card.update(0.3)
    assert not card.paid.is_set()


def test_cancel_raises():
    card = card_tap()
    card.arm()
    threading.Timer(0.1, card.cancel).start()
    with pytest.raises(PaymentCancelled):
        card.wait_for_tap()


def test_timeout_raises():
    card = card_tap(timeout_s=0.1)
    card.arm()
    start = time.monotonic()
    with pytest.raises(PaymentCancelled):
        card.wait_for_tap()
    assert time.monotonic() - start < 1


def test_arm_forgets_an_old_cancel():
    card = card_tap(needed=1)
    card.cancel()
    card.arm()
    card.update(0.01)
    assert card.wait_for_tap() is True
