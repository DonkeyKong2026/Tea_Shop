from gui.screens import Screen, choose_screen


def pick(awake=True, welcomed=True, paying=False, busy=False, ready=False, error=None):
    return choose_screen(awake, welcomed, paying, busy, ready, error)


def test_welcome_first_then_menu():
    assert pick(welcomed=False) is Screen.WELCOME
    assert pick() is Screen.MENU


def test_pay_while_waiting_for_a_card():
    assert pick(paying=True, busy=True) is Screen.PAY


def test_making_overrides_sleep():
    assert pick(awake=False, busy=True) is Screen.MAKING


def test_error_overrides_ready_and_sleep():
    assert pick(awake=False, ready=True, error="boom") is Screen.ERROR


def test_drink_in_progress_hides_error_until_done():
    assert pick(busy=True, error="Pump failed") is Screen.MAKING


def test_sleep_when_not_awake():
    assert pick(awake=False, welcomed=False) is Screen.SLEEP


def test_ready_before_menu():
    assert pick(ready=True) is Screen.READY
