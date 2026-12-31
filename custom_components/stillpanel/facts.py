"""What the cards know of the home at one moment. Plain data: home.py fills it, cards.py draws it."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from .model import ACTORS


@dataclass(slots=True)
class Thing:
    """One entity."""

    id: str
    name: str
    state: str
    text: str
    """The state as a person reads it."""
    icon: str
    area: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def domain(self) -> str:
        """Return the part before the dot."""
        return self.id.split(".")[0]

    @property
    def known(self) -> bool:
        """Tell whether the entity is there and has a state."""
        return self.state not in ("unavailable", "unknown", "")

    @property
    def reachable(self) -> bool:
        """Tell whether it can be operated; many remote-controlled devices never report a state."""
        return self.state not in ("unavailable", "")

    @property
    def on(self) -> bool:
        """Tell whether it is drawn as on."""
        return self.domain in ACTORS and self.state == "on"

    @property
    def level(self) -> int:
        """Return the brightness of a lamp, 0 to 100."""
        if self.state != "on":
            return 0
        bright = self.attributes.get("brightness")
        return 100 if bright is None else max(1, round(bright / 2.55))

    @property
    def dims(self) -> bool:
        """Tell whether a lamp has levels."""
        modes = self.attributes.get("supported_color_modes")
        return bool(modes) and any(mode not in ("onoff", "unknown") for mode in modes)


@dataclass(slots=True)
class Event:
    """One event of a calendar."""

    start: datetime
    end: datetime
    all_day: bool
    title: str


@dataclass(slots=True)
class Item:
    """One line of a to-do list."""

    id: str
    text: str
    done: bool
    due: date | None = None
    note: str = ""


@dataclass(slots=True)
class Day:
    """The weather of a day."""

    day: date
    icon: str
    high: float | None
    low: float | None


@dataclass
class Facts:
    """Everything the cards of a page can ask for."""

    now: datetime
    clock24: bool = True
    sunday_first: bool = False
    things: dict[str, Thing] = field(default_factory=dict)
    rooms: dict[str, Room] = field(default_factory=dict)
    events: dict[str, list[Event] | None] = field(default_factory=dict)
    lists: dict[str, list[Item] | None] = field(default_factory=dict)
    weather: dict[str, list[Day] | None] = field(default_factory=dict)
    history: dict[tuple[str, str], list[tuple[float, float]] | None] = field(default_factory=dict)
    months: dict[tuple[str, str], list[Event] | None] = field(default_factory=dict)
    """Events of another month than the present one, by calendar and "2027-02"."""
    hours: dict[str, list[tuple[datetime, str, float | None]] | None] = field(default_factory=dict)
    """The next hours of the weather: time, picture, temperature."""
    changes: dict[str, list[tuple[datetime, str]] | None] = field(default_factory=dict)
    """What an entity was in the last 24 hours, the newest first."""
    off: set[str] = field(default_factory=set)
    """Calendars that this reader hides."""
    light: dict[str, Any] = field(default_factory=dict)
    """The settings of the reader's own light."""

    def time(self, at: datetime) -> str:
        """Return the time of day."""
        return f"{at:%H:%M}" if self.clock24 else f"{at.hour % 12 or 12}:{at:%M} {'AM' if at.hour < 12 else 'PM'}"


@dataclass(slots=True)
class Room:
    """An area of the home."""

    id: str
    name: str
    lights: list[str] = field(default_factory=list)
    temperature: str = ""
    things: list[str] = field(default_factory=list)
    """Everything there that people use or look at."""
