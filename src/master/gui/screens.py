"""Which screen the touchscreen should show, decided from the machine's state."""
from enum import Enum

TOUCH_AWAKE_S = 60   # a tap keeps the screen awake this long, like the wake sensor does


class Screen(Enum):
    SLEEP = "sleep"
    WAIT = "wait"
    MENU = "menu"
    MAKING = "making"
    READY = "ready"
    ERROR = "error"


def awake_or_touched(sensor_awake, last_touch, now, window_s=TOUCH_AWAKE_S):
    """Awake if the sensor says someone is there, or the screen was touched recently."""
    return sensor_awake or (last_touch is not None and now - last_touch < window_s)


def choose_screen(awake, orders_open, busy, ready, error):
    if busy:
        return Screen.MAKING   # never sleep, wait or show an error over a moving machine
    if error:
        return Screen.ERROR
    if ready:
        return Screen.READY
    if not awake:
        return Screen.SLEEP
    if not orders_open:
        return Screen.WAIT
    return Screen.MENU
