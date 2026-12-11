"""Pre-render the street scene's art for the tablet page, using the Qt GUI's own drawing code.

The tablet page draws exactly what gui/ draws on the 3.5-inch screen. This script
runs gui/backdrop.py, gui/lanterns.py, gui/icons.py and gui/effects.py once and
saves the results as PNGs in web/static/art/. The page then only moves, rotates
and fades those images, so the two GUIs can't drift apart.

main_web.py calls ensure_art() at start. It redraws the art only when the menu
(gui/menu.py) or ART_VERSION changed. It needs PySide6, which main.py already needs.
Run it by hand:  python3 -m web.make_art
"""
import json
import os
from dataclasses import asdict
from pathlib import Path

ART_DIR = Path(__file__).resolve().parent / "static" / "art"
ART_VERSION = 1      # bump after changing anything in gui/ the art is drawn from
SCALE = 4            # pixels per logical pixel (the scene is 480x320 logical)
ICON_SIZE = 34       # the badge icon on the tea card, logical pixels


def signature(menu):
    return {"version": ART_VERSION, "scale": SCALE, "menu": [asdict(tea) for tea in menu]}


def is_current(menu, art_dir=ART_DIR):
    try:
        return json.loads((art_dir / "art.json").read_text(encoding="utf-8")) == signature(menu)
    except (OSError, ValueError):
        return False


def build(menu, art_dir=ART_DIR):
    """Draw every image into art_dir and write art.json last, so a half-made set isn't trusted."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
    from PySide6.QtCore import Qt

    app = QGuiApplication.instance() or QGuiApplication([])   # noqa: F841 (needed for QPixmap)
    from gui import look
    from gui.backdrop import build_backdrop
    from gui.effects import make_dot_pixmap
    from gui.icons import draw_icon
    from gui.lanterns import make_halo_pixmap, make_lantern_pixmap

    art_dir.mkdir(parents=True, exist_ok=True)
    build_backdrop(SCALE).save(str(art_dir / "backdrop.png"))
    for i, tea in enumerate(menu):
        make_lantern_pixmap(tea.silk, tea.icon, True, SCALE).save(str(art_dir / f"lantern{i}_lit.png"))
        make_lantern_pixmap(tea.silk, tea.icon, False, SCALE).save(str(art_dir / f"lantern{i}_unlit.png"))
        make_halo_pixmap(tea.silk, SCALE).save(str(art_dir / f"halo{i}.png"))
    for icon in sorted({tea.icon for tea in menu}):
        pix = QPixmap(ICON_SIZE * SCALE, ICON_SIZE * SCALE)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(SCALE, SCALE)
        draw_icon(p, icon, ICON_SIZE / 2, ICON_SIZE / 2, ICON_SIZE)
        p.end()
        pix.save(str(art_dir / f"icon_{icon}.png"))
    make_dot_pixmap(look.GOLD, SCALE).save(str(art_dir / "firefly.png"))
    (art_dir / "art.json").write_text(json.dumps(signature(menu)), encoding="utf-8")


def ensure_art(menu, art_dir=ART_DIR, log=print):
    """Redraw the art if the menu changed. It never stops the machine: if drawing fails,
        the page falls back to simple shapes for anything missing.
    """
    if is_current(menu, art_dir):
        return True
    try:
        log("Drawing the tablet art from gui/ (menu changed)...")
        build(menu, art_dir)
        return True
    except Exception as exc:   # e.g. PySide6 missing
        log(f"Could not draw the tablet art ({exc}); the page will use simple shapes.")
        return False


if __name__ == "__main__":
    from gui.menu import MENU
    build(MENU)
    print(f"Art written to {ART_DIR}")
