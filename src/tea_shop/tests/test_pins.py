from pins import I2C_SCL, I2C_SDA, PINS, Pin, find_duplicates

USABLE_GPIO = set(range(2, 28))
BOOT_LOW_GPIO = set(range(9, 28))


def test_no_duplicate_pins():
    assert find_duplicates(PINS) == []


def test_find_duplicates_detects_clash():
    pins = [Pin("a", "stepper", "x", 22), Pin("b", "wake sensor", "y", 22)]
    assert find_duplicates(pins) == [22]


def test_every_usable_gpio_is_listed_once():
    assert sorted(p.number for p in PINS) == sorted(USABLE_GPIO)


def test_i2c_pins_are_kept_for_i2c():
    assert {p.number for p in PINS if p.owner == "i2c"} == {I2C_SDA, I2C_SCL}


def test_pumps_and_led_start_off_while_the_pi_boots():
    assert all(p.number in BOOT_LOW_GPIO for p in PINS if p.owner in ("pumps", "temperature"))


def test_each_stepper_coil_starts_unpowered_while_the_pi_boots():
    from pins import ARM_BASE_PINS, ARM_SHOULDER_PINS, SCREW_PINS, TURNTABLE_PINS
    for driver in (TURNTABLE_PINS, SCREW_PINS, ARM_BASE_PINS, ARM_SHOULDER_PINS):
        for coil in (driver[:2], driver[2:]):
            assert len({pin in BOOT_LOW_GPIO for pin in coil}) == 1, driver
