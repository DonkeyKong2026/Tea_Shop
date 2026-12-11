"""Shared data types and the small interfaces every part of the machine uses.

The controller only knows these interfaces, never a specific device, so a real
part, a placeholder or a simulated part can be swapped in freely. This module
imports nothing else from the project, which lets every layer depend on it.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


@dataclass(frozen=True)
class Drink:
    """One order: which drink (0-based, in menu order) and its name."""

    index: int
    name: str


class Band(Enum):
    """Tea temperature band, shown on the tablet."""

    RED = "red"        # below COLD_F
    YELLOW = "yellow"  # COLD_F to below SERVE_F
    GREEN = "green"    # SERVE_F and up: ready to serve


@dataclass(frozen=True)
class TemperatureReading:
    temp_f: float
    band: Band
    minutes_left: int | None   # None means "heating..." with no estimate yet
    heater_on: bool


class StepKind(Enum):
    """What a step of the drink sequence does. The touchscreen reacts to these, never to label text."""

    PAYMENT = "payment"
    ADD_BOBA = "add_boba"
    TURN = "turn"
    POUR = "pour"
    MOVE_TO_STAND = "move_to_stand"
    SERVE = "serve"


NOT_PROGRESS_STEPS = frozenset({StepKind.PAYMENT, StepKind.SERVE})


@dataclass(frozen=True)
class StepEvent:
    """A step has started.

    `number` and `total` count only the progress steps (everything except PAYMENT
    and SERVE), so the screen can show how far along the drink is. `number` is 0
    for steps that aren't progress steps.
    """

    kind: StepKind
    label: str
    number: int
    total: int


class PaymentCancelled(Exception):
    """The customer cancelled, or no card was tapped in time."""


class Switch(Protocol):
    def on(self) -> None: ...
    def off(self) -> None: ...


class TemperatureSensor(Protocol):
    def read_f(self) -> float:
        """One reading in degrees Fahrenheit."""


class RangeSensor(Protocol):
    def distance_m(self) -> float | None:
        """One reading in metres; None if no echo came back."""


class Rotator(Protocol):
    def rotate_quarter(self) -> bool:
        """Turn 90 degrees; True when the turn is finished."""


class Mover(Protocol):
    def move(self) -> bool:
        """Do the part's whole movement; True when it is finished."""


class CardReader(Protocol):
    def arm(self) -> None:
        """Start waiting for a new card tap."""

    def update(self, distance_m: float | None) -> None:
        """Feed one range reading; counts towards a tap only while armed."""

    def cancel(self) -> None:
        """Give up on the payment that is waiting."""

    def wait_for_tap(self) -> bool:
        """Block until a card is tapped. Raises PaymentCancelled on cancel or timeout."""


class Step(Protocol):
    kind: StepKind
    label: str

    def run(self, drink: Drink) -> bool:
        """Do the step for this drink; True when it is finished."""


class EventSink(Protocol):
    def presence_changed(self, awake: bool) -> None: ...
    def step_started(self, event: StepEvent) -> None: ...
    def drink_ready(self) -> None: ...
    def drink_cancelled(self) -> None:
        """Payment was cancelled or timed out; nothing was made."""

    def drink_failed(self, message: str) -> None:
        """The drink was stopped by a fault."""

    def temperature_changed(self, reading: TemperatureReading) -> None:
        """A new tea temperature reading (about once a second)."""
