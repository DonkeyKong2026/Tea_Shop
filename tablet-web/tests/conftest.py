"""Keep the tests away from the real pin_layout.csv and pinouts/ folder: pins.py reads these paths when it is imported."""
import os
import tempfile

_scratch = tempfile.mkdtemp(prefix="tea_pins_")
os.environ["TEA_PIN_LAYOUT"] = os.path.join(_scratch, "pin_layout.csv")
os.environ["TEA_PIN_HISTORY"] = os.path.join(_scratch, "pinouts")
