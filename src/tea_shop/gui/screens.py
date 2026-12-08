"""Which screen the touchscreen should show, decided from the machine's state."""
from enum import Enum

TOUCH_AWAKE_S = 60   # a tap keeps the screen awake this long, like the wake sensor does


class Screen(Enum):
    SLEEP = "sleep"
    WELCOME = "welcome"
    MENU = "menu"
    PAY = "pay"
    MAKING = "making"
    READY = "ready"
    ERROR = "error"


def awake_or_touched(sensor_awake, last_touch, now, window_s=TOUCH_AWAKE_S):
    """Awake if the sensor says someone is there, or the screen was touched recently."""
    return sensor_awake or (last_touch is not None and now - last_touch < window_s)


def choose_screen(awake, welcomed, paying, busy, ready, error):
    """The one screen to show. A running machine always wins over sleep and errors."""
    if paying:
        return Screen.PAY
    if busy:
        return Screen.MAKING
    if error:
        return Screen.ERROR
    if ready:
        return Screen.READY
    if not awake:
        return Screen.SLEEP
    if not welcomed:
        return Screen.WELCOME
    return Screen.MENU
