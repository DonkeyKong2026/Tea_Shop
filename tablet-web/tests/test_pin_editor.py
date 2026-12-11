"""The pin editor and its CSV files, checked without a Pi."""
import datetime

import pytest

import pin_editor
import pins
from pin_editor import Editor
from pins import PinLayoutError, default_values, parse_value, validate


def test_defaults_have_no_errors():
    errors, _ = validate(default_values())
    assert errors == []


def test_pump_on_a_boot_high_pin_is_a_warning_not_an_error():
    errors, warnings = validate(default_values())
    assert errors == []
    assert any("PUMP" in w for w in warnings)
    values = default_values()
    values["PUMP"] = 13
    assert not any("PUMP" in w for w in validate(values)[1])


def test_blank_pins_are_allowed_but_reported():
    values = default_values()
    values["BOBA_AIN1"] = None
    errors, warnings = validate(values)
    assert errors == []
    assert any("BOBA_AIN1" in w for w in warnings)


def test_clash_is_an_error_and_names_both_pins():
    values = default_values()
    values["PUMP"] = values["HEATER"]
    errors, _ = validate(values)
    assert any("PUMP" in e and "HEATER" in e for e in errors)
    assert {"PUMP", "HEATER"} <= pins.clashes(values)


def test_pi_and_mcp_pins_with_the_same_number_do_not_clash():
    assert validate(default_values())[0] == []     # GPIO 4 / MCP 4 are both in use by default


@pytest.mark.parametrize("name, text", [("PUMP", "0"), ("PUMP", "28"), ("PUMP", "abc"), ("BASE_AIN1", "16"),
                                        ("SDA", "5"), ("SDA", ""), ("NOPE", "1"), ("MCP9808_ADDR", "0x90")])
def test_bad_values_are_refused(name, text):
    with pytest.raises(PinLayoutError):
        parse_value(name, text)


@pytest.mark.parametrize("text, expected", [("13", 13), ("gpio13", 13), ("-", None), ("blank", None), ("", None)])
def test_pin_values_parse(text, expected):
    assert parse_value("PUMP", text) == expected


def test_options_parse():
    assert parse_value("HEATER_ACTIVE_HIGH", "no") is False
    assert parse_value("MCP23017_ADDR", "0x21") == 0x21


def test_half_a_card_sensor_is_an_error():
    values = default_values()
    values["CARD_TRIG"] = 13
    assert any("CARD_" in e for e in validate(values)[0])
    values["CARD_ECHO"] = 14
    assert validate(values)[0] == []


def test_stepper_coil_pins_must_boot_at_the_same_level():
    values = default_values()
    values["AIN2"] = 8      # AIN1 is 23: one floats high at boot, the other low
    assert any("AIN1/AIN2" in w for w in validate(values)[1])


def test_csv_round_trip_keeps_every_value(tmp_path):
    values = default_values()
    values.update(PUMP=13, BOBA_AIN1=None, HEATER_ACTIVE_HIGH=False, MCP23017_ADDR=0x21, CARD_TRIG=14, CARD_ECHO=15)
    path = tmp_path / "layout.csv"
    pins.write_csv(values, path)
    again = default_values()
    again.update(pins.read_csv(path))
    assert again == values


def test_csv_with_an_unknown_name_is_refused(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("name,number\nWARP_DRIVE,5\n")
    with pytest.raises(PinLayoutError):
        pins.read_csv(path)


def make_editor(tmp_path, answers):
    lines = iter(answers)
    said = []
    editor = Editor(default_values(), ask=lambda prompt: next(lines), say=said.append,
                    layout_file=tmp_path / "layout.csv", history_dir=tmp_path / "pinouts")
    return editor, said


def test_editor_set_save_and_quit(tmp_path):
    editor, _ = make_editor(tmp_path, ["set PUMP 19", "set AIN1=13 AIN2=14", "save", "quit"])
    saved = editor.run()
    assert saved["PUMP"] == 19 and saved["AIN1"] == 13 and saved["AIN2"] == 14
    assert pins.read_csv(tmp_path / "layout.csv")["PUMP"] == 19


def test_editor_refuses_to_save_a_clash(tmp_path):
    editor, said = make_editor(tmp_path, ["set PUMP 18", "save", "quit", "n"])
    saved = editor.run()
    assert saved["PUMP"] == 7                       # nothing was saved
    assert not (tmp_path / "layout.csv").exists()
    assert any("not saved" in line for line in said)


def test_editor_swap_and_blank(tmp_path):
    editor, _ = make_editor(tmp_path, ["swap PUMP HEATER", "set TEMP_LED -", "save", "quit"])
    saved = editor.run()
    assert (saved["PUMP"], saved["HEATER"]) == (18, 7)
    assert saved["TEMP_LED"] is None


def test_editor_cannot_swap_a_pi_pin_with_an_mcp_pin(tmp_path):
    editor, said = make_editor(tmp_path, ["swap PUMP BASE_AIN1", "quit"])
    assert editor.run()["PUMP"] == 7
    assert any("can't swap" in line for line in said)


def test_editor_walk_keeps_changes_and_skips_enter(tmp_path):
    answers = ["walk pump", "13", "quit", "y"]
    editor, _ = make_editor(tmp_path, answers)
    assert editor.run()["PUMP"] == 13


def test_every_run_saves_a_snapshot_and_old_ones_can_be_loaded(tmp_path):
    history = tmp_path / "pinouts"
    layout = tmp_path / "layout.csv"
    say = lambda *_: None
    pin_editor.main(["--set", "PUMP=13"], say=say, layout_file=layout, history_dir=history)
    first = pins.history(history)
    assert len(first) == 1
    pin_editor.main(["--show"], say=say, layout_file=layout, history_dir=history)     # a run that changes nothing
    assert len(pins.history(history)) == 2
    pin_editor.main(["--set", "PUMP=14"], say=say, layout_file=layout, history_dir=history)
    assert pins.read_csv(layout)["PUMP"] == 14
    pin_editor.main(["--load", "1"], say=say, layout_file=layout, history_dir=history)   # the oldest: PUMP=13
    assert pins.read_csv(layout)["PUMP"] == 13
    assert len(pins.history(history)) == 4


def test_snapshots_in_the_same_second_do_not_overwrite(tmp_path):
    now = datetime.datetime(2026, 12, 11, 12, 0, 0)
    a = pins.snapshot(default_values(), tmp_path, now)
    b = pins.snapshot(default_values(), tmp_path, now)
    assert a != b and a.exists() and b.exists()


def test_a_broken_layout_file_does_not_stop_the_tool(tmp_path):
    layout = tmp_path / "layout.csv"
    layout.write_text("this is not a pin layout")
    said = []
    pin_editor.main(["--show"], say=said.append, layout_file=layout, history_dir=tmp_path / "pinouts")
    assert any("defaults" in line for line in said)


def test_machine_refuses_real_parts_with_blank_or_clashing_pins(monkeypatch):
    values = default_values()
    values["BOBA_AIN1"] = None
    monkeypatch.setattr(pins, "_VALUES", values)
    pins.require_valid_layout(["pump", "range"])                 # boba isn't being started
    with pytest.raises(PinLayoutError, match="BOBA_AIN1"):
        pins.require_valid_layout(["boba"])
    with pytest.raises(PinLayoutError):
        pins.require_valid_layout()
    values["PUMP"] = values["HEATER"]
    with pytest.raises(PinLayoutError, match="GPIO 18"):
        pins.require_valid_layout(["range"])
