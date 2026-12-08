from pins import PINS, Pin, find_duplicates

TIMING_OWNERS = {"stepper", "wake sensor", "heater", "shaker", "rgb"}


def test_no_duplicate_pins():
    assert find_duplicates(PINS) == []


def test_find_duplicates_detects_clash():
    pins = [Pin("a", "heater", "x", "PI", 18), Pin("b", "shaker", "y", "PI", 18)]
    assert find_duplicates(pins) == [("PI", 18)]


def test_timing_and_pwm_pins_are_on_pi():
    for pin in PINS:
        if pin.owner in TIMING_OWNERS:
            assert pin.where == "PI", pin.name
