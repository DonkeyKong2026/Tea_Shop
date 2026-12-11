"""Pure logic behind the street scene (no window is opened)."""
from gui.cup import FILL, TEA_FILL, CupAnimation
from gui.lanterns import IDLE_PERIOD, column_centre, idle_glow, idle_lit, label_y, lantern_at
from gui.menu import MENU
from gui.screens import TOUCH_AWAKE_S, awake_or_touched
from interfaces import StepEvent, StepKind

KINDS = [StepKind.PAYMENT, StepKind.POUR, StepKind.TURN, StepKind.ADD_BOBA,
         StepKind.MOVE_TO_STAND, StepKind.SERVE]
NUMBERS = [0, 1, 2, 3, 4, 5, 0]
STEPS = [StepEvent(kind, kind.value, number, 5) for kind, number in zip(KINDS, NUMBERS)]
EVENT = dict(zip(KINDS, STEPS))


def values(cup):
    return (cup.slide, cup.fill, cup.lid)


def test_cup_follows_the_steps_to_a_filled_cup():
    cup = CupAnimation()
    for event in STEPS:
        cup.on_step(event)
        for _ in range(40):
            cup.advance(0.1)
    assert values(cup) == (1.0, FILL, 0.0)
    assert cup.steps_done == cup.total_steps == 5
    cup.finish()
    assert values(cup) == (1.0, FILL, 1.0)


def test_cup_never_runs_backwards_even_when_steps_come_fast():
    cup = CupAnimation()
    previous = values(cup)
    for event in STEPS:
        cup.on_step(event)
        cup.advance(0.05)
        now = values(cup)
        assert all(n >= p for n, p in zip(now, previous)), event
        previous = now


def test_cup_targets_per_step():
    cup = CupAnimation()
    cup.on_step(EVENT[StepKind.PAYMENT])
    assert cup.targets() == (0.0, 0.0, 0.0) and cup.steps_done == 0
    cup.on_step(EVENT[StepKind.POUR])
    assert cup.targets() == (1.0, FILL, 0.0)            # the cup slides in, then the drink pours
    cup.on_step(EVENT[StepKind.TURN])
    assert cup.targets()[1] == FILL and cup.boba == 0.0
    cup.on_step(EVENT[StepKind.ADD_BOBA])
    assert cup.boba_added and cup.targets()[1] == FILL


def test_pour_waits_for_the_cup_and_boba_drops_in():
    cup = CupAnimation()
    cup.on_step(EVENT[StepKind.POUR])
    cup.advance(0.3)
    assert 0 < cup.slide < 1 and cup.fill == 0.0       # no pouring onto the counter
    for _ in range(40):
        cup.advance(0.1)
    assert cup.fill == FILL and cup.boba == 0.0
    cup.on_step(EVENT[StepKind.ADD_BOBA])
    for _ in range(20):
        cup.advance(0.1)
    assert cup.boba == 1.0


def test_label_comes_from_the_event_and_renaming_a_step_keeps_the_animation():
    cup = CupAnimation()
    cup.on_step(StepEvent(StepKind.POUR, "Brewing", 1, 5))
    assert cup.label == "Brewing" and cup.targets() == (1.0, FILL, 0.0)
    cup.on_step(EVENT[StepKind.PAYMENT])
    assert cup.label == "Brewing"


def test_idle_cycle_lights_one_lantern_at_a_time():
    assert idle_lit(0.0, 3) == 0
    assert idle_lit(IDLE_PERIOD + 0.1, 3) == 1
    assert idle_lit(2 * IDLE_PERIOD + 0.1, 3) == 2
    assert idle_lit(3 * IDLE_PERIOD + 0.1, 3) == 0
    assert idle_glow(0.0) == 0.0                         # fades in
    assert idle_glow(IDLE_PERIOD / 2) == 1.0             # holds
    assert idle_glow(IDLE_PERIOD - 0.01) < 0.05          # fades out


def test_tap_hits_the_lantern_or_its_label():
    for i in range(3):
        x = column_centre(i, 3)
        assert lantern_at(x, 70, 3) == i
        assert lantern_at(x + 70, label_y(i, 3) + 8, 3) == i
    assert lantern_at(159, 70, 3) == 0 and lantern_at(161, 70, 3) == 1
    assert lantern_at(240, 260, 3) is None
    assert lantern_at(240, 2, 3) is None


def test_lantern_layout_follows_the_number_of_drinks():
    assert lantern_at(119, 70, 4) == 0 and lantern_at(121, 70, 4) == 1
    assert lantern_at(479, 70, 4) == 3
    assert column_centre(0, 4) == 60


def test_awake_when_sensor_says_so_or_touched_recently():
    assert awake_or_touched(True, None, 100.0)
    assert not awake_or_touched(False, None, 100.0)
    assert awake_or_touched(False, 100.0, 100.0 + TOUCH_AWAKE_S - 1)
    assert not awake_or_touched(False, 100.0, 100.0 + TOUCH_AWAKE_S + 1)


def test_menu_teas_are_complete():
    for tea in MENU:
        assert tea.icon in ("phin", "leaf", "bean")
        assert tea.name and tea.local and tea.blurb
        assert all(c.startswith("#") for c in (tea.tea, tea.glow, tea.silk))
