"""The reader's own front light: by hand, or off by day, on from sunset and weaker at night."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

USUAL: dict[str, Any] = {"mode": "leave", "level": 30, "evening": 30, "night": 5, "night_from": 23, "after_sunset": 0, "after_sunrise": 30, "touch": 30, "touched": True}
LIMITS = {"level": (0, 100), "evening": (0, 100), "night": (0, 100), "night_from": (18, 27), "after_sunset": (-90, 90), "after_sunrise": (0, 180), "touch": (0, 100)}
MODES = ("leave", "fixed", "sun")


def clean(raw: Any) -> dict[str, Any]:
    """Return settings with the usual value in place of what does not fit."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(USUAL)
    if raw.get("mode") in MODES:
        out["mode"] = raw["mode"]
    for key, (low, high) in LIMITS.items():
        if type(raw.get(key)) in ((int, float) if key == "night_from" else (int,)) and low <= raw[key] <= high:
            out[key] = raw[key]
    if type(raw.get("touched")) is bool:
        out["touched"] = raw["touched"]
    return out


def sun(hass: HomeAssistant, event: str, now: datetime, day: int, usual: int) -> datetime:
    """Return sunrise or sunset of a day; far in the north there may be none."""
    begin = dt_util.start_of_local_day(now + timedelta(days=day))
    at = get_astral_event_date(hass, event, begin.date())
    return dt_util.as_local(at) if at else begin + timedelta(hours=usual)


def phase(hass: HomeAssistant, settings: dict[str, Any], now: datetime | None = None) -> tuple[str, datetime]:
    """Return "day", "evening" or "night", and until when it lasts."""
    now = now or dt_util.now()
    for day in (-1, 0):
        on = sun(hass, "sunset", now, day, 18) + timedelta(minutes=settings["after_sunset"])
        off = sun(hass, "sunrise", now, day + 1, 7) + timedelta(minutes=settings["after_sunrise"])
        if on <= now < off:
            night = min(off, max(on, dt_util.start_of_local_day(now + timedelta(days=day)) + timedelta(hours=settings["night_from"])))
            return ("evening", night) if now < night else ("night", off)
    return "day", on


def levels(hass: HomeAssistant, settings: dict[str, Any], now: datetime | None = None) -> tuple[int, int]:
    """Return the brightness now and for a minute after a touch; -1 leaves the light to the reader."""
    if settings["mode"] == "leave":
        return -1, -1
    if settings["mode"] == "fixed":
        return settings["level"], settings["level"]
    part = phase(hass, settings, now)[0]
    if part == "day":
        return 0, 0
    level = settings["evening" if part == "evening" else "night"]
    return level, max(level, settings["touch"]) if settings["touched"] else level
