"""Puts a page together: cards, tab bar and the window that may lie over them."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import views  # noqa: F401 - it adds its cards to the others
from .cards import DRAW, FINGER, View, draw_card, faults, levels
from .draw import DARK, GREY, INK, PAPER, Area, Canvas, name_of
from .facts import Facts
from .model import BAR, Screen, bar_of, design, place_of
from .pen import paint

KEYS = {
    "abc": ["qwertyuiop", "asdfghjkl", "zxcvbnm"],
    "ABC": ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"],
    "123": ["1234567890", "-/:;()&@\"", ".,?!'+%"],
}
WINDOW_CARDS = {"climate": "climate", "cover": "cover", "media_player": "media", "vacuum": "vacuum"}


@dataclass
class State:
    """What a reader is turned to."""

    tab: int = 0
    view: View = field(default_factory=View)
    window: dict[str, Any] | None = None
    area: str = ""
    """The room whose page is open; Stillpanel makes that page from its devices."""
    made: list[dict[str, Any]] = field(default_factory=list)
    """The cards of that page."""
    trail: list[tuple[int, str, View]] = field(default_factory=list)
    """Where the ways back lead."""
    sheets: dict[str, Any] = field(default_factory=dict)
    """What the code on the screen drew: "page", "window", or the id of a card."""
    said: str = ""
    """A message that lies over the bottom of a page with code."""

    def forward(self, tab: int, area: str = "") -> State:
        """Return the state after a page or a room was opened from here."""
        return State(tab, area=area, trail=[*self.trail, (self.tab, self.area, self.view)][-12:])

    def before(self) -> State:
        """Return the state one step back."""
        if not self.trail:
            return State()
        tab, area, view = self.trail[-1]
        return State(tab, view, area=area, trail=self.trail[:-1])

    def follow(self, old: dict[str, Any], new: dict[str, Any]) -> State:
        """Return the state for a layout that was changed: the same page if it is still there."""
        at = {tab["id"]: i for i, tab in enumerate(new["tabs"])}
        ids = [tab["id"] for tab in old["tabs"]]
        places = [*self.trail, (self.tab, self.area, self.view)]
        if any(ids[tab] not in at for tab, _, _ in places):
            return State()
        shape = [{card["id"]: (card["kind"], card["options"].get("look")) for tab in one["tabs"] for card in tab["cards"]} for one in (old, new)]
        for _, area, view in places:  # a card that became another one is not turned as the former was
            for turned in (view.pages, view.days):
                for card in [] if area else [card for card in turned if shape[0].get(card) != shape[1].get(card)]:
                    del turned[card]
        *trail, (tab, area, view) = [(at[ids[tab]], area, view) for tab, area, view in places]
        return State(tab, view, area=area, trail=trail)

    def home(self) -> bool:
        """Go back to the first page. Returns whether anything changed."""
        if not self.tab and not self.window and not self.view.pages and not self.view.days and not self.view.vars and not self.area and not self.trail:
            return False
        self.tab, self.window, self.view, self.area, self.made, self.trail = 0, None, View(), "", [], []
        return True


def tab_bar(c: Canvas, layout: dict[str, Any], current: int) -> None:
    """Draw the tabs at the bottom or the top."""
    width, height = c.w, c.h
    c = c.part(0, 0 if layout["bar"] == "top" else height - BAR, width, BAR)
    c.box(0, BAR - 0.4 if layout["bar"] == "top" else 0, width, 0.4, fill=INK)
    tabs = [(i, tab) for i, tab in enumerate(layout["tabs"]) if not tab.get("hidden")]
    wide = (width - 0.6) / len(tabs)
    size = min(3.2, wide / 4.6)
    longest = max(c.width(tab["name"], size) for _, tab in tabs)
    size = max(2.3, min(size, size * (wide - 1.9) / longest))  # a little smaller before a name is cut
    for n, (i, tab) in enumerate(tabs):
        on, x, y, high = i == current, 0.6 + n * wide, 0.9 if layout["bar"] == "bottom" else 0.5, BAR - 1.4
        if on:
            c.box(x, y, wide - 0.6, high, 1.8, fill=INK)
        color, labels = PAPER if on else INK, layout["labels"]
        if labels != "name":
            pic = 7 if labels == "icon" else 5
            c.icon(tab["icon"], x + (wide - 0.6 - pic) / 2, y + (high - pic) / 2 if labels == "icon" else y + 0.8, pic, color)
        if labels != "icon":
            c.text(x + 0.5, y + (0 if labels == "name" else 5.9), wide - 1.6, high if labels == "name" else 4.4, tab["name"], size, bold=True, align="c", color=color)
        c.touch(x, 0, wide - 0.6, BAR, "tab", i, r=1.8, press=not on)


def _frame(c: Canvas, width: float, height: float, title: str) -> Canvas:
    """An empty window in the middle; its close button is in the corner."""
    c.veil()
    c.touch(0, 0, c.w, c.h, "close", press=False)
    width, height = min(width, c.w - 5), min(height, c.h - 5)
    part = c.part((c.w - width) / 2, (c.h - height) / 2, width, height)
    part.box(0, 0, width, height, 3, line=0.6)
    part.touch(0, 0, width, height, "stay", press=False)
    part.text(4, 3, width - 18, 9, title, 4.6, bold=True)
    part.icon("x", width - 11, 4, 7)
    part.touch(width - 14, 0, 14, 13, "close", press=False)
    return part.part(4, 13.5, width - 8, height - 17.5)


def _sure(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    c = _frame(c, 84, 38, window["title"])
    wide = (c.w - 2) / 2
    c.text(0, 0, c.w, 6, window["text"], 3.6, color=DARK)
    c.button(0, c.h - 12, wide, 12, "close", text="Cancel", size=4)
    c.button(wide + 2, c.h - 12, wide, 12, "sure", window.get("id", 0), text=window["yes"], on=True, size=4)


def _pin(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    c = _frame(c, 74, 92, window["title"])
    count = len(window["typed"])
    if window.get("note"):
        c.text(0, 0, c.w, 9, window["note"], 3.8, bold=True, align="c")
    else:
        for i in range(max(4, count)):
            x = c.w / 2 + (i - max(4, count) / 2) * 7 + 1.5
            c.box(x, 2.5, 4, 4, 2, line=0.5, fill=INK if i < count else PAPER)
    wide, high = (c.w - 3) / 3, (c.h - 10 - 4.5) / 4
    for i, key in enumerate("123456789<0>"):
        x, y = (i % 3) * (wide + 1.5), 10 + (i // 3) * (high + 1.5)
        if key == "<":
            c.button(x, y, wide, high, "digit", "<", icon="backspace", pic=7)
        elif key == ">":
            c.button(x, y, wide, high, "sure", window.get("id", 0), text="OK", size=4.6, on=count > 0, enabled=count > 0)
        else:
            c.button(x, y, wide, high, "digit", key, text=key, size=6.5)


def _keys(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    c.veil()
    c.touch(0, 0, c.w, c.h, "stay", press=False)
    wide_all = min(c.w - 3, 130)
    high = min(11.5, (c.h - 30) / 4)
    height = 28 + 4 * (high + 1)
    c = c.part((c.w - wide_all) / 2, max(1.5, (c.h - height) / 2), wide_all, height)
    c.box(0, 0, c.w, c.h, 3, line=0.6)
    c.text(4, 2.5, c.w - 18, 8, window["title"], 4.2, bold=True)
    c.icon("x", c.w - 10, 3, 6.5)
    c.touch(c.w - 13, 0, 13, 12, "close", press=False)
    c.box(3, 12, c.w - 6, 11, 1.8, line=0.35)
    shown = window["typed"]
    while shown and c.width(shown + "|", 4.6, False) > c.w - 12:
        shown = shown[1:]
    c.text(5, 12, c.w - 10, 11, shown + "|", 4.6)
    c = c.part(2, 25, c.w - 4, c.h - 26)
    unit = c.w / 10
    for r, row in enumerate(KEYS[window["keys"]]):
        left = (10 - len(row)) / 2 if r < 2 else 1.5
        for i, key in enumerate(row):
            c.button((left + i) * unit + 0.3, r * (high + 1), unit - 0.6, high, "key", key, text=key, size=4.8)
    y = 2 * (high + 1)
    other = {"abc": "ABC", "ABC": "abc", "123": "abc"}[window["keys"]]
    c.button(0.3, y, 1.5 * unit - 0.6, high, "keys", other, icon="up" if window["keys"] != "123" else "", text="abc" if window["keys"] == "123" else "", on=window["keys"] == "ABC", pic=5, size=3.6)
    c.button(8.5 * unit + 0.3, y, 1.5 * unit - 0.6, high, "key", "<", icon="backspace", pic=6)
    y = 3 * (high + 1)
    c.button(0.3, y, 2 * unit - 0.6, high, "keys", "123" if window["keys"] != "123" else "abc", text="123" if window["keys"] != "123" else "abc", size=3.8)
    c.button(2 * unit + 0.3, y, 5 * unit - 0.6, high, "key", " ", text="space", size=3.6)
    ready = bool(window["typed"].strip()) or bool(window.get("empty"))
    c.button(7 * unit + 0.3, y, 3 * unit - 0.6, high, "sure", text=window.get("yes", "Add"), on=ready, enabled=ready, size=4)


WHITES = (("Warm", 2700), ("Neutral", 4000), ("Cool", 6000))


def _device(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    thing = facts.things.get(window["entity"])
    if thing is None:
        c = _frame(c, 84, 34, "Not available")
        c.text(0, 0, c.w, 8, window["entity"], 3.6)
        return
    if thing.domain != "light":
        kind = WINDOW_CARDS[thing.domain]
        c = _frame(c, 84, 84 if kind == "climate" and len(thing.attributes.get("hvac_modes") or ()) > 1 else 56 if kind in ("media", "climate") else 44, thing.name)
        if kind == "climate":
            views.thermostat(c, {"id": "window", "kind": kind, "entities": [thing.id], "options": {"name": thing.text}}, facts, View())
            return
        DRAW[kind](c, {"id": "window", "kind": kind, "entities": [thing.id], "options": {"name": thing.text}}, facts, View())
        return
    kelvin = thing.dims and "color_temp" in (thing.attributes.get("supported_color_modes") or ())
    c = _frame(c, 88, 33 + (20 if thing.dims else 0) + (20 if kelvin else 0), thing.name)
    wide = (c.w - 1.5) / 2
    c.button(0, 0, wide, 14, "level", thing.id, 0, icon="off", text="Off", on=not thing.level, size=4)
    c.button(wide + 1.5, 0, wide, 14, "level", thing.id, 100, icon="bright", text="On" if not thing.dims else "Full", on=thing.level == 100, size=4)
    y = 14.0
    if thing.dims:
        c.text(0, y + 0.8, c.w, 5, f"Brightness: {thing.text}", 3.4, color=DARK)
        levels(c, y + 6, 13, thing)
        y += 20
    if kelvin:
        c.text(0, y + 0.8, c.w, 5, "Colour of the light", 3.4, color=DARK)
        now = thing.attributes.get("color_temp_kelvin") if thing.on else None
        near = min(WHITES, key=lambda white: abs(white[1] - now))[1] if isinstance(now, (int, float)) else 0
        third = (c.w - 3) / 3
        for i, (name, value) in enumerate(WHITES):
            c.button(i * (third + 1.5), y + 6, third, 12, "white", thing.id, value, text=name, on=near == value, size=3.8)


def _faults(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    bad = faults(window["entities"], facts)
    fit = max(1, int((c.h - 24) / 8.4))
    c = _frame(c, 84, 18 + max(1, min(len(bad), fit)) * 8.4, "To check" if bad else "All good")
    if len(bad) > fit:
        fit = max(1, fit - 1)
        c.text(0, fit * 8.4, c.w, 8.4, f"and {len(bad) - fit} more", 3.6, color=DARK)
    for i, (thing, text) in enumerate(bad[:fit]):
        c.text(0, i * 8.4, c.w * 0.66, 8.4, thing.name, 3.8, bold=True)
        c.text(c.w * 0.66, i * 8.4, c.w * 0.34, 8.4, text.capitalize(), 3.6, align="r")


def _note(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    c = _frame(c, 80, 36, window["title"])
    c.lines(0, 0, c.w, window["text"], 3.8, 3, align="l")


def _item(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    """One line of a list: its text, its note, and the way to delete it."""
    thing = facts.things.get(window["entity"])
    item = next((one for one in facts.lists.get(window["entity"]) or () if one.id == window["item"]), None)
    if thing is None or item is None:
        _note(c, {"title": "It is gone", "text": "Somebody deleted it meanwhile."}, facts)
        return
    able = int(thing.attributes.get("supported_features") or 0)
    lines = [("rename", "pen", item.text, "")] * bool(able & 4) + [("annotate", "list", item.note or "Add a note", "Note")] * bool(able & 4 and able & 64)
    c = _frame(c, 84, 18 + 12.5 * (len(lines) + bool(able & 2)), thing.name)
    y = 0.0
    for action, icon, text, _ in lines:
        c.box(0, y, c.w, 11, 1.8, line=0.35)
        c.icon(icon, c.w - 7.5, y + 3, 5)
        c.text(2.5, y, c.w - 11, 11, text, 4, bold=action == "rename")
        c.touch(0, y, c.w, 11, action, window["entity"], item.id, r=1.8)
        y += 12.5
    if able & 2:
        c.button(0, y, c.w, 11, "delete", window["entity"], item.id, icon="trash", text="Delete", size=4)


def _more(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    """What can be done with everything that is crossed off."""
    done = sum(one.done for one in facts.lists.get(window["entity"]) or ())
    c = _frame(c, 84, 43, "Crossed off")
    c.button(0, 0, c.w, 11, "undo_all", window["entity"], icon="undo", text=f"Put all {done} back" if done > 1 else "Put it back", size=4, enabled=done > 0)
    c.button(0, 12.5, c.w, 11, "clean", window["entity"], icon="trash", text=f"Delete all {done}" if done > 1 else "Delete it", size=4, enabled=done > 0)


def _calendars(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    """Which calendars this reader shows."""
    fit = max(1, int((min(c.h - 5, 110) - 24) / 11))
    shown = window["entities"][:fit]
    c = _frame(c, 84, 24 + 11 * len(shown), "Calendars")
    c.text(0, -2, c.w, 5, "Shown on this reader", 3.4, color=DARK)
    for i, entity in enumerate(shown):
        y, on = 5 + i * 11, entity not in facts.off
        c.text(0, y, c.w - 18, 10, facts.things[entity].name if entity in facts.things else entity, 4, bold=True)
        c.box(c.w - 14, y + 1.5, 14, 7, 3.5, line=0.4, fill=INK if on else PAPER)
        c.box(c.w - 6.2 if on else c.w - 12.8, y + 2.5, 5, 5, 2.5, line=0.3, fill=PAPER if on else INK)
        c.touch(0, y, c.w, 10, "hide", entity, press=False)


USUAL_EVENTS = ("Dentist", "Doctor", "Birthday", "Guests", "School", "Trip")
LONG = ((30, "30 min"), (60, "1 h"), (120, "2 h"), (0, "All day"))


def _event(c: Canvas, window: dict[str, Any], facts: Facts) -> None:
    """A new event: what, when, how long and in which calendar."""
    day, high, gap = date.fromisoformat(window["day"]), 9.2, 1.3
    calendars = [facts.things[one] for one in window["entities"] if one in facts.things]
    several = len(calendars) > 1
    c = _frame(c, 86, 17.5 + 5 + 11.3 + 4 * (high + gap) + (high + gap if several else 0) + high + 2, "New event")
    c.text(0, -2, c.w, 5, f"{day:%A, %B} {day.day}", 3.6, color=DARK)
    y = 5.0
    c.box(0, y, c.w, 10, 1.8, line=0.35)
    c.text(2.5, y, c.w - 5, 10, window["title_"] or "What is it?", 4.2, bold=bool(window["title_"]), color=INK if window["title_"] else DARK)
    c.touch(0, y, c.w, 10, "event_name", r=1.8)
    y += 10 + gap
    third = (c.w - 2 * gap) / 3
    for i, name in enumerate(USUAL_EVENTS):
        c.button((i % 3) * (third + gap), y + (i // 3) * (high + gap), third, high, "event_set", "title_", name, text=name, on=window["title_"] == name, size=3.5)
    y += 2 * (high + gap)
    timed, half = window["long"] > 0, (c.w - 3) / 2
    for i, (key, step, most) in enumerate((("hour", 1, 24), ("minute", 5, 60))):
        x, value = i * (half + 3), window[key]
        c.button(x, y, 11, high, "event_set", key, (value - step) % most, text="−", size=6, enabled=timed)
        text = f"{value:02d}" if key == "minute" or facts.clock24 else f"{value % 12 or 12} {'AM' if value < 12 else 'PM'}"
        c.text(x + 11, y, half - 22, high, text, 5 if len(text) < 4 else 3.8, bold=True, align="c", color=INK if timed else GREY)
        c.button(x + half - 11, y, 11, high, "event_set", key, (value + step) % most, text="+", size=6, enabled=timed)
    y += high + gap
    quarter = (c.w - 3 * gap) / 4
    for i, (minutes, text) in enumerate(LONG):
        c.button(i * (quarter + gap), y, quarter, high, "event_set", "long", minutes, text=text, on=window["long"] == minutes, size=3.4)
    y += high + gap
    if several:
        count = min(3, len(calendars))
        at = next((i for i, one in enumerate(calendars) if one.id == window["entity"]), 0)
        first = at // count * count
        more = len(calendars) > count
        wide = (c.w - gap * (count - 1) - (10 if more else 0)) / count
        for i, one in enumerate(calendars[first : first + count]):
            c.button(i * (wide + gap), y, wide, high, "event_set", "entity", one.id, text=one.name, on=one.id == window["entity"], size=3.5)
        if more:
            c.button(c.w - 9, y, 9, high, "event_set", "entity", calendars[(first + count) % len(calendars) if first + count < len(calendars) else 0].id, icon="next", pic=4)
        y += high + gap
    c.button(0, y + 0.5, c.w, high + 1.5, "event_add", text="Add to the calendar", on=bool(window["title_"]), enabled=bool(window["title_"]), size=4.2)


WINDOWS = {"sure": _sure, "pin": _pin, "keys": _keys, "device": _device, "faults": _faults, "note": _note, "item": _item, "more": _more, "calendars": _calendars, "event": _event}


def present(layout: dict[str, Any], state: State) -> list[dict[str, Any]]:
    """Return the cards that a reader shows now."""
    return state.made if state.area else cards_of(layout, state.tab)


def cards_of(layout: dict[str, Any], tab: int) -> list[dict[str, Any]]:
    """Return the cards of a tab; sections first, they lie under the others."""
    cards = layout["tabs"][min(tab, len(layout["tabs"]) - 1)]["cards"]
    return sorted((card for card in cards if card["kind"] != "slot"), key=lambda card: card["kind"] != "section")


def names(layout: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Return name and icon of every page."""
    return {tab["id"]: (tab["name"], tab["icon"]) for tab in layout["tabs"]}


def in_time(layout: dict[str, Any], facts: Facts) -> None:
    """Let a dashboard have its own way to write the time; without one it is that of the country."""
    if "clock" in layout:
        facts.clock24 = layout["clock"] == "24"
    if "week" in layout:
        facts.sunday_first = layout["week"] == "sunday"


def _coded(c: Canvas, sheet: Any, x: float, y: float, unit: float, icons: dict[str, str], *, faint: bool = False) -> None:
    """Draw what the code of a page or a card asked for. x, y: its place in pixels; unit: pixels in one of its units."""
    c.coded = True
    paint(c.image, sheet.shapes, x=x, y=y, scale=unit, icons=icons, faint=faint)
    for touch in () if faint else sheet.touches:
        action = ("code", touch.actions)
        for place, r, press in ((touch, 0, False), (touch.box, 0, True)) if touch.box else ((touch, 0, False),):
            if press:
                left, top, wide, high, r = place
            else:
                left, top, wide, high = place.x, place.y, place.w, place.h
            a, b = round(x + left * unit), round(y + top * unit)
            area = Area(name_of(action), a, b, round(x + (left + wide) * unit) - a, round(y + (top + high) * unit) - b, round(min(r, wide / 2, high / 2) * unit), press, action)
            if press and c.areas and (last := c.areas[-1]).action is action and (last.x, last.y, last.w, last.h) == (area.x, area.y, area.w, area.h):
                c.areas.pop()  # the button is the whole place
            c.areas.append(area)


def _menu(c: Canvas, sheet: Any, size: tuple[float, float], barred: str, icons: dict[str, str], *, faint: bool) -> None:
    """Draw the menu that a dashboard brings, at the edge of a screen of any form and not higher than the place that is kept for it."""
    wide, high = size
    ends = [touch.y + touch.h if barred == "top" else high - touch.y for touch in sheet.touches]
    unit = min(c.w * c.scale / wide, (BAR + 1) * c.scale / max([*ends, 1]))
    _coded(c, sheet, (c.w * c.scale - wide * unit) / 2, 0 if barred == "top" else c.h * c.scale - high * unit, unit, icons, faint=faint)


def _broken(c: Canvas, text: str) -> None:
    """Show what is wrong with a piece of code, in its own place."""
    c.box(0, 0, c.w, c.h, 2, line=0.4, edge=INK)
    if c.h > 24 and c.w > 40:
        c.icon("code", (c.w - 8) / 2, min(c.h * 0.15, 20), 8)
        c.lines(3, min(c.h * 0.15, 20) + 11, c.w - 6, f"This code does not work. In {text}" if text.startswith("line") else f"This code does not work. {text}", 3.6, 7)
    else:
        c.text(1, 0, c.w - 2, c.h, text, min(3.4, c.h * 0.7), bold=True)


def _strip(c: Canvas, text: str) -> None:
    """Show a message at the bottom for a few seconds."""
    c.box(0, c.h - BAR, c.w, BAR, fill=INK)
    c.icon("alert", 3, c.h - BAR + 3, 6.5, PAPER)
    c.text(12, c.h - BAR, c.w - 15, BAR, text, 4, bold=True, color=PAPER)
    c.touch(0, c.h - BAR, c.w, BAR, "code", [{"do": "hush"}], press=False)


def compose(layout: dict[str, Any], screen: Screen, facts: Facts, state: State) -> Canvas:
    """Draw a page as the reader shows it."""
    width, height = screen.size
    c = Canvas(width, height, screen.scale)
    left, top, wide, high = screen.area(bar_of(layout))
    in_time(layout, facts)
    cards, view, tab = present(layout, state), state.view, layout["tabs"][min(state.tab, len(layout["tabs"]) - 1)]
    view.back, view.title = bool(state.area or tab.get("hidden")), tab["name"]
    view.names = names(layout)
    wide_, high_ = design(layout, screen)
    unit = min(screen.width / wide_, screen.height / high_)
    at, down, icons = (screen.width - wide_ * unit) / 2, (screen.height - high_ * unit) / 2, layout.get("code", {}).get("icons", {})
    sheets, coded = state.sheets, "code" in tab and not state.area
    barred = bar_of(layout) if not (coded and tab.get("full")) else None
    over = sheets.get("window") if state.window and state.window["kind"] == "code" else None
    if coded and (sheet := sheets.get("page")):
        if sheet.error:
            _broken(c.part(3, 3, width - 6, height - 6 - (BAR if barred else 0)), sheet.error)
        else:
            _coded(c, sheet, at, down + (BAR * screen.scale if barred == "top" else 0), unit, icons, faint=over is not None)
    elif not cards and not coded:
        _empty(c.part(0, BAR if bar_of(layout) == "top" else 0, width, height - (BAR if bar_of(layout) else 0)), facts)
    own = bool(cards) and all(card["kind"] == "code" for card in cards) and (not barred or "menu" in sheets)
    for card in cards:
        part = c.part(*(place_of(card, layout, screen) if card["kind"] == "code" else (left + card["x"] * wide, top + card["y"] * high, card["w"] * wide, card["h"] * high)))
        draw_card(part, card, facts, view, high)
        if card["kind"] == "code" and (sheet := sheets.get(card["id"])):
            if sheet.error:
                _broken(part.part(0.8, 0.8, part.w - 1.6, part.h - 1.6), sheet.error)
            else:
                _coded(c, sheet, part.x * screen.scale, part.y * screen.scale, unit, icons, faint=over is not None and own)
    if state.area and len(cards) == 1:
        c.lines(8, height * 0.3, width - 16, "There is nothing in this room yet. Give your devices this area in Home Assistant, and they appear here.", 3.8, 4, color=DARK)
    if barred and (sheet := sheets.get("menu")):
        if sheet.error:
            _broken(c.part(0, 0 if barred == "top" else height - BAR, width, BAR), sheet.error)
        else:
            _menu(c, sheet, (wide_, high_), barred, icons, faint=over is not None and own)
    elif barred:
        tab_bar(c, layout, state.trail[0][0] if state.trail else state.tab)
    if over:
        if not coded and not own:
            c.veil()
        c.areas.clear()
        if over.error:
            _broken(c.part(5, height / 2 - 30, width - 10, 60), over.error)
            c.touch(0, 0, width, height, "close", press=False)
        else:
            _coded(c, over, at, down, unit, icons)
    elif state.window and state.window["kind"] != "code":
        c.areas.clear()  # what lies under a window cannot be pressed
        WINDOWS[state.window["kind"]](c, state.window, facts)
    if state.said:
        _strip(c, state.said)
    return c


def _empty(c: Canvas, facts: Facts) -> None:
    """The page before anything is on it."""
    text = facts.time(facts.now)
    size = min(c.h * 0.3, c.w * 0.9 / (c.width(text, 10) / 10))
    middle = c.h * 0.4
    c.text(0, middle - size * 0.8, c.w, size * 0.8, text, size, bold=True, align="c")
    c.text(0, middle + 2, c.w, 7, "Connected to Home Assistant", 4.6, bold=True, align="c")
    c.lines(6, middle + 10, c.w - 12, "Open Stillpanel in the sidebar of Home Assistant and put your first card here.", 3.8, 4, color=DARK)


def message(screen: Screen, title: str, text: str, big: str = "") -> Canvas:
    """A page with only a few words, such as the pairing code."""
    width, height = screen.size
    c = Canvas(width, height, screen.scale)
    size = min(16.0, width / 6) if big else 0
    y = height / 2 - (size * 1.4 + 26) / 2
    y += c.lines(6, y, width - 12, title, 5.4, 3, bold=True) + 2
    if big:
        c.text(0, y, width, size * 1.2, big, size, bold=True, align="c")
        y += size * 1.2 + 3
    c.lines(8, y, width - 16, text, 3.8, 5, color=DARK)
    return c


__all__ = ["FINGER", "State", "compose", "message"]
