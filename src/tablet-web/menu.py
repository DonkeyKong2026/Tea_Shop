"""The tea menu, in one place. Both GUIs use it (main.py and the tablet page via /menu.json).

Changing a tea is a one-line edit. `Drink(index, name)` sent to the controller is unchanged.
"""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Tea:
    kanji: str
    name: str
    tea: str     # cup liquid colour
    glow: str    # accent / firework colour (lighter, so it reads on the dusk sky)
    blurb: str   # one-liner shown on the counter


MENU = [
    Tea("抹", "Matcha milk tea", "#8DA35A", "#B9D27A", "Grassy, creamy green tea"),
    Tea("焙", "Hojicha milk tea", "#9A6B45", "#E0A86E", "Roasted, toasty tea"),
    Tea("黒", "Brown sugar", "#5B3A28", "#E9B949", "Caramel syrup with fresh milk"),
    Tea("桜", "Sakura", "#E8A6B3", "#FFC4D0", "Light cherry-blossom tea"),
]

DRINK_NAMES = [tea.name for tea in MENU]


def menu_json():
    """The menu as plain JSON-ready data (served at GET /menu.json)."""
    return [asdict(tea) for tea in MENU]
