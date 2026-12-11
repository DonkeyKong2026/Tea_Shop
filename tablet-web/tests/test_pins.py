from pins import PINS, Pin, find_duplicates

TIMING_OWNERS = {"stepper", "boba", "wake sensor", "cup sensor"}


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
    assert display == {8, 9, 10, 11}       # 24/25 went to the boba dispenser, 7 the pump, 17 the cup sensor
    others = [p.name for p in PINS if p.owner != "display" and p.where == "PI" and p.number in display]
    assert others == []


def test_constants_match_the_rows():
    import pins
    by_name = {p.name: p.number for p in PINS}
    assert pins.STEPPER_PINS == tuple(by_name[n] for n in ("AIN1", "AIN2", "BIN1", "BIN2"))
    assert pins.PUMP == by_name["PUMP"] and pins.CARD_SENSOR_PINS is None
    assert pins.MCP_ARM_COILS[2] == tuple(by_name[f"ELBW_{n}"] for n in ("AIN1", "AIN2", "BIN1", "BIN2"))
