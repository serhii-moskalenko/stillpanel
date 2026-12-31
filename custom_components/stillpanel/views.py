"""The cards that fill a page: the month to use, the weather in full, a thermostat with its modes, batteries, what happened,
the title of a page, buttons to other pages and the reader's own light. cards.py asks for them by kind or by look."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
import math

from .cards import DRAW, FINGER, HEAD, LOOKS, SKIES, Card, View, _days, _degrees, _face, _head, _label, _next, _row, _target, _warmth, agenda, climate, curve, faults, low_battery, weather
from .draw import DARK, GREY, INK, PAPER, SOFT, Canvas
from .facts import Event, Facts, Thing
from .model import ACTORS

LINE = 0.2


def _pages(c: Canvas, card: Card, view: View, count: int, row: float, usual: str) -> tuple[int, int, float]:
    """Draw the title and the page button of a card with rows. Returns the first row, how many fit, and where they begin."""
    name = card["options"].get("name") or ""
    top = 6.5 if name else 0.0
    fit = max(1, int((c.h - top + 0.01) / row))
    if count > fit:
        top = FINGER + 0.6
        fit = max(1, int((c.h - top + 0.01) / row))
    pages = max(1, math.ceil(count / fit))
    page = max(0, min(view.pages.get(card["id"], 0), pages - 1))
    taken = _next(c, card, page, pages)
    if top:
        c.text(0, 0, c.w - taken - 1, top - 0.6, name or usual, 3.9, bold=True)
    return page * fit, fit, top


# ---- pages


def back(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The name of the page, the way back and what is measured there."""
    options, x, right = card["options"], 0.0, c.w
    things = [facts.things[one] for one in card["entities"] if one in facts.things]
    high = min(c.h, 12)
    y = (c.h - high) / 2
    if view.back:
        c.button(0, y, 11, high, "back", icon="prev", pic=6)
        x = 13.2
    pages = options.get("pages", 1)
    if pages > 1:
        page = max(0, min(view.pages.get(card["id"], 0), pages - 1))
        c.button(right - 17, y, 17, high, "turn", card["id"], (page + 1) % pages, text=f"{page + 1}/{pages}", icon="next", size=3.6, pic=4, after=True)
        right -= 19
    elif options.get("goto"):
        c.button(right - 11, y, 11, high, "goto", options["goto"], icon="next", pic=6)
        right -= 13
    if things:
        text = things[0].text
        size = min(5.2, 5.2 * (right - x) * 0.45 / max(1, c.width(text, 5.2)))
        long = c.width(text, size)
        c.text(right - long, y, long + 0.2, high, text, size, bold=True, align="r")
        right -= long + 1.5
    under = "  ".join({"humidity": "Humidity ", "carbon_dioxide": "CO₂ "}.get(str(one.attributes.get("device_class")), "") + one.text for one in things[1:3])
    name = options.get("name") or options.get("title") or view.title or "Page"
    c.text(x, c.h / 2 - (5.6 if under else 3.5), right - x, 7 if not under else 5.8, name, 5.2 if right - x > 30 else 4.2, bold=True)
    c.text(x, c.h / 2 + 0.6, right - x, 4.6, under, 3.4, color=DARK)


def summary(things: list[Thing], facts: Facts) -> str:
    """Return how the devices behind a page button are, in a few words."""
    if not things:
        return ""
    domains = {thing.domain for thing in things}
    if domains == {"weather"}:
        return f"{_degrees(things[0].attributes.get('temperature'))} {SKIES.get(things[0].state, things[0].text)}"
    if domains == {"todo"}:
        left = sum(int(thing.state) for thing in things if thing.state.isdigit())
        return f"{left} to do" if left else "Nothing to do"
    if all(low_battery(thing) is not None for thing in things):
        low = sum(bool(low_battery(thing)) for thing in things)
        return f"{low} low" if low else "All good"
    if domains <= {"binary_sensor", "lock", "cover", "sensor"} and domains != {"sensor"} and len(things) > 1:
        bad = faults([thing.id for thing in things], facts)
        same = {text.lower() for _, text in bad}
        return "All good" if not bad else f"{len(bad)} {same.pop()}" if len(same) == 1 and same <= {"open", "unlocked"} else f"{len(bad)} to check"
    if domains <= set(ACTORS) and len(things) > 1:
        lit = sum(thing.on for thing in things)
        return f"{lit} on" if lit else "Off"
    return ", ".join(thing.text for thing in things if thing.text)


def page_button(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A button that opens a page or a room."""
    options = card["options"]
    goto, area = options.get("goto"), options.get("area")
    name, icon = view.names.get(goto, ("", "")) if goto else (facts.rooms[area].name, "sofa") if area in facts.rooms else ("", "")
    things = [facts.things[one] for one in card["entities"] if one in facts.things]
    action = ("goto", goto) if goto else ("enter", area) if area in facts.rooms else ()
    _face(c, card, options.get("icon") or icon or "rooms", options.get("name") or name or "Choose a page", summary(things, facts), *action)
    if action and c.w >= 44 and c.h < 20:
        c.icon("next", c.w - 6.6, (c.h - 5) / 2, 5)


# ---- the home


MODE_NAMES = {"off": "Off", "heat": "Heat", "cool": "Cool", "heat_cool": "Auto", "auto": "Auto", "dry": "Dry", "fan_only": "Fan"}
DOING = {"heating": "Heating", "cooling": "Cooling", "idle": "Idle", "off": "Off", "drying": "Drying", "fan": "Fan runs", "preheating": "Preheating", "defrosting": "Defrosting"}


def thermostat(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A thermostat with everything people use: temperature, target, modes and fan."""
    thing = facts.things[card["entities"][0]]
    modes = [str(mode) for mode in thing.attributes.get("hvac_modes") or ()]
    fans = [str(mode) for mode in thing.attributes.get("fan_modes") or ()][:4]
    rows = math.ceil(len(modes) / 4) if len(modes) > 1 else 0
    line = 10.4
    if c.w < 44 or c.h < HEAD + 14 + rows * line:
        climate(c, card, facts, view)
        return
    if c.h < HEAD + 24 + (rows + 1) * line or len(fans) < 2 or c.w < 60:
        fans = []
    _head(c, card, thing, DOING.get(str(thing.attributes.get("hvac_action")), "") or MODE_NAMES.get(thing.state, thing.text))
    foot = rows * line + (line if fans else 0)
    top, high = HEAD + 1, c.h - HEAD - 1 - foot
    now, able = thing.attributes.get("current_temperature"), thing.known and _target(thing) is not None and thing.state != "off"
    low, most = thing.attributes.get("target_temp_low"), thing.attributes.get("target_temp_high")
    ranged = _target(thing) is None and isinstance(low, (int, float)) and isinstance(most, (int, float)) and thing.state != "off"
    word = "Off" if thing.state == "off" else f"{low:g}–{most:g}°" if ranged else _warmth(_target(thing))
    tall = min(12, high - 1)
    if high >= 27:  # the present temperature above, the wanted one under it
        size = min(20, high - tall - 5, c.w * 0.26)
        c.text(0, top + (high - tall - 2 - size) / 2, c.w, size, _warmth(now) if now is not None else word, size, bold=True, align="c")
        y = top + high - tall - 2
        c.text(0, y, c.w * 0.3, tall, "Wanted", 4)
        left = c.w * 0.36
    else:
        size, y, left = min(9, high * 0.6), top + (high - tall) / 2, c.w * 0.42
        c.text(0, y, left - 1, tall, _warmth(now) if now is not None else "", size, bold=True)
    wide = min(14, (c.w - left) / 3)
    c.button(left, y, wide, tall, "warm", thing.id, -1, text="−", size=7, enabled=able or ranged)
    c.text(left + wide, y, c.w - left - 2 * wide, tall, word, 5 if not ranged else 4, bold=True, align="c")
    c.button(c.w - wide, y, wide, tall, "warm", thing.id, 1, text="+", size=7, enabled=able or ranged)
    y = c.h - foot + 0.8
    names = {**MODE_NAMES, "auto": "Schedule"} if "heat_cool" in modes else MODE_NAMES
    for i in range(rows):
        _row(c, y + i * line, line - 1, [{"action": ("mode", thing.id, mode), "text": names.get(mode, mode.replace("_", " ").capitalize()), "on": thing.state == mode, "size": 3.7} for mode in modes[i * 4 : i * 4 + 4]])
    if fans:
        y += rows * line
        c.text(0, y, 9, line - 1, "Fan", 3.6)
        _row(c.part(10, y, c.w - 10, line - 1), 0, line - 1, [{"action": ("blow", thing.id, mode), "text": mode.replace("_", " ").capitalize(), "on": thing.attributes.get("fan_mode") == mode, "size": 3.5} for mode in fans])


# ---- time and weather


def _moved(day: date, months: int) -> date:
    at = day.year * 12 + day.month - 1 + months
    return date(at // 12, at % 12 + 1, 1)


def planner(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """A month to turn, the events of a day to choose, and the way to add one."""
    today = facts.now.date()
    if c.w < 50 or c.h < 72:
        agenda(c, {**card, "options": {**card["options"], "look": "month"}}, facts, view)
        return
    turned = view.pages.get(card["id"], 0)
    first = _moved(today, turned)
    known = [(facts.months.get((one, f"{first:%Y-%m}")) if turned else facts.events.get(one)) for one in card["entities"] if one not in facts.off]
    events = sorted({(e.start, e.end, e.all_day, e.title) for one in known if one for e in one})
    found = [Event(*event) for event in events]
    chosen = date.fromisoformat(view.days[card["id"]]) if card["id"] in view.days else today if not turned else first
    adds = any((thing := facts.things.get(one)) and int(thing.attributes.get("supported_features") or 0) & 1 for one in card["entities"])
    tools = [("prev", ("turn", card["id"], turned - 1), False), ("next", ("turn", card["id"], turned + 1), False)]
    if len(card["entities"]) > 1:
        tools.append(("eye", ("calendars", card["id"]), False))
    if adds:
        tools.append(("plus", ("event", card["id"], chosen.isoformat()), True))
    wide = 9.6
    x = c.w - len(tools) * (wide + 1.2) + 1.2
    c.text(0, 0, x - 1, 9.4, f"{first:%B}" + (f" {first.year}" if first.year != today.year else ""), 5 if c.w > 66 else 4.2, bold=True)
    for i, (icon, action, on) in enumerate(tools):
        c.button(x + i * (wide + 1.2), 0, wide, 9.4, *action, icon=icon, on=on, pic=5)
    before = (first.weekday() + facts.sunday_first) % 7
    start = first - timedelta(days=before)
    weeks = math.ceil((before + (_moved(first, 1) - first).days) / 7)
    cell, high = c.w / 7, max(7.1, min(8.8, (c.h - 14.6 - 20) / weeks))
    busy = {day for event in found for day in _days(event)}
    for i in range(7):
        c.text(i * cell, 10.4, cell, 4, f"{start + timedelta(days=i):%a}"[:2], 3, align="c", color=DARK)
    for i in range(7 * weeks):
        day = start + timedelta(days=i)
        x, y = (i % 7) * cell, 14.6 + (i // 7) * high
        on = day == chosen
        ink = PAPER if on else INK if day.month == first.month else GREY
        if on or day == today:
            c.box(x + 0.4, y + 0.2, cell - 0.8, high - 0.4, 1.4, line=0.35, fill=INK if on else PAPER)
        c.text(x, y, cell, high - 0.8, day.day, 3.8, bold=day.month == first.month, align="c", color=ink)
        if day in busy:
            c.box(x + cell / 2 - 0.6, y + high - 1.9, 1.2, 1.2, 0.6, fill=ink)
        c.touch(x, y, cell, high, "day", card["id"], day.isoformat(), r=1.4, press=False)
    y = 14.6 + weeks * high + 0.8
    c.box(0, y, c.w, LINE, fill=GREY)
    c.text(0, y + 0.6, c.w, 5.6, "Today" if chosen == today else "Tomorrow" if chosen == today + timedelta(days=1) else f"{chosen:%A, %B} {chosen.day}", 3.9, bold=True)
    y += 6.4
    those = [event for event in found if chosen in _days(event)]
    if not those:
        c.text(0, y, c.w, 5.6, "Not available" if any(one is None for one in known) else "Nothing planned", 3.6, color=DARK)
    fit = max(1, int((c.h - y + 0.05) / 5.8))
    if len(those) > fit:
        fit = max(1, fit - 1)
        c.text(0, y + fit * 5.8, c.w, 5.6, f"and {len(those) - fit} more", 3.4, color=DARK)
    left = 14 if facts.clock24 else 20
    for i, event in enumerate(those[:fit]):
        c.text(0, y + i * 5.8, left, 5.6, "All day" if event.all_day or event.start.date() < chosen else facts.time(event.start), 3.4, bold=True)
        c.text(left + 1, y + i * 5.8, c.w - left - 1, 5.6, event.title, 3.6)


def forecast(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The weather in full: now, the next hours and the next days."""
    if c.w < 58 or c.h < 48:
        weather(c, {**card, "options": {**card["options"], "look": "days"}}, facts, view)
        return
    thing = facts.things[card["entities"][0]]
    have, days = thing.attributes, [day for day in facts.weather.get(thing.id) or () if day.day >= facts.now.date()]
    c.icon(thing.icon, 0, 2, 15)
    c.text(17.5, 1, 26, 11, _degrees(have.get("temperature")), 11, bold=True)
    c.text(17.5, 13, 28, 5, SKIES.get(thing.state, thing.state.replace("-", " ").capitalize()), 3.6)
    details = []
    if days and days[0].high is not None and days[0].low is not None:
        details.append(("Today", f"{_degrees(days[0].low)} to {_degrees(days[0].high)}"))
    if isinstance(have.get("wind_speed"), (int, float)):
        details.append(("Wind", f"{have['wind_speed']:.0f} {have.get('wind_speed_unit') or ''}".strip()))
    if isinstance(have.get("humidity"), (int, float)):
        details.append(("Humidity", f"{have['humidity']:.0f}%"))
    left = 46.0
    for i, (name, value) in enumerate(details):
        c.text(left, 1.5 + i * 5.6, 14, 5.4, name, 3.3, color=DARK)
        c.text(left + 13, 1.5 + i * 5.6, c.w - left - 13, 5.4, value, 3.4, bold=True, align="r")
    y, hours = 20.0, facts.hours.get(thing.id) or []
    if hours and c.h >= 66:
        c.box(0, y, c.w, LINE, fill=GREY)
        count = min(6, len(hours))
        wide = c.w / count
        for i, (at, icon, warm) in enumerate(hours[:count]):
            c.text(i * wide, y + 1, wide, 4.6, facts.time(at) if facts.clock24 else f"{at.hour % 12 or 12} {'AM' if at.hour < 12 else 'PM'}", 3.1, align="c", color=DARK)
            c.icon(icon, i * wide + wide / 2 - 3.2, y + 6, 6.4)
            c.text(i * wide, y + 12.8, wide, 5, _degrees(warm), 3.7, bold=True, align="c")
        y += 19
    c.box(0, y, c.w, LINE, fill=GREY)
    if not days[1:]:
        c.text(0, y + 1, c.w, 6, "No forecast", 3.4, color=DARK)
        return
    fit = min(len(days) - 1, max(1, int((c.h - y) / 8)))
    row = min(12, (c.h - y) / fit)
    for i, day in enumerate(days[1 : fit + 1]):
        at = y + i * row
        if i:
            c.box(0, at, c.w, LINE, fill=SOFT)
        c.text(0, at, c.w - 36, row, "Tomorrow" if day.day == facts.now.date() + timedelta(days=1) else f"{day.day:%A}", 3.8, bold=True)
        c.icon(day.icon, c.w - 34, at + (row - 6.4) / 2, 6.4)
        c.text(c.w - 25, at, 11, row, _degrees(day.low), 3.7, align="r", color=DARK)
        c.text(c.w - 12, at, 12, row, _degrees(day.high), 3.9, bold=True, align="r")


# ---- information


def _things(card: Card, facts: Facts) -> list[Thing]:
    return [facts.things.get(one) or Thing(one, one, "unavailable", "Not available", "alert") for one in card["entities"]]


def _bare(thing: Thing) -> str:
    """Return the name of a battery without the word that the page says already."""
    for word in (" battery level", " Battery level", " battery", " Battery"):
        if low_battery(thing) is not None and thing.name.endswith(word):
            return thing.name.removesuffix(word)
    return thing.name


def bars(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """Many batteries, the lowest first."""

    def value(thing: Thing) -> float:
        try:
            return min(100.0, max(0.0, float(thing.state)))
        except ValueError:
            return -1.0

    things = sorted(_things(card, facts), key=lambda one: (value(one), one.name.casefold()))
    row = 8.2
    first, fit, y = _pages(c, card, view, len(things), row, "Batteries")
    long = min(24, c.w * 0.3)
    for i, thing in enumerate(things[first : first + fit]):
        much, at = value(thing), y + i * row
        if i:
            c.box(0, at, c.w, LINE, fill=SOFT)
        c.text(0, at, c.w - long - 13, row, _bare(thing), 3.7, bold=bool(low_battery(thing)))
        if much < 0:
            c.text(c.w - long - 11, at, long + 11, row, thing.text, 3.3, align="r", color=DARK)
            continue
        c.box(c.w - long - 11, at + row / 2 - 1.1, long, 2.2, 1.1, fill=SOFT)
        if much:
            c.box(c.w - long - 11, at + row / 2 - 1.1, max(2.2, long * much / 100), 2.2, 1.1, fill=INK)
        c.text(c.w - 10, at, 10, row, f"{much:.0f}%", 3.6, bold=True, align="r")


def log(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """What changed in the last 24 hours, the newest first."""
    found = sorted(((at, thing, text) for thing in _things(card, facts) for at, text in facts.changes.get(thing.id) or ()), key=lambda one: one[0], reverse=True)
    if not found:
        name = card["options"].get("name")
        c.text(0, 0, c.w, 6, name or "", 3.9, bold=True)
        c.text(0, 6.5 if name else 0, c.w, 6, "Nothing in the last 24 hours", 3.6, color=DARK)
        return
    row = 7.8
    first, fit, y = _pages(c, card, view, len(found), row, "Last 24 hours")
    left = 11 if facts.clock24 else 17
    for i, (at, thing, text) in enumerate(found[first : first + fit]):
        if i:
            c.box(0, y + i * row, c.w, LINE, fill=SOFT)
        taken = min(c.w * 0.32, c.width(text, 3.5, False) + 0.5)
        c.text(0, y + i * row, left, row, facts.time(at), 3.4, color=DARK)
        c.text(left + 1, y + i * row, c.w - left - taken - 2, row, _names(card, thing), 3.7, bold=True)
        c.text(c.w - taken, y + i * row, taken + 0.2, row, text, 3.5, align="r")


def _names(card: Card, thing: Thing) -> str:
    return thing.name if len(card["entities"]) > 1 else _label(card, thing)


def warnings(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """Everything that needs a look, each in a line of its own."""
    bad = faults(card["entities"], facts)
    if c.h < 20 or not bad:
        pic = min(9, c.h * 0.5)
        c.icon("alert" if bad else "ok", 0, min(2, (c.h - pic) / 2), pic)
        c.text(pic + 2, min(2, (c.h - pic) / 2), c.w - pic - 2, pic, f"{len(bad)} to check" if bad else "All good", 4.4, bold=True)
        return
    row = 11.0
    first, fit, y = _pages(c, card, view, len(bad), row, f"{len(bad)} to check")
    for i, (thing, text) in enumerate(bad[first : first + fit]):
        at = y + i * row
        if i:
            c.box(0, at, c.w, LINE, fill=GREY)
        c.icon(thing.icon, 0.5, at + 2.2, 6.6)
        c.text(9.5, at + 0.8, c.w - 9.5, 5, _bare(thing), 3.9, bold=True)
        c.text(9.5, at + 5.6, c.w - 9.5, 4.4, text.capitalize() if low_battery(thing) is None else f"Battery low, {text}", 3.4)


def graphs(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The course of one or more sensors, over a day or a week as it is chosen on the reader."""
    things = [facts.things[one] for one in card["entities"] if one in facts.things]
    if not things:
        c.text(0, 0, c.w, c.h, card["options"].get("name") or card["entities"][0], 3.4, bold=True)
        return
    look = card["options"].get("look")
    week = look == "week" or look == "both" and view.pages.get(card["id"], 0) == 1
    y = 0.0
    if look == "both" and c.h >= FINGER + 20:
        _row(c, 0, FINGER, [{"action": ("turn", card["id"], i), "text": text, "on": week == bool(i), "size": 3.7} for i, text in enumerate(("24 hours", "7 days"))])
        y = FINGER + 1.4
    fit = max(1, min(len(things), int((c.h - y) / 21)))
    high = (c.h - y) / fit
    for i, thing in enumerate(things[:fit]):
        curve(c.part(0, y + i * high, c.w, high - (1 if i < fit - 1 else 0)), card if len(things) == 1 else {**card, "options": {}}, thing, facts.history.get((thing.id, "week" if week else "day")), week)


# ---- the reader itself


ROWS = (("evening", "Evening brightness", 5, "%"), ("night_from", "Night from", 1, "h"), ("night", "Night brightness", 5, "%"), ("after_sunrise", "Off after sunrise", 10, " min"), ("touch", "When touched", 5, "%"))


def clock(value: float, day: bool) -> str:
    """Return an hour of the evening or the night, 27 is 3 in the morning. day: from 0 to 24."""
    hour, half = int(value), ":30" if value % 1 else ":00"
    return f"{hour % 24:02d}{half}" if day else f"{hour % 12 or 12}{half if value % 1 else ''} {'PM' if 12 <= value < 24 else 'AM'}"


def screen(c: Canvas, card: Card, facts: Facts, view: View) -> None:
    """The settings of the reader's own light."""
    if not facts.light:
        c.lines(0, 0, c.w, "This reader sets its light by itself.", 3.8, 3, align="l")
        return
    mode = facts.light.get("mode")
    _row(c, 0, 9.4, [{"action": ("shine", "mode", name), "text": text, "on": mode == name, "size": 3.6} for name, text in (("leave", "By itself"), ("fixed", "Fixed"), ("sun", "With the sun"))])
    rows = ROWS if mode == "sun" else (("level", "Brightness", 5, "%"),) if mode == "fixed" else ()
    if not rows:
        c.lines(0, 12, c.w, "The reader keeps the light that was set on it.", 3.6, 3, align="l", color=DARK)
        return
    row = min(13, (c.h - 10.4) / len(ROWS))
    for i, (key, name, step, unit) in enumerate(rows):
        y, value = 10.4 + i * row, facts.light[key]
        high = min(10, row - 0.8)
        if i:
            c.box(0, y, c.w, LINE, fill=SOFT)
        c.text(0, y, c.w - 40, row, name, 3.8, bold=True)
        text = clock(value, facts.clock24) if unit == "h" else f"{value}{unit}"
        c.button(c.w - 39, y + (row - high) / 2, 11, high, "shine", key, -step, text="−", size=6)
        c.text(c.w - 28, y, 17, row, text, 4, bold=True, align="c")
        c.button(c.w - 11, y + (row - high) / 2, 11, high, "shine", key, step, text="+", size=6)


MORE: dict[str, Callable[[Canvas, Card, Facts, View], None]] = {"back": back, "page": page_button, "bars": bars, "log": log, "screen": screen, "graph": graphs}
DRAW.update(MORE)
LOOKS.update({("agenda", "planner"): planner, ("weather", "full"): forecast, ("climate", "full"): thermostat, ("status", "list"): warnings})
