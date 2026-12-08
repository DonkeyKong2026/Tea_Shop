from pins import PINS, Pin, find_duplicates

TIMING_OWNERS = {"stepper", "wake sensor"}


def test_no_duplicate_pins():
    assert find_duplicates(PINS) == []


def test_find_duplicates_detects_clash():
    pins = [Pin("a", "stepper", "x", "PI", 22), Pin("b", "wake sensor", "y", "PI", 22)]
    assert find_duplicates(pins) == [("PI", 22)]


def test_timing_and_pwm_pins_are_on_pi():
    for pin in PINS:
        if pin.owner in TIMING_OWNERS:
            assert pin.where == "PI", pin.name


def test_display_pins_are_listed_and_not_used_by_other_parts():
    display = {p.number for p in PINS if p.owner == "display"}
    assert display == {7, 8, 9, 10, 11, 17, 24, 25}
    others = [p.name for p in PINS if p.owner != "display" and p.where == "PI" and p.number in display]
    assert others == []
