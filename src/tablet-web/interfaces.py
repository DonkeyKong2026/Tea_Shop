"""Shared data types and the small interfaces every part of the machine uses.

The controller only knows these interfaces, never a specific device, so a real
part, a placeholder, or a simulated part can be swapped in freely.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


@dataclass(frozen=True)
class Drink:
    index: int
    name: str


class Band(Enum):
    RED = "red"        # below 50 F
    YELLOW = "yellow"  # 50 F to below 90 F
    GREEN = "green"    # 90 F and up: ready to serve


@dataclass(frozen=True)
class TemperatureReading:
    temp_f: float
    band: Band
    minutes_left: int | None   # None means "heating..." with no estimate
    heater_on: bool

    @property
    def orders_open(self) -> bool:
        return self.band is Band.GREEN


class Switch(Protocol):
    def on(self) -> None: ...
    def off(self) -> None: ...


class StatusLight(Protocol):
    def show(self, band: Band) -> None: ...


class TemperatureSensor(Protocol):
    def read_f(self) -> float: ...


class PresenceSensor(Protocol):
    def is_close(self) -> bool: ...   # one raw reading


class Rotator(Protocol):
    def rotate_quarter(self) -> bool: ...   # True when the turn is finished


class Mover(Protocol):
    def move(self) -> bool: ...   # True when the movement is finished


class Step(Protocol):
    name: str

    def run(self, drink: Drink) -> bool: ...   # True when the step is finished


class EventSink(Protocol):
    def presence_changed(self, awake: bool) -> None: ...
    def temperature_changed(self, reading: TemperatureReading) -> None: ...
    def step_started(self, name: str) -> None: ...
    def drink_ready(self) -> None: ...
    def drink_failed(self, message: str) -> None: ...   # the drink was stopped
    def error(self, message: str) -> None: ...          # machine fault (e.g. temperature sensor)
