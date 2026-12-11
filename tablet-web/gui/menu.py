"""The drinks on the menu, in one place. Change a drink here and the whole screen follows.

The order here is the order of the lanterns on the screen. There is one pump, so every drink pours the same thing.

icon:  picture in the drink's badge ("phin", "leaf" or "bean", drawn in gui/icons.py)
local: the drink's Vietnamese name, shown small under the English one
tea:   cup liquid colour
glow:  lighter accent (badge ring, straw, fireworks)
silk:  colour of the drink's silk lantern
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Tea:
    icon: str
    name: str
    local: str
    tea: str
    glow: str
    silk: str
    blurb: str


MENU = [
    Tea("phin", "Vietnamese Coffee", "Cà phê sữa", "#5C3A24", "#F0B060", "#E8862A",
        "Strong drip coffee with sweet milk"),
    Tea("leaf", "Pandan Milk Tea", "Trà sữa lá dứa", "#B5CF8A", "#CDEB8F", "#3E9B57",
        "Fragrant pandan leaf and milk"),
    Tea("bean", "Red Bean Milk Tea", "Trà sữa đậu đỏ", "#C9958C", "#F4A8A0", "#C8323C",
        "Sweet red beans, creamy tea"),
]
