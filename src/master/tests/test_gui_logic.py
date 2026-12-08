"""Pure logic behind the night-market screen (no window is opened)."""
from gui.cup import FILL, TEA_FILL, TOTAL_STEPS, CupAnimation
from gui.lanterns import IDLE_PERIOD, column_centre, idle_glow, idle_lit, label_y, lantern_at
from gui.menu import MENU
from gui.screens import TOUCH_AWAKE_S, awake_or_touched

STEPS = ["Payment", "Dispensing cup", "Turning", "Pouring drink", "Adding milk",
         "Moving cup to stand", "Serving"]


def values(cup):
    return (cup.slide, cup.fill, cup.lid)


def test_cup_follows_the_steps_to_a_filled_cup():
    cup = CupAnimation()
    for name in STEPS:
        cup.on_step(name)
        for _ in range(40):
            cup.advance(0.1)
    assert values(cup) == (1.0, FILL, 0.0)
    assert cup.steps_done == TOTAL_STEPS
    cup.finish()
    assert values(cup) == (1.0, FILL, 1.0)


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
    cup.on_step("Payment")
    assert cup.targets() == (0.0, 0.0, 0.0) and cup.steps_done == 0
    cup.on_step("Dispensing cup")
    assert cup.targets() == (1.0, 0.0, 0.0)                   # cup slides in
    cup.on_step("Turning")
    assert cup.targets()[1] == 0.0
    cup.on_step("Pouring drink")
    assert cup.targets()[1] == TEA_FILL
    cup.on_step("Adding milk")
    assert cup.targets()[1] == FILL


def test_step_label_is_the_step_name():
    cup = CupAnimation()
    cup.on_step("Dispensing cup")
    assert cup.label == "Dispensing cup"
    cup.on_step("Payment")
    assert cup.label == "Dispensing cup"


def test_idle_cycle_lights_one_lantern_at_a_time():
    assert idle_lit(0.0) == 0
    assert idle_lit(IDLE_PERIOD + 0.1) == 1
    assert idle_lit(2 * IDLE_PERIOD + 0.1) == 2
    assert idle_lit(3 * IDLE_PERIOD + 0.1) == 0          # wraps around
    assert idle_glow(0.0) == 0.0                         # fades in
    assert idle_glow(IDLE_PERIOD / 2) == 1.0             # holds
    assert idle_glow(IDLE_PERIOD - 0.01) < 0.05          # fades out


def test_tap_hits_the_lantern_or_its_label():
    for i in range(3):
        x = column_centre(i)
        assert lantern_at(x, 70) == i                    # lantern body
        assert lantern_at(x + 70, label_y(i) + 8) == i   # edge of its label
    assert lantern_at(159, 70) == 0 and lantern_at(161, 70) == 1
    assert lantern_at(240, 260) is None                  # the counter is not a lantern
    assert lantern_at(240, 2) is None                    # above the wire


def test_awake_when_sensor_says_so_or_touched_recently():
    assert awake_or_touched(True, None, 100.0)
    assert not awake_or_touched(False, None, 100.0)
    assert awake_or_touched(False, 100.0, 100.0 + TOUCH_AWAKE_S - 1)
    assert not awake_or_touched(False, 100.0, 100.0 + TOUCH_AWAKE_S + 1)


def test_menu_has_one_tea_per_pump():
    from pins import MCP_PUMPS
    assert len(MENU) == len(MCP_PUMPS) == 3
    for tea in MENU:
        assert tea.icon in ("phin", "leaf", "bean")
        assert tea.name and tea.local and tea.blurb
        assert all(c.startswith("#") for c in (tea.tea, tea.glow, tea.silk))
