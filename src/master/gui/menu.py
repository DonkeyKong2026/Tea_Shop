"""The teas on the menu, in one place. Change a tea here and the whole screen follows.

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
    Tea("抹", "Matcha milk tea", "抹茶ミルクティー", "#8DA35A", "#B9D27A", "Grassy, creamy green tea"),
    Tea("焙", "Hojicha milk tea", "ほうじ茶ミルクティー", "#9A6B45", "#E0A86E", "Roasted, toasty tea"),
    Tea("黒", "Brown sugar", "黒糖ミルク", "#5B3A28", "#E9B949", "Caramel syrup with fresh milk"),
    Tea("桜", "Sakura", "桜ティー", "#E8A6B3", "#FFC4D0", "Light cherry-blossom tea"),
]
