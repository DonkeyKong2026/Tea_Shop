from control.drink_sequence import DrinkSequence, build_default_steps
from control.payment import CardTap
from hardware.sim import RecordingSink
from interfaces import Drink
from main import build_sim


def test_sim_machine_full_drink_without_gui():
    sink = RecordingSink()
    machine = build_sim(sink, delay_s=0)
    card = CardTap(0.05, 1, 60.0)
    steps = build_default_steps(card, machine.screw, machine.turntable, machine.pumps,
                                machine.milk, machine.arm, sink, drink_count=len(machine.pumps))
    card.paid.set()
    steps = steps[1:]   # skip the wait for a card tap
    assert DrinkSequence(steps, sink).run(Drink(2, "Drink 3")) is True
    assert machine.turntable.turns == 1
    assert [pump.moves for pump in machine.pumps] == [0, 0, 1]
    assert machine.milk.moves == 1 and machine.arm.moves == 1
    machine.safe_stop()


def test_signal_handlers_route_to_quit():
    import signal
    from main import install_signal_handlers
    quits = []
    old = signal.getsignal(signal.SIGTERM)
    try:
        install_signal_handlers(lambda: quits.append(1))
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        assert quits == [1]
    finally:
        signal.signal(signal.SIGTERM, old)


def test_sim_safe_stop_keeps_going_when_one_action_fails():
    from main import run_all
    calls = []

    def boom():
        raise OSError("I2C gone")

    run_all([lambda: calls.append("pour"), boom, lambda: calls.append("stepper")])
    assert calls == ["pour", "stepper"]
