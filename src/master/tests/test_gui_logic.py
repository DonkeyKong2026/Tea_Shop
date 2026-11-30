"""Pure logic behind the night-market screen (no window is opened)."""
from gui.cup import FILL, PEARLS, TOTAL_STEPS, CupAnimation
from gui.lanterns import IDLE_PERIOD, column_centre, idle_glow, idle_lit, label_y, lantern_at
from gui.menu import MENU
from gui.scene import heat_progress
from gui.screens import TOUCH_AWAKE_S, awake_or_touched

STEPS = ["Turning", "Pouring tea", "Turning", "Adding boba and sugar",
         "Turning", "Stirring", "Turning", "Serving"]


def values(cup):
    return (cup.slide, cup.fill, cup.pearls, cup.lid)


def test_cup_follows_the_steps_to_a_finished_drink():
    cup = CupAnimation()
    for name in STEPS:
        cup.on_step(name)
        for _ in range(40):
            cup.advance(0.1)
    assert values(cup) == (1.0, FILL, PEARLS, 1.0)
    assert cup.steps_done == TOTAL_STEPS


def test_cup_never_runs_backwards_even_when_steps_come_fast():
    cup = CupAnimation()
    previous = values(cup)
    for name in STEPS:
        cup.on_step(name)
        cup.advance(0.05)          # machine faster than the animations
        now = values(cup)
        assert all(n >= p for n, p in zip(now, previous)), name
        previous = now


def test_cup_targets_per_step():
    cup = CupAnimation()
    cup.on_step("Turning")
    assert cup.targets()[:4] == (1.0, 0.0, 0, 0.0)          # cup slides in
    cup.on_step("Pouring tea")
    assert cup.targets()[1] == FILL
    cup.on_step("Turning")                                    # 2nd turn holds
    assert cup.targets()[2] == 0
    cup.on_step("Adding boba and sugar")
    assert cup.targets()[2] == PEARLS
    cup.on_step("Turning")
    cup.on_step("Stirring")
    assert cup.swirling
    cup.on_step("Turning")                                    # 4th turn: lid and straw
    assert cup.targets()[3] == 1.0 and not cup.swirling
    assert cup.label.startswith("Lid")


def test_step_labels_are_bilingual():
    cup = CupAnimation()
    cup.on_step("Turning")
    assert cup.label == "Starting your drink / はじめます"
    cup.on_step("Pouring tea")
    assert cup.label == "Pouring tea / 注いでいます"


def test_idle_cycle_lights_one_lantern_at_a_time():
    assert idle_lit(0.0) == 0
    assert idle_lit(IDLE_PERIOD + 0.1) == 1
    assert idle_lit(3 * IDLE_PERIOD + 0.1) == 3
    assert idle_lit(4 * IDLE_PERIOD + 0.1) == 0          # wraps around
    assert idle_glow(0.0) == 0.0                         # fades in
    assert idle_glow(IDLE_PERIOD / 2) == 1.0             # holds
    assert idle_glow(IDLE_PERIOD - 0.01) < 0.05          # fades out


def test_tap_hits_the_lantern_or_its_label():
    for i in range(4):
        x = column_centre(i)
        assert lantern_at(x, 70) == i                    # lantern body
        assert lantern_at(x + 50, label_y(i) + 8) == i   # edge of its label
    assert lantern_at(119, 70) == 0 and lantern_at(121, 70) == 1
    assert lantern_at(240, 260) is None                  # the counter is not a lantern
    assert lantern_at(240, 2) is None                    # above the wire


def test_heating_progress_is_clamped():
    assert heat_progress(30) == 0.0
    assert heat_progress(50) == 0.0
    assert heat_progress(70) == 0.5
    assert heat_progress(90) == 1.0
    assert heat_progress(120) == 1.0


def test_awake_when_sensor_says_so_or_touched_recently():
    assert awake_or_touched(True, None, 100.0)
    assert not awake_or_touched(False, None, 100.0)
    assert awake_or_touched(False, 100.0, 100.0 + TOUCH_AWAKE_S - 1)
    assert not awake_or_touched(False, 100.0, 100.0 + TOUCH_AWAKE_S + 1)


def test_menu_has_four_teas_with_colours():
    assert len(MENU) == 4
    for tea in MENU:
        assert tea.kanji and tea.name and tea.blurb
        assert tea.tea.startswith("#") and tea.glow.startswith("#")
