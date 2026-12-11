"""Keeps the layers apart, so a change in one part can't quietly break another.

Every module may import the standard library and third-party packages freely.
Among the project's own modules, each layer may only import the ones listed in
ALLOWED. main.py and arm_test.py are the entry points that wire everything
together, so they may import anything.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCAL = {"control", "gui", "hardware", "interfaces", "pins", "pin_editor", "settings", "main", "web", "main_web"}
ALLOWED = {
    "interfaces": set(),
    "pins": set(),
    "pin_editor": {"pins"},     # the editing tool sits on top of the layout; the machine never imports it
    "settings": set(),
    "control": {"interfaces", "control"},
    "hardware": {"interfaces", "hardware"},
    "gui": {"interfaces", "gui"},
    "web": {"interfaces", "gui", "web"},   # the tablet display reuses the Qt GUI's menu, screens and art
}
ENTRY_POINTS = {"main", "main_web", "arm_test", "bench"}


def layer_of(path):
    """The layer a source file belongs to: its package, or its own name for a top-level module."""
    relative = path.relative_to(ROOT)
    return relative.parts[0] if len(relative.parts) > 1 else relative.stem


def local_imports(path):
    """Top-level names of the project's own modules that a file imports, anywhere in the file."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        else:
            continue
        found.update(name.split(".")[0] for name in names if name.split(".")[0] in LOCAL)
    return found


def source_files():
    """Every project source file, tests excluded."""
    return sorted(p for p in ROOT.rglob("*.py") if "tests" not in p.relative_to(ROOT).parts)


@pytest.mark.parametrize("path", source_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_module_only_imports_what_its_layer_allows(path):
    layer = layer_of(path)
    if layer in ENTRY_POINTS:
        return
    assert layer in ALLOWED, f"{path.relative_to(ROOT)} is in no known layer; add it to ALLOWED"
    forbidden = local_imports(path) - ALLOWED[layer]
    assert not forbidden, f"{path.relative_to(ROOT)} must not import {sorted(forbidden)}"
