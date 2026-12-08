from gui.screens import Screen, choose_screen


def pick(awake=True, orders_open=True, busy=False, ready=False, error=None):
    return choose_screen(awake, orders_open, busy, ready, error)


def test_choose_screen_menu_when_awake_and_green():
    assert pick() is Screen.MENU


def test_choose_screen_wait_when_not_green():
    assert pick(orders_open=False) is Screen.WAIT


def test_choose_screen_making_overrides_sleep_and_wait():
    assert pick(awake=False, orders_open=False, busy=True) is Screen.MAKING


def test_choose_screen_error_overrides_ready_and_sleep():
    assert pick(awake=False, ready=True, error="boom") is Screen.ERROR


def test_choose_screen_drink_in_progress_hides_error_until_done():
    # temperature sensor failed mid-drink: keep showing MAKING while things still move
    assert pick(busy=True, error="Temperature sensor failed") is Screen.MAKING


def test_choose_screen_sleep_when_not_awake():
    assert pick(awake=False, orders_open=False) is Screen.SLEEP


def test_choose_screen_ready_before_menu():
    assert pick(ready=True) is Screen.READY
