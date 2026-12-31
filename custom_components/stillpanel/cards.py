"""Draws every kind of card. A card gets a part of the picture and must stay inside, whatever its size.

A thing a finger can touch is at least about 8.5 mm high. Sizes of text are millimetres too.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import math
from typing import Any

from .draw import DARK, GREY, INK, PAPER, SOFT, Canvas
from .facts import Event, Facts, Item, Thing
from .model import ACTORS, CHOOSE, KINDS, RUNS

Card = dict[str, Any]
FINGER = 8.6
"""Height of the smallest button, mm."""
HEAD = 5.4
STEPS_H = 13.3
"""A lamp with its name and brightness buttons inside a room, mm."""
SMALL_STEP = 6.9
"""From one brightness button to the next there. They are narrow, but the neighbour is only a little brighter."""
WARNS = {"open": "Open", "unlocked": "Unlocked", "opening": "Opening", "unlocking": "Unlocking", "jammed": "Jammed"}


@dataclass
class View:
    """What a person at the reader has turned to: pages inside of cards."""

    pages: dict[str, int] = field(default_factory=dict)
    days: dict[str, str] = field(default_factory=dict)
    """The chosen day of a calendar, by card."""
    vars: dict[str, Any] = field(default_factory=dict)
    """The variables of a page with code that were changed."""
    once: dict[str, Any] = field(default_factory=dict)
    """What such a page wants to keep until it is left."""
    back: bool = False
    """This is a page with a way back."""
    title: str = ""
    names: dict[str, tuple[str, str]] = field(default_factory=dict)
    """Name and icon of every page, by its id."""


def _label(card: Card, thing: Thing | None, usual: str = "") -> str:
    return card["options"].get("name") or (thing.name if thing else "") or usual


def _head(c: Canvas, card: Card, thing: Thing, right: str = "", icon: str = "") -> None:
    """The first line of a card: icon, name and state."""
    left = 0.0
    if c.w > 24:
        c.icon(card["options"].get("icon") or icon or thing.icon, 0, (HEAD - 4.8) / 2, 4.8)
        left = 6.4
    taken = min(c.w * 0.45, c.width(right, 3.5, False)) if right else 0
    c.text(left, 0, c.w - left - taken - 1, HEAD, _label(card, thing), 3.7, bold=True)
    c.text(c.w - taken, 0, taken + 0.2, HEAD, right, 3.5, align="r")


def _row(c: Canvas, y: float, h: float, buttons: list[dict[str, Any]], gap: float = 1.4) -> None:
    """Buttons of one width beside each other."""
    wide = (c.w - gap * (len(buttons) - 1)) / len(buttons)
    for i, button in enumerate(buttons):
        action = button.pop("action", ())
        c.button(i * (wide + gap), y, wide, h, *action, **button)


def _next(c: Canvas, card: Card, page: int, pages: int, right: float = 0) -> float:
    """The button that turns the pages inside a card. Returns the width it took."""
    if pages < 2:
        return 0
    text = f"{page + 1}/{pages}"
    c.button(c.w - right - 16, 0, 16, FINGER, "turn", card["id"], (page + 1) % pages, text=text, icon="next", size=3.4, pic=4, after=True)
    return 17.2


def _can(thing: Thing, need: int) -> bool:
    """Tell whether a device takes a command; its supported_features say so."""
    can = thing.attributes.get("supported_features")
    return thing.reachable and (not isinstance(can, int) or can & need == need)


def _day_name(day: date, today: date) -> str:
    ahead = (day - today).days
    return "Today" if ahead == 0 else f"{day:%a}" if 0 < ahead < 7 else f"{day:%b} {day.day}"


# ---- time


def clock(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The time: digits, digits with the date, or hands."""
    now, look = facts.now, card["options"].get("look")
    if look == "analog":
        r = min(c.w, c.h) / 2
        x, y = c.w / 2, c.h / 2
        c.box(x - r, y - r, 2 * r, 2 * r, r, line=max(0.4, r * 0.05), fill=None)
        for i in range(12):
            c.ray(x, y, r * (0.72 if i % 3 == 0 else 0.8), r * 0.86, i * 30, r * (0.07 if i % 3 == 0 else 0.035))
        c.ray(x, y, 0, r * 0.45, (now.hour % 12) * 30 + now.minute / 2, r * 0.1)
        c.ray(x, y, 0, r * 0.7, now.minute * 6, r * 0.07)
        return
    text, half = facts.time(now), ""
    if not facts.clock24:
        text, half = text.split()
    dated = look == "date" and c.h > 13
    under = min(4.4, c.w / 11.4) * 1.3 if dated else 0
    small = 0.28 if half else 0
    size = min((c.h - under) * 1.12, c.w / (c.width(text, 10) / 10 + (small * 1.9 if half else 0)) * 0.98)
    high = size * 0.78
    top = (c.h - high - under) / 2
    long = c.text(0, top, c.w, high, text, size, bold=True)
    if half:
        c.text(long + size * 0.08, top + high * 0.3, c.w - long, high * 0.7, half, size * small, bold=True)
    if dated:
        c.text(0, top + high, c.w, under, f"{now:%A, %B} {now.day}" if c.w > 46 else f"{now:%a, %b} {now.day}", under / 1.3)


def date_card(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The day of the month with its weekday."""
    now = facts.now
    if c.h < 16:
        size = min(9, c.h * 0.8)
        long = c.text(0, 0, c.w, c.h, now.day, size, bold=True)
        c.text(long + 1.5, 0, c.w - long - 1.5, c.h, f"{now:%A}" if c.w > 32 else f"{now:%a}", 3.7, bold=True)
        return
    month = c.h > 24
    size = min((c.h - (10 if month else 5)) * 1.1, c.w * 0.62)
    rows = [(f"{now:%A}", min(3.7, c.w / 5.6), 5.0), (str(now.day), size, size * 0.82)]
    if month:
        rows.append((f"{now:%B}", min(3.6, c.w / 5.2), 5.0))
    y = (c.h - sum(row[2] for row in rows)) / 2
    for text, big, high in rows:
        c.text(0, y, c.w, high, text, big, bold=big != rows[-1][1] or not month, align="c")
        y += high


def _month(c: Canvas, facts: Facts, events: list[Event]) -> None:
    today = facts.now.date()
    first = today.replace(day=1)
    before = (first.weekday() + facts.sunday_first) % 7
    start = first - timedelta(days=before)
    weeks = 6 if (before + ((first + timedelta(days=32)).replace(day=1) - first).days) > 35 else 5
    c.text(0, 0, c.w, 7, f"{today:%B}", 4.4, bold=True)
    wide, high = c.w / 7, (c.h - 12) / weeks
    busy = {day for event in events for day in _days(event)}
    for i in range(7):
        c.text(i * wide, 7, wide, 5, f"{start + timedelta(days=i):%a}"[:2], 3, align="c")
    for i in range(7 * weeks):
        day = start + timedelta(days=i)
        x, y = (i % 7) * wide, 12 + (i // 7) * high
        now = day == today
        if now:
            c.box(x + 0.3, y + 0.2, wide - 0.6, high - 0.4, 1.4, fill=INK)
        size = min(4, high * 0.55)
        c.text(x, y, wide, high, day.day, size, bold=now, align="c", color=PAPER if now else INK if day.month == today.month else GREY)
        if day in busy:
            c.box(x + wide / 2 - 0.6, y + high - min(1.6, high * 0.2) - 0.4, 1.2, 1.2, 0.6, fill=PAPER if now else INK)


def _days(event: Event) -> list[date]:
    last = event.end - timedelta(seconds=1) if event.end > event.start else event.start
    return [event.start.date() + timedelta(days=i) for i in range(min(62, (last.date() - event.start.date()).days + 1))]


def agenda(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The next events of the chosen calendars, or the month."""
    known = [facts.events.get(entity) for entity in card["entities"] if entity not in facts.off]
    events = sorted((event for one in known if one for event in one), key=lambda e: (e.start, e.title))
    if card["options"].get("look") == "month" and c.w >= 44 and c.h >= 38:
        _month(c, facts, events)
        return
    coming = [event for event in events if event.end > facts.now or event.end == event.start >= facts.now]
    seen: set[tuple[Any, ...]] = set()
    coming = [e for e in coming if (key := (e.start, e.end, e.title)) not in seen and not seen.add(key)]
    title = c.h > 20
    row = 6.6 if c.h >= 13 else max(4.2, c.h / 2)  # a low card still shows two events
    room = max(1, int((c.h + 0.01 - (6.5 if title else 0)) / row))
    pages = max(1, math.ceil(len(coming) / room))
    if pages > 1 and title:
        room = max(1, int((c.h - FINGER - 0.6) / row))
        pages = math.ceil(len(coming) / room)
    page = max(0, min(view.pages.get(card["id"], 0), pages - 1))
    top = 0.0
    if card["options"].get("goto") and not title:  # a low card leads on instead of turning
        page, taken = 0, 6.0
        c.icon("next", c.w - 5, (c.h - 5) / 2, 5)
    else:
        taken = _next(c, card, page, pages)
    wide_row = c.w if title else c.w - taken
    if title:
        top = FINGER + 0.6 if pages > 1 else 6.5
        thing = facts.things.get(card["entities"][0]) if len(card["entities"]) == 1 else None
        c.text(0, 0, c.w - taken - 1, top, _label(card, thing, "Calendar"), 3.9, bold=True)
    if not coming:
        c.text(0, top, c.w, row, "Not available" if any(one is None for one in known) else "Nothing planned", 3.6, color=DARK)
        return
    today, wide = facts.now.date(), c.w > 50
    rows = []
    for event in coming[page * room : (page + 1) * room]:
        begun = event.start.date() <= today
        name = _day_name(max(event.start.date(), today), today)
        hour = "" if event.all_day else facts.time(event.start) if event.start.date() >= today else "Now"
        when = (hour or "Today") if begun else f"{name} {hour}".strip() if wide else name
        rows.append((when, event.title))
    first = max((20 if facts.clock24 else 26) if wide else 12, *(c.width(when, 3.5) + 1.5 for when, _ in rows))
    for i, (when, name) in enumerate(rows):
        c.text(0, top + i * row, first - 1, row, when, 3.5, bold=True)
        c.text(first, top + i * row, wide_row - first, row, name, 3.6)


def _degrees(value: Any) -> str:
    try:
        return f"{round(float(value))}°"
    except (TypeError, ValueError):
        return "–"


SKIES = {"clear-night": "Clear", "partlycloudy": "Partly cloudy", "snowy-rainy": "Sleet", "lightning-rainy": "Thunderstorm", "windy-variant": "Windy", "exceptional": "Severe weather"}


def weather(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The weather now, or with the next days."""
    thing = facts.things[card["entities"][0]]
    days = facts.weather.get(thing.id)
    list_days = card["options"].get("look") == "days" and c.h >= 20 and c.w >= 34
    high = 9 if list_days else c.h
    pic = min(8 if list_days else 13, high * 0.75, c.w * 0.36)
    size = min(6 if list_days else 9, high * 0.55)
    degrees, sky = _degrees(thing.attributes.get("temperature")), SKIES.get(thing.state, thing.state.replace("-", " ").capitalize())
    words = c.w > 38
    x = 0.0 if words or list_days else max(0, (c.w - pic - 2 - c.width(degrees, size)) / 2)
    c.icon(thing.icon, x, (high - pic) / 2, pic)
    x += pic + 2
    if words and not list_days and c.h >= 12:
        block = size + 4.6
        top = (c.h - block) / 2
        c.text(x, top, c.w - x, size, degrees, size, bold=True)
        c.text(x, top + size + 0.3, c.w - x, 4.3, sky, 3.4)
    else:
        long = c.text(x, 0, c.w - x, high, degrees, size, bold=True)
        if words:
            c.text(x + long + 2, 0, c.w - x - long - 2, high, sky, 3.4)
    if not list_days:
        return
    days = [day for day in days or () if day.day >= facts.now.date()]
    if not days:
        c.text(0, high, c.w, 6, "No forecast", 3.4, color=DARK)
        return
    count = min(len(days), 7, int(c.w / 10.5))
    wide, rest = c.w / count, c.h - high
    pictures, low = rest >= 14.5, rest >= 19
    pic = min(6.5, wide * 0.6)
    block = 4.6 + (pic + 0.8 if pictures else 0) + 4.6 + (4.4 if low else 0)
    top = high + max(0, (rest - block) / 2)
    for i, day in enumerate(days[:count]):
        y = top
        c.text(i * wide, y, wide, 4.6, f"{day.day:%a}", 3.3, bold=True, align="c")
        y += 4.6
        if pictures:
            c.icon(day.icon, i * wide + (wide - pic) / 2, y + 0.2, pic)
            y += pic + 0.8
        c.text(i * wide, y, wide, 4.6, _degrees(day.high), 3.4, bold=low, align="c")
        if low:
            c.text(i * wide, y + 4.6, wide, 4.4, _degrees(day.low), 3.2, align="c", color=DARK)


# ---- home


def level_steps(count: int) -> list[int]:
    """Return the levels of a row of buttons, off first."""
    return [round(i * 100 / (count - 1)) for i in range(count)]


def nearest(level: int, count: int) -> int:
    """Return how many buttons are black for a level; a lamp that is on has at least one."""
    return max(1, round(level / 100 * (count - 1))) if level else 0


def levels(c: Canvas, y: float, h: float, thing: Thing, pitch: float = 9.4, most: int = 11) -> None:
    """The row of brightness buttons of a lamp. pitch: the least from one button to the next."""
    count = max(3, min(most, int((c.w + 1.2) / pitch)))
    lit = nearest(thing.level, count)
    _row(c, y, h, [{"action": ("level", thing.id, value), "icon": "" if i else "off", "pic": 5, "on": lit >= i if i else not lit} for i, value in enumerate(level_steps(count))], 1.2)


MODES = (("off", 0), ("dim", 30), ("bright", 100))


def _mode(level: int) -> int:
    return 0 if not level else 1 if level < 60 else 2


def light(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A lamp: levels, three modes, or one button."""
    thing = facts.things[card["entities"][0]]
    high = min(14, c.h - HEAD - 0.6)
    top = HEAD + 0.6 + (c.h - HEAD - 0.6 - high) / 2
    _head(c, card, thing, thing.text)
    c.touch(0, -1.4, c.w, HEAD + 1.4, "open", thing.id, press=False)
    if not thing.reachable:
        return
    if not thing.dims:
        _row(c, top, high, [{"action": ("level", thing.id, 0), "text": "Off", "on": not thing.level}, {"action": ("level", thing.id, 100), "text": "On", "on": bool(thing.level)}])
    elif card["options"].get("look") == "modes":
        now = _mode(thing.level)
        _row(c, top, high, [{"action": ("level", thing.id, value), "icon": icon, "on": now == i} for i, (icon, value) in enumerate(MODES)])
    else:
        levels(c, top, high, thing)


def light_is_tile(w: float, h: float, card: Card) -> bool:
    """Tell whether a lamp card is one button: chosen, or too small for more."""
    return card["options"].get("look") == "tile" or h < HEAD + 0.6 + FINGER or w < 26


def _face(c: Canvas, card: Card, icon: str, name: str, state: str, *action: Any, on: bool = False, press: bool = True) -> None:
    """A whole card as one button."""
    if c.h >= 20 or c.w < 21 and c.h >= 17:
        c.box(0, 0, c.w, c.h, 2, line=0.35, fill=INK if on else PAPER)
        color = PAPER if on else INK
        pic = min(9, c.h * 0.36)
        size = min(3.7, max(2.6, c.w / 5.4))
        block = pic + 1 + 4.6 + (4 if state else 0)
        y = (c.h - block) / 2
        c.icon(icon, (c.w - pic) / 2, y, pic, color)
        c.text(0.8, y + pic + 1, c.w - 1.6, 4.6, name, size, bold=True, align="c", color=color)
        c.text(0.8, y + pic + 5.6, c.w - 1.6, 4, state, 3.2, align="c", color=color)
    else:
        c.box(0, 0, c.w, c.h, 2, line=0.35, fill=INK if on else PAPER)
        color = PAPER if on else INK
        x = 1.8 if c.w >= 21 else 1
        if c.w >= 21:
            pic = min(6.5, c.h * 0.55)
            c.icon(icon, x, (c.h - pic) / 2, pic, color)
            x += pic + 1.5
        two = state and c.h >= 9
        c.text(x, c.h / 2 - (4.6 if two else 2.5), c.w - x - 0.8, 5, name, 3.6, bold=True, color=color)
        if two:
            c.text(x, c.h / 2 + 0.2, c.w - x - 0.8, 4.4, state, 3.2, color=color)
    if action:
        c.touch(0, 0, c.w, c.h, *action, r=2, press=press)


def tile(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """Any device: name and state."""
    thing = facts.things[card["entities"][0]]
    tap = "none" if card["options"].get("goto") else card["options"].get("tap", "switch")
    action: tuple[Any, ...] = ()
    if thing.reachable and tap == "open" and thing.domain in ("light", "climate", "cover", "media_player", "vacuum"):
        action = ("open", thing.id)
    elif thing.reachable and tap == "switch" and thing.domain in ACTORS:
        action = ("switch", thing.id)
    elif thing.reachable and tap == "switch" and thing.domain in CHOOSE:
        action = ("next", thing.id)
    elif thing.reachable and tap == "switch" and thing.domain == "lock":
        action = ("lock", thing.id)
    elif thing.reachable and tap != "none" and thing.domain in ("climate", "cover", "media_player", "vacuum"):
        action = ("open", thing.id)
    _face(c, card, card["options"].get("icon") or thing.icon, _label(card, thing), thing.text, *action, on=thing.on)


def room_parts(card: Card, facts: Facts) -> tuple[list[str], str]:
    """Return the lamps and the thermometer of a room card: the chosen ones, else those of its area."""
    area = facts.rooms.get(card["options"].get("area", ""))
    lamps = [one for one in card["entities"] if not one.startswith("sensor.")]
    warm = next((one for one in card["entities"] if one.startswith("sensor.")), "")
    return lamps or (area.lights if area else []), warm or (area.temperature if area else "")


def room(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """All lamps of a room, or the chosen ones, with its temperature."""
    area = facts.rooms.get(card["options"].get("area", ""))
    if area is None and not card["entities"]:
        c.text(0, 0, c.w, c.h, "This room is gone", 3.6, bold=True)
        return
    ids, warmth = room_parts(card, facts)
    lamps = [facts.things[one] for one in ids if one in facts.things and facts.things[one].reachable]
    warm = facts.things.get(warmth)
    dims = any(lamp.dims for lamp in lamps)
    modes = [(i, *mode) for i, mode in enumerate(MODES) if dims or i != 1 or card["options"].get("run_dim")]
    buttons = bool(lamps) or any(card["options"].get(key) for key in RUNS)
    now = _mode(max((lamp.level for lamp in lamps), default=0))
    if card["options"].get("look") == "modes":
        _row(c, 0, c.h, [{"action": ("room", card["id"], value), "icon": icon, "on": now == i, "pic": 7} for i, icon, value in modes])
        return
    stepped = card["options"].get("look") == "levels" and lamps
    alone = stepped and len(lamps) == 1 and lamps[0].dims
    across = 2 if c.w >= 60 and len(lamps) > 1 else 1
    down = math.ceil(len(lamps) / across)
    stepped = stepped and not alone and c.h + 0.1 >= FINGER + down * STEPS_H
    listed = c.h >= 28 and lamps and not alone and not stepped
    high = 14.5 if listed else max(FINGER, min(14.5, c.h - down * STEPS_H)) if stepped else c.h
    wide = min(17, max(8, (c.w - 26) / 3 - 1.3))
    left = c.w - 3 * (wide + 1.3) if buttons else c.w
    wide = (c.w - left) / len(modes) - 1.3
    name, under = card["options"].get("name") or (area.name if area else "Room"), warm.text if warm else "" if buttons else "No lamps here"
    if alone and not warm:
        under = lamps[0].text
    begin = 0.0
    if (icon := card["options"].get("icon")) and c.w >= 60:
        c.icon(icon, 0, high / 2 - 3, 6)
        begin = 7.6
    goes = ("goto", card["options"]["goto"]) if card["options"].get("goto") else ("enter", area.id) if area else ()
    words, big = left - begin - 1, 3.6 if c.w < 62 or begin else 4.2
    if goes:
        big = min(big, next((size for size in (big, 3.4, 3.2) if words - 3.8 >= c.width(name, size)), big))
        need = min(22, c.width(name, big))
        if arrow := next((size for size in (4.4, 3.4) if words - size - 0.4 >= need), 0):
            c.icon("next", left - arrow - 0.6, high / 2 - arrow / 2, arrow)
            words -= arrow + 0.4
        c.touch(0, 0, left - 1, high, *goes, r=2, press=False)
    c.text(begin, high / 2 - (5 if under else 2.5), words, 5, name, big, bold=True)
    c.text(begin, high / 2 + 0.4, words, 4.4, under, 3.4)
    tall = min(14, max(FINGER, high - 0.6))
    if alone:
        if not goes:
            c.touch(0, 0, left - 1, high, "open", lamps[0].id, press=False)
        levels(c.part(left + 1.3, (high - tall) / 2, c.w - left - 1.3, tall), 0, tall, lamps[0], SMALL_STEP, 6)
    elif buttons:
        for n, (i, icon, value) in enumerate(modes):
            c.button(left + 1.3 + n * (wide + 1.3), (high - tall) / 2, wide, tall, "room", card["id"], value, icon=icon, on=now == i)
    if stepped:
        c.box(0, high + 0.5, c.w, 0.15, fill=GREY)
        _stepped(c.part(0, high + 1, c.w, c.h - high - 1), lamps, across)
    if not listed:
        return
    row, gap = 9.0, 1.0
    fit = max(1, int((c.h - high - 0.8 + gap) / (row + gap)))
    pages = math.ceil(len(lamps) / fit)
    if pages > 1 and fit > 1:
        fit -= 1
        pages = math.ceil(len(lamps) / fit)
    page = max(0, min(view.pages.get(card["id"], 0), pages - 1))
    y = high + 0.8
    beside = pages > 1 and y + fit * (row + gap) + FINGER > c.h + 0.1  # no line is left for the button
    wide = c.w - 17.2 if beside else c.w
    if beside:
        c.button(c.w - 16, y, 16, row, "turn", card["id"], (page + 1) % pages, text=f"{page + 1}/{pages}", icon="next", size=3.4, pic=4, after=True)
    for lamp in lamps[page * fit : (page + 1) * fit]:
        color = PAPER if lamp.level else INK
        c.box(0, y, wide, row, 1.8, line=0.35, fill=INK if lamp.level else PAPER)
        c.icon("bright", 1.8, y + 2, 5, color)
        c.text(8.3, y, wide - 24, row, lamp.name, 3.6, bold=True, color=color)
        c.text(wide - 15, y, 13, row, lamp.text, 3.4, align="r", color=color)
        c.touch(0, y, wide, row, "switch", lamp.id, r=1.8)
        y += row + gap
    if pages > 1 and not beside:
        c.button(c.w - 26, y, 26, FINGER, "turn", card["id"], (page + 1) % pages, text=f"{page + 1}/{pages}", icon="next", size=3.4, pic=4, after=True)


def _stepped(c: Canvas, lamps: list[Thing], across: int) -> None:
    """The lamps of a room, each with its name and a row of brightness buttons."""
    wide, high = (c.w - 2.4 * (across - 1)) / across, c.h / math.ceil(len(lamps) / across)
    if across > 1:
        c.box(c.w / 2 - 0.1, 0.6, 0.2, c.h - 0.6, fill=GREY)
    for i, lamp in enumerate(lamps):
        part = c.part(i % across * (wide + 2.4), i // across * high, wide, high)
        taken = min(wide * 0.4, part.width(lamp.text, 3.1, False))
        part.text(0, 0.3, wide - taken - 1, 3.8, lamp.name, 3.2, bold=True)
        part.text(wide - taken, 0.3, taken + 0.2, 3.8, lamp.text, 3.1, align="r")
        if lamp.domain == "light":  # only a lamp has a window of its own
            part.touch(0, 0, wide, 4, "open", lamp.id, press=False)
        tall = min(14, high - 4.2)
        if lamp.dims and lamp.reachable:
            levels(part, 4.2, tall, lamp, SMALL_STEP)
        elif lamp.reachable:
            _row(part, 4.2, tall, [{"action": ("level", lamp.id, 0), "text": "Off", "on": not lamp.level}, {"action": ("level", lamp.id, 100), "text": "On", "on": bool(lamp.level)}])


def _target(thing: Thing) -> float | None:
    value = thing.attributes.get("temperature")
    return float(value) if isinstance(value, (int, float)) else None


def _warmth(value: Any) -> str:
    return f"{value:.1f}°" if isinstance(value, (int, float)) else "–"


def climate(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A thermostat."""
    thing = facts.things[card["entities"][0]]
    now, target = thing.attributes.get("current_temperature"), _target(thing)
    able = thing.known and target is not None and thing.state != "off"
    word = "Off" if thing.state == "off" else _warmth(target) if target is not None else thing.text
    if c.h >= 24:
        _head(c, card, thing, f"{_warmth(now)} now" if now is not None else "")
        wide, high, top = min(13, c.w / 4), min(12, c.h - HEAD - 1), HEAD + 1
        middle = top + (c.h - top) / 2
        size = min(13, (c.h - top) * 0.6, c.w * 0.18)
        c.button(0, middle - high / 2, wide, high, "warm", thing.id, -1, text="−", size=7, enabled=able)
        c.text(wide, middle - size / 2, c.w - 2 * wide, size, word, size, bold=True, align="c")
        c.button(c.w - wide, middle - high / 2, wide, high, "warm", thing.id, 1, text="+", size=7, enabled=able)
        return
    wide, high = min(13, c.w / 4), min(12, c.h)
    left = c.w - 2 * wide - 1.5
    size = min(6.5, c.h * 0.45)
    two = c.h > 12
    c.text(0, c.h / 2 - (size + 0.2 if two else size / 2), left - 1, size, _warmth(now) if now is not None else word, size, bold=True)
    if two:
        long = "Heating to " if thing.state == "heat" and c.w > 58 else "Cooling to " if thing.state == "cool" and c.w > 58 else "to "
        c.text(0, c.h / 2 + 1, left - 1, 4.4, word if thing.state == "off" or target is None else long + word, 3.3)
    for i, (step, sign) in enumerate(((-1, "−"), (1, "+"))):
        c.button(left + i * (wide + 1.5), (c.h - high) / 2, wide, high, "warm", thing.id, step, text=sign, size=7, enabled=able)


def _below_head(c: Canvas, most: float = 14) -> tuple[float, float]:
    high = min(most, c.h - HEAD - 0.6)
    return HEAD + 0.6 + (c.h - HEAD - 0.6 - high) / 2, high


def cover(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """Blinds, a curtain or a garage door."""
    thing = facts.things[card["entities"][0]]
    _head(c, card, thing, thing.text)
    top, high = _below_head(c)
    shut, wide_open = thing.state == "closed", thing.state == "open" and thing.attributes.get("current_position") in (None, 100)
    small = c.w < 40
    _row(
        c,
        top,
        high,
        [
            {"action": ("cover", thing.id, "open_cover"), "text": "" if small else "Open", "icon": "up" if small else "", "on": wide_open, "enabled": _can(thing, 1)},
            {"action": ("cover", thing.id, "stop_cover"), "text": "" if small else "Stop", "icon": "stop" if small else "", "enabled": _can(thing, 8)},
            {"action": ("cover", thing.id, "close_cover"), "text": "" if small else "Close", "icon": "down" if small else "", "on": shut, "enabled": _can(thing, 2)},
        ],
    )


def lock(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A lock; it asks before it opens."""
    thing = facts.things[card["entities"][0]]
    icon = card["options"].get("icon") or ("lock" if thing.state == "locked" else "unlock")
    _face(c, card, icon, _label(card, thing), thing.text, *(("lock", thing.id) if thing.reachable else ()))


def action(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A scene, a script or another button."""
    thing = facts.things[card["entities"][0]]
    c.box(0, 0, c.w, c.h, 2, line=0.35)
    icon, name = card["options"].get("icon") or thing.icon, _label(card, thing)
    if c.h >= 17:
        pic = min(8, c.h * 0.4)
        rows = 2 if c.h >= 24 and c.width(name, 3.4) > c.w - 2 else 1
        y = (c.h - pic - 1 - rows * 4.6) / 2
        c.icon(icon, (c.w - pic) / 2, y, pic)
        if rows == 2:
            c.lines(1, y + pic + 1, c.w - 2, name, 3.4, 2, bold=True)
        else:
            c.text(1, y + pic + 1, c.w - 2, 4.6, name, min(3.7, max(2.9, c.w / 6)), bold=True, align="c")
    elif c.w < 22:
        c.text(0.8, 0, c.w - 1.6, c.h, name, min(3.7, max(2.9, c.w / 6)), bold=True, align="c")
    else:
        pic = min(6, c.h * 0.5)
        long = min(c.width(name, 3.7), c.w - pic - 4.4)
        x = (c.w - pic - 1.4 - long) / 2
        c.icon(icon, x, (c.h - pic) / 2, pic)
        c.text(x + pic + 1.4, 0, long + 0.1, c.h, name, 3.7, bold=True)
    c.touch(0, 0, c.w, c.h, *(("sure_run", thing.id, name) if card["options"].get("ask") else ("run", thing.id)), r=2)


def vacuum(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A robot vacuum."""
    thing = facts.things[card["entities"][0]]
    _head(c, card, thing, thing.text)
    top, high = _below_head(c)
    small = c.w < 40
    _row(
        c,
        top,
        high,
        [
            {"action": ("vacuum", thing.id, service), "text": "" if small else text, "icon": icon if small else "", "on": thing.state in states, "enabled": _can(thing, need)}
            for service, text, icon, states, need in (("start", "Start", "play", ("cleaning",), 8192), ("pause", "Pause", "pause", ("paused",), 4), ("return_to_base", "Dock", "home", ("docked", "returning"), 16))
        ],
    )


def media(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A player: what plays, and three buttons."""
    thing = facts.things[card["entities"][0]]
    plays = thing.state == "playing"
    title = str(thing.attributes.get("media_title") or "")
    _head(c, card, thing, "" if title and c.h >= 24 else thing.text, "music")
    if c.h >= 24 and title:
        high = min(12.5, c.h - HEAD - 8)
        room = c.h - HEAD - high - 1.2
        singer = str(thing.attributes.get("media_artist") or "")
        two = singer and room >= 10
        size = min(6, room * 0.55 if not two else 4.6)
        c.text(0, HEAD + 0.6 + (room - (size * 1.25 + (4.6 if two else 0))) / 2, c.w, size * 1.25, title, size, bold=True)
        if two:
            c.text(0, HEAD + 0.6 + (room - size * 1.25 - 4.6) / 2 + size * 1.25, c.w, 4.6, singer, 3.4, color=DARK)
        top = c.h - high
    else:
        top, high = _below_head(c)
    _row(
        c,
        top,
        high,
        [
            {"action": ("media", thing.id, "media_previous_track"), "icon": "prev", "enabled": _can(thing, 16)},
            {"action": ("media", thing.id, "media_play_pause"), "icon": "pause" if plays else "play", "on": plays, "enabled": _can(thing, 16385)},
            {"action": ("media", thing.id, "media_next_track"), "icon": "next", "enabled": _can(thing, 32)},
        ],
    )


# ---- information


def _groups(items: list[Item], today: date) -> list[tuple[str, list[Item]]]:
    late = [i for i in items if i.due and i.due < today]
    now = [i for i in items if i.due == today]
    later = sorted((i for i in items if i.due and i.due > today), key=lambda i: i.due or today)
    return [(name, group) for name, group in (("Late", late), ("Today", now), ("Later", later), ("No date", [i for i in items if not i.due])) if group]


def list_card(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A to-do or shopping list."""
    entity = card["entities"][0]
    items, thing = facts.lists.get(entity), facts.things[entity]
    able = int(thing.attributes.get("supported_features") or 0)
    adds, ticks = able & 1, able & 4
    head, row, bar = FINGER, 8.8, 5.2
    room = c.h - head - 0.4
    open_first = [i for i in items or [] if not i.done] + [i for i in items or [] if i.done][:20]  # old shopping is not worth pages of its own
    rows: list[tuple[str, Item | None]] = []
    if card["options"].get("look") == "dates":
        for name, group in _groups([i for i in open_first if not i.done], facts.now.date()):
            rows += [(name, None), *(("", item) for item in group)]
        done = [i for i in open_first if i.done]
        rows += [("Done", None)] * bool(done) + [("", item) for item in done]
    else:
        rows = [("", item) for item in open_first]
    pages: list[list[tuple[str, Item | None]]] = [[]]
    used = 0.0
    for i, (name, item) in enumerate(rows):
        need = row if item else bar + row  # a title never stands alone at the end
        if pages[-1] and used + need > room + 0.05:
            pages.append([])
            used = 0.0
            if item and card["options"].get("look") == "dates":
                title = next(n for n, other in reversed(rows[:i]) if other is None)
                pages[-1].append((title, None))
                used = bar
        pages[-1].append((name, item))
        used += row if item else bar
    page = max(0, min(view.pages.get(card["id"], 0), len(pages) - 1))
    right = 0.0
    if adds and c.w >= 30:
        c.button(c.w - 10, 0, 10, FINGER, "add", entity, icon="plus", pic=5)
        right = 11.2
    if able & 2 and c.w >= 46 and any(i.done for i in items or []):
        c.button(c.w - right - 10, 0, 10, FINGER, "more", entity, icon="dots", pic=5)
        right += 11.2
    right += _next(c, card, page, len(pages), right)
    left = sum(not i.done for i in items or [])
    name = _label(card, thing)
    long = c.text(0, 0, c.w - right - 1, head, name, 4, bold=True)
    if items is not None and c.w - right - long > 10:
        c.text(long + 1.8, 0, c.w - right - long - 2.6, head, left or "", 3.4, color=DARK)
    if not items:
        c.text(0, head, c.w, row, "Not available" if items is None else "Nothing on it", 3.6, color=DARK)
        return
    y = head + 0.4
    for title, item in pages[page]:
        if item is None:
            c.box(0, y + 0.3, c.w, bar - 0.6, fill=SOFT)
            c.text(1, y, c.w - 2, bar, title, 3.2, bold=True)
            y += bar
            continue
        c.box(0.3, y + 2, 4.8, 4.8, 2.4, line=0.35, fill=INK if item.done else PAPER)
        if item.done:
            c.icon("ok", 0.9, y + 2.6, 3.6, PAPER)
        due = f"{item.due:%b} {item.due.day}" if item.due and card["options"].get("look") != "dates" and c.w > 50 else ""
        taken = c.width(due, 3.2, False) + 1.5 if due else 0
        pen = 9.0 if able & 6 and c.w >= 50 else 0
        if pen:
            c.icon("pen", c.w - 6, y + 2.2, 4.2, DARK)
            taken += pen
        c.text(7.2, y, c.w - 7.2 - taken, row, item.text, 3.8, bold=not item.done, struck=item.done, color=DARK if item.done else INK)
        c.text(c.w - taken, y, taken - pen, row, due, 3.2, align="r", color=DARK)
        c.box(0, y + row - 0.2, c.w, 0.2, fill=GREY)
        if ticks:
            c.touch(0, y, c.w - pen, row - 0.2, "tick", entity, item.id, not item.done)
        if pen:
            c.touch(c.w - pen, y, pen, row - 0.2, "item", entity, item.id, press=False)
        y += row


def sensor(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """One value, large."""
    thing = facts.things[card["entities"][0]]
    size = min(c.h * 0.44, 11)
    while size > 3 and c.width(thing.text, size) > c.w:
        size *= 0.94
    small = min(3.5, c.h * 0.27)
    block = small * 1.3 + size * 1.05
    y = (c.h - block) / 2
    c.text(0, y, c.w, small * 1.3, _label(card, thing), small)
    c.text(0, y + small * 1.3, c.w, size * 1.05, thing.text, size, bold=True)


def curve(c: Canvas, card: Card, thing: Thing, points: list[tuple[float, float]] | None, week: bool) -> None:
    """The course of a sensor over a day or a week."""
    _head(c, card, thing, thing.text, "graph")
    top, high = HEAD + 1, c.h - HEAD - 1 - 5
    if not points or len(points) < 2:
        c.text(0, top, c.w, high, "No history yet", 3.4, align="c", color=DARK)
        return
    values = [value for _, value in points]
    low, most = min(values), max(values)
    span = most - low or 1
    digits = min(3, max(0, 1 - math.floor(math.log10(round(span, 6))))) if most > low else 0 if abs(low) >= 10000 or low == round(low) else 1
    marks = [f"{most:.{digits}f}", f"{low:.{digits}f}"]
    side = max(c.width(mark, 2.9, False) for mark in marks) + 1.2 if c.w > 36 and c.h > 22 else 0
    for part in (0.05, 0.5, 0.95):
        c.box(0, top + high * part, c.w - side, 0.15, fill=SOFT)
    c.curve(0, top, c.w - side, high, [(at, 0.05 + 0.9 * (1 - (value - low) / span) if most > low else 0.5) for at, value in points], 0.55)
    if side:
        c.text(c.w - side, top, side, 3.6, marks[0], 2.9, align="r", color=DARK)
        if most > low:
            c.text(c.w - side, top + high - 3.6, side, 3.6, marks[1], 2.9, align="r", color=DARK)
    c.text(0, c.h - 4.6, c.w / 2, 4.6, "7 days ago" if week else "Yesterday", 3.1, color=DARK)
    c.text(c.w / 2 - side, c.h - 4.6, c.w / 2, 4.6, "Now", 3.1, align="r", color=DARK)


LOW = 20


def low_battery(thing: Thing) -> bool | None:
    """Tell whether a battery is low; None when this is no battery."""
    if thing.attributes.get("device_class") != "battery" or thing.domain != "sensor":
        return None
    try:
        return float(thing.state) < LOW
    except ValueError:
        return False


def wrong(thing: Thing) -> str:
    """Return what is wrong with a thing of a house check, or nothing."""
    if not thing.known:
        return "not available"
    if thing.domain == "sensor":
        return thing.text if low_battery(thing) else ""
    if thing.domain == "binary_sensor":
        bad = "off" if thing.attributes.get("device_class") in ("connectivity", "power") else "on"
        return thing.text.lower() if thing.state == bad else ""
    return WARNS.get(thing.state, "").lower()


def faults(entities: list[str], facts: Facts) -> list[tuple[Thing, str]]:
    """Return what is wrong in a house check; a device that is gone counts too."""
    things = (facts.things.get(one) or Thing(one, one, "unavailable", "Not available", "alert") for one in entities)
    return [(thing, text) for thing in things if (text := wrong(thing))]


def status(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """All good, or what is open. The place never changes."""
    bad = faults(card["entities"], facts)
    if not bad:
        name, under = "All good", f"{len(card['entities'])} checked"
    elif len(bad) == 1:
        name, under = bad[0][0].name, bad[0][1].capitalize()
    else:
        name, under = f"{len(bad)} to check", ", ".join(thing.name for thing, _ in bad)
    pic = min(6.5, c.h * 0.6)
    if bad and c.width(name, 3.8) > c.w - pic - 4.1:
        if len(bad) == 1:
            name, under = "1 to check", name
        if c.width(name, 3.8) > c.w - pic - 4.1:
            name = f"{len(bad)} alert" + "s" * (len(bad) > 1)
    color = PAPER if bad else INK
    c.box(0, 0, c.w, c.h, 2, line=0.35, fill=INK if bad else PAPER)
    c.icon("alert" if bad else "ok", 1.8, (c.h - pic) / 2, pic, color)
    x, two = 1.8 + pic + 1.5, c.h >= 10
    c.text(x, c.h / 2 - (4.8 if two else 2.5), c.w - x - 0.8, 5, name, 3.8, bold=True, color=color)
    if two:
        c.text(x, c.h / 2 + 0.2, c.w - x - 0.8, 4.4, under, 3.2, color=color)
    if len(bad) > 1 and not card["options"].get("goto"):
        c.touch(0, 0, c.w, c.h, "faults", card["id"], press=False)


# ---- layout


def text(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """Words of the owner."""
    options = card["options"]
    size = min({"s": 3.7, "m": 5.2, "l": 8}[options.get("size", "m")], c.h * 0.85)
    words, align = options.get("text", ""), "c" if options.get("align") == "centre" else "l"
    most = max(1, int(c.h / (size * 1.3)))
    bold = options.get("size", "m") != "s"
    rows = len(c.wrap(c.w, words, size, most, bold=bold))
    c.lines(0, max(0, (c.h - rows * size * 1.3) / 2), c.w, words, size, most, bold=bold, align=align)


def line(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A thin divider."""
    c.box(0, c.h / 2 - 0.2, c.w, 0.4, fill=INK)


def section(c: Canvas, card: Card, row: float) -> None:
    """The frame of a section. row: height of a square, the title takes one."""
    look, title = card["options"].get("look"), card["options"].get("title")
    c = c.part(0.1, 0.1, c.w - 0.2, c.h - 0.2)
    if look != "line":
        c.box(0, 0, c.w, c.h, 2.2, line=0.35, fill=PAPER)
    if not title:
        return
    size = min(4.2, row * 0.62)
    if look == "black":
        c.box(0, 0, c.w, row - 0.4, 2.2, fill=INK)
        c.box(0, row / 2, c.w, row / 2 - 0.4, fill=INK)
    elif look == "line":
        c.box(0, row - 0.8, c.w, 0.4, fill=INK)
    c.text(2, 0, c.w - 4, row - 0.4, title, size, bold=True, color=PAPER if look == "black" else INK)


DRAW: dict[str, Callable[[Canvas, Card, Facts, View], None]] = {
    "clock": clock, "date": date_card, "agenda": agenda, "weather": weather, "light": light, "tile": tile, "room": room, "climate": climate, "cover": cover, "lock": lock,
    "action": action, "vacuum": vacuum, "media": media, "list": list_card, "sensor": sensor, "status": status, "text": text, "line": line,
}  # fmt: skip
LOOKS: dict[tuple[str, str], Callable[[Canvas, Card, Facts, View], None]] = {}
"""Looks that are drawn by a function of their own; views.py adds them."""
OPEN_KINDS = ("clock", "date", "text", "line", "sensor", "weather", "back")
"""Kinds without a frame, unless it is chosen."""
BUTTON_KINDS = ("tile", "lock", "action", "status", "page")
"""Kinds that are one button and draw their own frame."""
ASK = {"room": "Choose a room", "list": "Choose a list", "agenda": "Choose calendars", "light": "Choose a lamp", "weather": "Choose weather", "status": "Choose sensors", "sensor": "Choose a sensor", "graph": "Choose a sensor", "bars": "Choose batteries", "log": "Choose devices", "page": "Choose a page", "climate": "Choose heating", "action": "Choose a scene", "media": "Choose a speaker", "vacuum": "Choose a vacuum", "lock": "Choose a lock", "cover": "Choose blinds"}


def needs(card: Card) -> str:
    """Return what a card still asks for, or nothing."""
    kind = KINDS[card["kind"]]
    if card["kind"] == "page":
        return "" if card["options"].get("goto") or card["options"].get("area") else ASK["page"]
    if kind.room and not card["options"].get("area") and not card["entities"] or kind.domains and not kind.free and not card["entities"]:
        return ASK.get(card["kind"], "Choose a device")
    return ""


def draw_card(c: Canvas, card: Card, facts: Facts, view: View, row: float) -> None:
    """Draw a card in its squares. row: height of a square."""
    if card["kind"] == "section":
        section(c, card, row)
        return
    if card["kind"] in ("slot", "code"):
        return
    gap = 0.8
    c = c.part(gap, gap, c.w - 2 * gap, c.h - 2 * gap)
    if missing := needs(card):
        c.dashes(0, 0, c.w, c.h)
        pic = min(6, c.h * 0.35) if c.h > 13 else 0
        y = (c.h - pic - 5) / 2
        if pic:
            c.icon(KINDS[card["kind"]].icon, (c.w - pic) / 2, y, pic)
        c.text(0.8, y + pic, c.w - 1.6, 5, missing, min(3.5, c.w / 9), bold=True, align="c")
        return
    kind, look, goto = card["kind"], card["options"].get("look", ""), card["options"].get("goto")
    if goto and kind not in ("room", "page", "back"):
        c.touch(0, 0, c.w, c.h, "goto", goto, r=2, press=c.h < 22 and kind != "agenda")
    as_tile = card["kind"] == "light" and light_is_tile(c.w - 3.2, c.h - 3.2, card)
    bare = card["kind"] in OPEN_KINDS and not card["options"].get("box") or (kind in BUTTON_KINDS and look != "list") or as_tile or (kind, look) == ("room", "modes")
    if not bare:
        c.box(0, 0, c.w, c.h, 2, line=0.2, edge=GREY)
        c = c.part(1.6, 1.6, c.w - 3.2, c.h - 3.2)
    elif card["kind"] == "sensor":
        c = c.part(1.6, 0, c.w - 3.2, c.h)  # in line with the text of framed cards, and off the frame of a section
    if KINDS[card["kind"]].domains and not KINDS[card["kind"]].many and card["entities"] and card["entities"][0] not in facts.things:
        c.text(0, 0, c.w, c.h, card["options"].get("name") or card["entities"][0], 3.4, bold=True)
        return
    (tile if as_tile else LOOKS.get((kind, look)) or DRAW[kind])(c, card, facts, view)
