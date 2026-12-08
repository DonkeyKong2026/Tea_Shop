"""Which screen the touchscreen should show, decided from the machine's state."""
from enum import Enum


class Screen(Enum):
    SLEEP = "sleep"
    WAIT = "wait"
    MENU = "menu"
    MAKING = "making"
    READY = "ready"
    ERROR = "error"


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
