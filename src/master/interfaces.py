"""Shared data types and the small interfaces every part of the machine uses.

The controller only knows these interfaces, never a specific device, so a real
part, a placeholder, or a simulated part can be swapped in freely.
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Drink:
    index: int
    name: str


class Switch(Protocol):
    def on(self) -> None: ...
    def off(self) -> None: ...


class RangeSensor(Protocol):
    def distance_m(self) -> float | None: ...   # one reading; None if no echo


class Rotator(Protocol):
    def rotate_quarter(self) -> bool: ...   # True when the turn is finished


class Mover(Protocol):
    def move(self) -> bool: ...   # True when the movement is finished


class Step(Protocol):
    name: str

    def run(self, drink: Drink) -> bool: ...   # True when the step is finished


class EventSink(Protocol):
    def presence_changed(self, awake: bool) -> None: ...
    def step_started(self, name: str) -> None: ...
    def drink_ready(self) -> None: ...
    def drink_cancelled(self) -> None: ...               # payment cancelled or timed out
    def drink_failed(self, message: str) -> None: ...   # the drink was stopped
