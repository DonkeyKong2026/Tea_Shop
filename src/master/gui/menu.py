"""The drinks on the menu, in one place. Change a drink here and the whole screen follows.

The order matters: the first drink is drink 1 (pump 1), the second pump 2, the third pump 3.

tea:  cup liquid colour
glow: lighter accent for the dusk sky (counter ring, straw, firework)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Tea:
    kanji: str
    name: str
    jp: str
    tea: str
    glow: str
    blurb: str


MENU = [
    Tea("珈", "Vietnamese Coffee", "ベトナムコーヒー", "#6B4330", "#E0A86E", "Strong coffee with sweet milk"),
    Tea("香", "Pandan Milk Tea", "パンダンミルクティー", "#A9C47F", "#CDEB8F", "Fragrant pandan leaf and milk"),
    Tea("豆", "Red Bean Milk Tea", "小豆ミルクティー", "#B98A84", "#F0A8A0", "Sweet azuki beans, creamy tea"),
]
