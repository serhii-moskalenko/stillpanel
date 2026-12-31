"""What a page is made of: the kinds of cards, the squares of the screen and the checks of a saved layout.

Nothing here needs Home Assistant. A layout is plain JSON:

    {"tabs": [{"id", "name", "icon", "hidden", "cards": [card, ...]}], "bar": "bottom" | "top", "labels": "both" | "name" | "icon",
     "position": "up" | "side", "clock": "24" | "12", "week": "monday" | "sunday"}   the last two are optional

    card: {"id", "kind", "x", "y", "w", "h", "entities": ["light.hall"], "options": {"look": "levels", ...}}

A hidden tab is a page: it is not in the tab bar, a card with the option "goto" opens it and its card "back" leads back.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

BAR = 12.5
"""Height of the tab bar, mm."""
EDGE = 1.5
"""Free edge of the screen, mm."""
TABS = 8
PAGES = 60
"""Pages that are not in the tab bar."""
BOARDS = 12
"""Dashboards that a reader can keep."""
CARDS = 60

ACTORS = ("light", "switch", "fan", "input_boolean", "humidifier", "siren")
"""Domains that a tap turns on and off."""
SHOWN = (*ACTORS, "sensor", "binary_sensor", "cover", "lock", "climate", "vacuum", "media_player", "person", "input_number", "number", "input_select", "select", "alarm_control_panel", "valve", "water_heater", "sun", "update")
CHOOSE = ("select", "input_select")
"""Domains that a tap moves on to the next choice."""
RUN = ("scene", "script", "button", "input_button", "automation")


@dataclass(frozen=True)
class Kind:
    """One kind of card."""

    name: str
    group: str
    icon: str
    hint: str
    size: tuple[int, int]
    least: tuple[int, int]
    domains: tuple[str, ...] = ()
    many: bool = False
    room: bool = False
    looks: dict[str, str] = field(default_factory=dict)
    free: bool = False
    """It can do without a device."""
    goes: bool = False
    """It can open a page."""

    def public(self) -> dict[str, Any]:
        """Return the kind as the editor reads it."""
        return {"name": self.name, "group": self.group, "icon": self.icon, "hint": self.hint, "size": self.size, "least": self.least, "domains": self.domains, "many": self.many, "room": self.room, "looks": self.looks, "free": self.free, "goes": self.goes}


GROUPS = ("Time", "Home", "Information", "Layout")
KINDS: dict[str, Kind] = {
    "clock": Kind("Clock", "Time", "clk", "Digital, with date or with hands", (12, 4), (4, 2), looks={"digital": "Digital", "date": "With date", "analog": "Hands"}, goes=True),
    "date": Kind("Date", "Time", "cal", "Day, weekday, month", (4, 4), (3, 2), goes=True),
    "agenda": Kind("Calendar", "Time", "cal", "Events of the calendars you choose", (12, 5), (6, 2), ("calendar",), many=True, looks={"agenda": "Next events", "month": "Month", "planner": "Month to use"}, goes=True),
    "weather": Kind("Weather", "Time", "w_partly", "Now or the next days", (6, 4), (4, 2), ("weather",), looks={"now": "Now", "days": "Next days", "full": "Everything"}, goes=True),
    "light": Kind("Light", "Home", "bright", "Brightness in steps", (12, 3), (3, 2), ("light",), looks={"levels": "Levels", "modes": "Off, dim, bright", "tile": "On and off"}),
    "tile": Kind("Switch or device", "Home", "plug", "Any device: name and state, a tap switches it", (6, 2), (3, 2), SHOWN, goes=True),
    "room": Kind("Room", "Home", "sofa", "Its lamps and temperature; a tap on the name opens it", (12, 3), (8, 2), ("light", "switch", "fan", "input_boolean", "sensor"), many=True, room=True, looks={"list": "Lamps on and off", "levels": "Lamps in steps", "modes": "Only the buttons"}, free=True, goes=True),
    "climate": Kind("Thermostat", "Home", "temp", "Temperature, warmer, cooler, and its modes", (12, 3), (6, 2), ("climate",), looks={"small": "Short", "full": "With modes"}, goes=True),
    "cover": Kind("Blinds or door", "Home", "window", "Open, stop, close", (12, 3), (6, 3), ("cover",)),
    "lock": Kind("Lock", "Home", "lock", "Asks before it unlocks", (6, 2), (4, 2), ("lock",)),
    "action": Kind("Button", "Home", "play", "Runs a scene or a script", (4, 2), (2, 2), RUN),
    "vacuum": Kind("Vacuum", "Home", "vac", "Start, pause, go home", (12, 3), (6, 3), ("vacuum",)),
    "media": Kind("Music", "Home", "music", "What plays, and the controls", (12, 4), (6, 3), ("media_player",)),
    "list": Kind("List", "Information", "list", "A to-do or shopping list, to tick and to add", (12, 7), (5, 4), ("todo",), looks={"simple": "Simple", "dates": "By date"}, goes=True),
    "sensor": Kind("Sensor", "Information", "drop", "One value, large", (4, 3), (3, 2), ("sensor", "binary_sensor", "input_number", "number"), goes=True),
    "graph": Kind("Graph", "Information", "graph", "The last day or week", (12, 5), (6, 4), ("sensor", "input_number", "number"), many=True, looks={"day": "Day", "week": "Week", "both": "Day or week"}, goes=True),
    "status": Kind("House check", "Information", "ok", "“All good”, or what is open", (6, 2), (4, 2), ("binary_sensor", "lock", "cover", "sensor"), many=True, looks={"short": "One line", "list": "List"}, goes=True),
    "bars": Kind("Batteries", "Information", "bat", "Many of them, the lowest first", (12, 8), (6, 4), ("sensor",), many=True, goes=True),
    "log": Kind("Last 24 hours", "Information", "clk", "When doors, locks and lamps changed", (12, 8), (6, 4), ("binary_sensor", "lock", "cover", *ACTORS, "person", "input_select", "select"), many=True, goes=True),
    "page": Kind("Page button", "Layout", "rooms", "Opens a page or a room, and tells how things are there", (6, 4), (3, 2), tuple(dict.fromkeys((*SHOWN, "weather", "todo", "calendar"))), many=True, free=True, goes=True),
    "back": Kind("Page title", "Layout", "prev", "The name of the page, with the way back", (12, 2), (6, 2), ("sensor",), many=True, free=True, goes=True),
    "screen": Kind("Screen light", "Layout", "sun", "Brightness of the reader itself, by hand or with the sun", (12, 10), (10, 9)),
    "text": Kind("Text", "Layout", "pen", "Your own words", (12, 2), (2, 1), goes=True),
    "line": Kind("Line", "Layout", "rule", "A thin divider", (12, 1), (2, 1)),
    "section": Kind("Section", "Layout", "layers", "A named frame for cards that belong together", (12, 6), (4, 3), looks={"frame": "Frame", "line": "Line under the title", "black": "Black title"}),
    "code": Kind("Custom code", "Layout", "code", "Anything you or an AI can write: it draws and switches what you want", (6, 4), (1, 1)),
    "slot": Kind("Empty place", "", "plus", "A place to fill later", (4, 3), (1, 1)),
}


@dataclass(frozen=True)
class Screen:
    """A screen as it is looked at, so already turned when it lies on its side."""

    width: int
    height: int
    dpi: float

    @property
    def scale(self) -> float:
        """Pixels in a millimetre."""
        return self.dpi / 25.4

    @property
    def size(self) -> tuple[float, float]:
        """Width and height in millimetres."""
        return self.width / self.scale, self.height / self.scale

    @property
    def grid(self) -> tuple[int, int]:
        """Columns and rows. A 6-inch reader has 12 by 16, a large one more squares of the same size for a finger."""
        width, height = self.size
        short = min(width, height)
        across = 2 * max(2, int(short // 14)) if short < 80 else 12 if short < 120 else 18 if short < 150 else 24 if short < 230 else 36
        along = max(4, round(max(width, height) / (short / across)))
        return (across, along) if width <= height else (along, across)

    def area(self, bar: str | None) -> tuple[float, float, float, float]:
        """Return x and y of the first square and the size of one, in mm. bar: where the tab bar is, None without one."""
        width, height = self.size
        columns, rows = self.grid
        taken = BAR if bar else 0
        return EDGE, EDGE + (BAR if bar == "top" else 0), (width - 2 * EDGE) / columns, (height - 2 * EDGE - taken) / rows

    def turned(self) -> Screen:
        """Return the same screen on its side."""
        return Screen(self.height, self.width, self.dpi)


def screen_for(device: dict[str, Any], position: str) -> Screen:
    """Return the screen of a device in the position of its layout. A browser turns by itself."""
    screen = Screen(device["width"], device["height"], device["dpi"])
    return screen.turned() if position == "side" and can_turn(device) else screen


def can_turn(device: dict[str, Any]) -> bool:
    """Tell whether Stillpanel turns the picture for this device."""
    return device.get("kind") != "browser"


def new_board(name: str, layout: dict[str, Any] | None = None, rev: int = 0) -> dict[str, Any]:
    """Return a dashboard: a layout with a name. A reader keeps several and shows one."""
    return {"name": name, "layout": layout or empty_layout(), "rev": rev}


def shown(panel: dict[str, Any]) -> dict[str, Any]:
    """Return the layout that a reader shows."""
    return panel["boards"][panel["shown"]]["layout"]


def empty_layout() -> dict[str, Any]:
    """Return a layout with one empty page."""
    return {"tabs": [{"id": "home", "name": "Home", "icon": "home", "cards": []}], "bar": "bottom", "labels": "both", "position": "up"}


class LayoutError(ValueError):
    """A layout that cannot be saved; the text is for the person at the editor."""


def _one_of(value: Any, allowed: tuple[str, ...], usual: str) -> str:
    return value if value in allowed else usual


def _words(value: Any, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


_ID = re.compile(r"[A-Za-z0-9_-]{1,24}")
_ENTITY = re.compile(r"[a-z0-9_]{1,64}\.[a-z0-9_]{1,190}")


RUNS = ("run_off", "run_dim", "run_bright")
"""What the three buttons of a room start instead of only switching its lamps."""


CODE = 100_000
"""The longest code of one page, in letters."""
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}")
RESERVED = frozenset(("W", "H", "w", "h", "page", "card", "typed", "reader", "INK", "SOFT", "EDGE", "RULE", "PAPER"))
_ICON = re.compile(r'(?:\s*<(?:path|circle|rect)\s[^<>]*/?>)+\s*')


def _code(raw: Any, name: str) -> str:
    if not isinstance(raw, str):
        raise LayoutError(f"The code of “{name}” is no text.")
    if len(raw) > CODE:
        raise LayoutError(f"The code of “{name}” is too long.")
    return "\n".join(line.rstrip() for line in raw.replace("\t", "  ").splitlines()).strip("\n")


def _data(raw: Any, name: str, deep: int = 0) -> Any:
    """Return simple data as it can be saved."""
    if raw is None or type(raw) in (bool, int, float, str):
        return raw
    if deep < 40 and isinstance(raw, list):
        return [_data(one, name, deep + 1) for one in raw]
    if deep < 40 and isinstance(raw, dict):
        return {str(key): _data(one, name, deep + 1) for key, one in raw.items()}
    raise LayoutError(f"“{name}” holds something that cannot be saved: {str(raw)[:40]}. Put it in quotes.")


def _named(raw: Any, name: str) -> dict[str, Any]:
    """Return variables: names and their first values."""
    if not isinstance(raw, dict):
        raise LayoutError(f"The variables of {name} must be names with values.")
    for key in raw:
        if not isinstance(key, str) or not NAME.fullmatch(key) or key in RESERVED:
            raise LayoutError(f"“{str(key)[:40]}” cannot be the name of a variable.")
    return _data(raw, f"vars of {name}")


FIELDS = ("text", "number", "switch", "choice", "entity", "entities", "icon", "page")
"""What a widget of a dashboard can ask for."""


def _field(raw: Any, name: str) -> dict[str, Any]:
    """Return one thing that a widget asks for."""
    raw = raw if isinstance(raw, dict) else {"default": raw}
    kind = raw.get("type", "text")
    if kind not in FIELDS:
        raise LayoutError(f"{name}: the type of a field is one of {', '.join(FIELDS)}, not {str(kind)[:30]}.")
    out: dict[str, Any] = {"type": kind, "name": _words(raw.get("name"), 30)}
    if kind == "choice":
        options = raw.get("options")
        if isinstance(options, list):
            options = {str(one): str(one) for one in options}
        if not isinstance(options, dict) or not options or len(options) > 100:
            raise LayoutError(f"{name}: a choice needs “options:”, a list or values with their names.")
        out["options"] = {str(key)[:80]: _words(one, 40) or str(key)[:40] for key, one in options.items()}
    if kind in ("entity", "entities") and raw.get("domains"):
        domains = raw["domains"] if isinstance(raw["domains"], list) else [raw["domains"]]
        out["domains"] = [str(one)[:64] for one in domains][:40]
    out["default"] = _value(raw.get("default"), out, name)
    return out


def _value(raw: Any, field: dict[str, Any], name: str) -> Any:
    """Return what a card gives to a field of its widget, in the form the code can rely on."""
    kind = field["type"]
    if kind == "switch":
        return raw is True
    if kind == "number":
        return raw if type(raw) in (int, float) else 0
    if kind == "entities":
        rows = raw if isinstance(raw, list) else [raw] if raw else []
        if not all(isinstance(one, str) and _ENTITY.fullmatch(one) for one in rows):
            raise LayoutError(f"{name}: “{str(raw)[:60]}” are no devices.")
        return rows[:40]
    text = "" if raw is None else str(raw)[:200]
    if kind == "entity" and text and not _ENTITY.fullmatch(text):
        raise LayoutError(f"{name}: “{text[:60]}” is no device.")
    if kind == "choice" and text not in field["options"]:
        return next(iter(field["options"]))
    return text


def _pair(raw: Any, usual: tuple[int, int]) -> list[int]:
    return list(raw) if isinstance(raw, list) and len(raw) == 2 and all(type(n) is int and 1 <= n <= 60 for n in raw) else list(usual)


def _widgets(raw: Any) -> dict[str, Any]:
    """Return the cards that a dashboard brings itself: drawn by code, with fields that everybody can fill in."""
    if not isinstance(raw, dict) or len(raw) > 100:
        raise LayoutError("The widgets are names, each with its code.")
    out = {}
    for key, one in raw.items():
        name = f"The widget “{str(key)[:24]}”"
        if not isinstance(key, str) or not _ID.fullmatch(key):
            raise LayoutError(f"{name} needs an id of letters, digits, - and _, at most 24.")
        if not isinstance(one, dict) or not one.get("code"):
            raise LayoutError(f"{name} needs code.")
        for word in one:
            if word not in ("name", "icon", "hint", "size", "least", "fields", "code"):
                raise LayoutError(f"{name}: “{str(word)[:40]}” is not known here. Known are name, icon, hint, size, least, fields, code.")
        fields = one.get("fields") or {}
        if not isinstance(fields, dict) or not all(isinstance(field, str) and NAME.fullmatch(field) and field not in RESERVED for field in fields):
            raise LayoutError(f"{name}: a field has a name of letters that is not used by Stillpanel.")
        size = _pair(one.get("size"), (6, 4))
        out[key] = {
            "name": _words(one.get("name"), 30) or key,
            "icon": str(one.get("icon") or "code")[:40],
            "hint": _words(one.get("hint"), 80),
            "size": size,
            "least": [min(a, b) for a, b in zip(_pair(one.get("least"), (2, 1)), size, strict=True)],
            **({"fields": {field: _field(about, f"{name}, {field}") for field, about in fields.items()}} if fields else {}),
            "code": _code(one["code"], str(one.get("name") or key)),
        }
    return out


def _own(card: dict[str, Any], widgets: dict[str, Any]) -> None:
    """Check a card that shows a widget of the dashboard."""
    options = card["options"]
    if "widget" not in options:
        return
    if (widget := widgets.get(options["widget"])) is None:
        raise LayoutError(f"There is no widget “{options['widget']}” in this dashboard.")
    fields, given = widget.get("fields", {}), options.pop("with", {})
    if kept := {key: _value(given[key], field, f"A card “{widget['name']}”, {key}") for key, field in fields.items() if key in given}:
        options["with"] = kept


def _shared(raw: Any) -> dict[str, Any]:
    """Return what the code of all pages of a dashboard has in common."""
    raw, out = raw if isinstance(raw, dict) else {}, {}
    if raw.get("screen") is not None:
        screen = raw["screen"]
        if not isinstance(screen, list) or len(screen) != 2 or not all(type(n) is int and 100 <= n <= 5000 for n in screen):
            raise LayoutError("The screen of the code is its width and height, such as [758, 1024].")
        out["screen"] = list(screen)
    if raw.get("vars"):
        out["vars"] = _named(raw["vars"], "the dashboard")
    if icons := raw.get("icons"):
        if not isinstance(icons, dict) or len(icons) > 200 or not all(isinstance(key, str) and NAME.fullmatch(key) and isinstance(one, str) and len(one) < 4000 and _ICON.fullmatch(one) for key, one in icons.items()):
            raise LayoutError("An own icon has a name and the paths, circles or rects of an SVG of 24 by 24.")
        out["icons"] = dict(icons)
    if raw.get("shared"):
        out["shared"] = _code(raw["shared"], "shared")
    if raw.get("menu"):
        out["menu"] = _code(raw["menu"], "menu")
    if raw.get("widgets"):
        out["widgets"] = _widgets(raw["widgets"])
    if programs := raw.get("programs"):
        if not isinstance(programs, dict) or len(programs) > 100 or not all(isinstance(key, str) and NAME.fullmatch(key) for key in programs):
            raise LayoutError("A program has a name of letters, and the steps of a script.")
        out["programs"] = {key: _data(one if isinstance(one, list) else [one], f"program {key}") for key, one in programs.items()}
    return out


def _options(kind: str, raw: Any, icons: set[str]) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    looks = KINDS[kind].looks
    out: dict[str, Any] = {}
    if looks:
        out["look"] = _one_of(raw.get("look"), tuple(looks), next(iter(looks)))
    for key, most in (("name", 30), ("title", 30), ("text", 80), ("area", 80)):
        if key in raw and (text := _words(raw[key], most)):
            out[key] = text
    if raw.get("icon") in icons:
        out["icon"] = raw["icon"]
    if raw.get("box"):
        out["box"] = True
    if raw.get("ask") is True:
        out["ask"] = True
    if isinstance(raw.get("goto"), str) and _ID.fullmatch(raw["goto"]):
        out["goto"] = raw["goto"]
    if kind == "room":
        for key in RUNS:
            if isinstance(raw.get(key), str) and _ENTITY.fullmatch(raw[key]) and raw[key].split(".")[0] in RUN:
                out[key] = raw[key]
    if kind == "code":
        if raw.get("widget"):
            out["widget"] = str(raw["widget"])[:24]
            if isinstance(raw.get("with"), dict):
                out["with"] = raw["with"]
        else:
            out["code"] = _code(raw.get("code") or "", "a card")
        exact = raw.get("exact")
        if isinstance(exact, list) and len(exact) == 4 and all(type(n) is int and 0 <= n <= 5000 for n in exact) and exact[2] and exact[3]:
            out["exact"] = list(exact)
    for key, allowed in (("size", ("s", "m", "l")), ("align", ("left", "centre")), ("tap", ("switch", "open", "none"))):
        if raw.get(key) in allowed:
            out[key] = raw[key]
    return out


def _card(raw: Any, ids: set[str], icons: set[str], grid: tuple[int, int]) -> dict[str, Any]:
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        raise LayoutError("There is a card of an unknown kind.")
    kind = KINDS[raw["kind"]]
    card_id = raw.get("id")
    if not isinstance(card_id, str) or not _ID.fullmatch(card_id) or card_id in ids:
        raise LayoutError(f"The card “{kind.name}” has no id of its own.")
    ids.add(card_id)
    place = [raw.get(key) for key in "xywh"]
    if any(type(n) is not int for n in place):
        raise LayoutError(f"The card “{kind.name}” has no place.")
    x, y, w, h = place
    if x < 0 or y < 0 or w < 1 or h < 1 or x + w > grid[0] or y + h > grid[1]:
        raise LayoutError(f"The card “{kind.name}” does not fit on the screen.")
    if w < min(kind.least[0], grid[0]) or h < min(kind.least[1], grid[1]):
        raise LayoutError(f"The card “{kind.name}” is smaller than it can be.")
    entities = raw.get("entities") or []
    if not isinstance(entities, list) or len(entities) > (40 if kind.many else 1 if kind.domains else 0):
        raise LayoutError(f"The card “{kind.name}” has too many devices.")
    for entity in entities:
        if not isinstance(entity, str) or not _ENTITY.fullmatch(entity) or entity.split(".")[0] not in kind.domains:
            raise LayoutError(f"“{kind.name}” cannot show {str(entity)[:60]}.")
    return {"id": card_id, "kind": raw["kind"], "x": x, "y": y, "w": w, "h": h, "entities": list(dict.fromkeys(entities)), "options": _options(raw["kind"], raw.get("options"), icons)}


def touching(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Tell whether two cards share a square."""
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


def _within(card: dict[str, Any], section: dict[str, Any]) -> bool:
    top = section["y"] + (1 if section["options"].get("title") else 0)
    return section["x"] <= card["x"] and top <= card["y"] and card["x"] + card["w"] <= section["x"] + section["w"] and card["y"] + card["h"] <= section["y"] + section["h"]


def _check_places(cards: list[dict[str, Any]]) -> None:
    for i, a in enumerate(cards):
        for b in cards[i + 1 :]:
            if not touching(a, b):
                continue
            section, other = (a, b) if a["kind"] == "section" else (b, a)
            if section["kind"] != "section" or other["kind"] == "section" or not _within(other, section):
                raise LayoutError(f"“{KINDS[a['kind']].name}” and “{KINDS[b['kind']].name}” lie on each other.")


TIMES = {"clock": ("24", "12"), "week": ("monday", "sunday")}
"""How a dashboard writes the time, when it is not to follow the country of the home."""


def clean_layout(raw: Any, device: dict[str, Any], icons: set[str]) -> dict[str, Any]:
    """Return a checked copy of a layout with nothing in it that is not known. Raises LayoutError."""
    if not isinstance(raw, dict) or not isinstance(raw.get("tabs"), list) or not raw["tabs"]:
        raise LayoutError("The page is empty.")
    hidden = [isinstance(tab, dict) and (tab.get("hidden") is True or tab.get("window") is True) for tab in raw["tabs"]]
    if hidden[0]:
        raise LayoutError("The first page must be in the tab bar.")
    if hidden.count(False) > TABS:
        raise LayoutError(f"{TABS} tabs are the most that fit.")
    if hidden.count(True) > PAGES:
        raise LayoutError(f"{PAGES} pages besides the tabs are the most.")
    position = _one_of(raw.get("position"), ("up", "side"), "up") if can_turn(device) else "up"
    grid = screen_for(device, position).grid
    ids: set[str] = set()
    tabs = []
    for tab in raw["tabs"]:
        if not isinstance(tab, dict) or not isinstance(tab.get("cards", []), list) or len(tab.get("cards", [])) > CARDS:
            raise LayoutError("One of the tabs cannot be read.")
        tab_id = tab.get("id")
        if not isinstance(tab_id, str) or not _ID.fullmatch(tab_id) or tab_id in ids:
            raise LayoutError("One of the tabs has no id of its own.")
        ids.add(tab_id)
        cards = [_card(card, ids, icons, grid) for card in tab.get("cards", [])]
        _check_places(cards)
        one = {"id": tab_id, "name": _words(tab.get("name"), 16) or "Tab", "icon": _one_of(tab.get("icon"), tuple(icons), "home"), "cards": cards}
        if tab.get("code") is not None:
            if cards:
                raise LayoutError(f"“{one['name']}” has cards and code. A page is made of one of them; use the card “{KINDS['code'].name}” to have both.")
            one["code"] = _code(tab["code"], one["name"])
        if tab.get("full") is True:
            one["full"] = True
        if tab.get("vars"):
            one["vars"] = _named(tab["vars"], f"“{one['name']}”")
        if tab.get("window") is True:
            if "code" not in one:
                raise LayoutError(f"The window “{one['name']}” needs code.")
            one["window"] = one["hidden"] = True
        elif tab.get("hidden") is True:
            if isinstance(tab.get("under"), str) and _ID.fullmatch(tab["under"]):
                one["under"] = tab["under"]
            if "code" not in one and not any(card["kind"] in ("back", "code") for card in cards):
                raise LayoutError(f"The page “{one['name']}” has no way back. Give it the card “{KINDS['back'].name}”.")
            one["hidden"] = True
        tabs.append(one)
    there = {tab["id"] for tab in tabs if not tab.get("window")}
    for tab in tabs:
        if tab.get("under") not in {one["id"] for one in tabs if not one.get("hidden")}:
            tab.pop("under", None)
    code = _shared(raw.get("code"))
    for tab in tabs:
        if twice := set(tab.get("vars", {})) & set(code.get("vars", {})):
            raise LayoutError(f"The variable “{min(twice)}” is one of “{tab['name']}” and of the whole dashboard. Give one another name.")
    for card in (card for tab in tabs for card in tab["cards"]):
        _own(card, code.get("widgets", {}))
        if card["options"].get("goto") not in there or not KINDS[card["kind"]].goes:
            card["options"].pop("goto", None)
    return {"tabs": tabs, "bar": _one_of(raw.get("bar"), ("bottom", "top"), "bottom"), "labels": _one_of(raw.get("labels"), ("both", "name", "icon"), "both"), "position": position, **{key: raw[key] for key, allowed in TIMES.items() if raw.get(key) in allowed}, **({"code": code} if code else {}), **_source(raw.get("source"))}


def _source(raw: Any) -> dict[str, Any]:
    """Return the text somebody wrote these pages with, with its notes. of: the pages it was right for, as the editor counts them."""
    if isinstance(raw, dict) and isinstance(raw.get("text"), str) and isinstance(raw.get("of"), str) and len(raw["text"]) < 2_000_000 and len(raw["of"]) < 40:
        return {"source": {"text": raw["text"], "of": raw["of"]}}
    return {}


def has_code(layout: dict[str, Any]) -> bool:
    """Tell whether a layout has code of its own: it can read and switch everything in the home."""
    return bool(layout.get("code")) or any("code" in tab or any(card["kind"] == "code" for card in tab["cards"]) for tab in layout["tabs"])


def design(layout: dict[str, Any], screen: Screen) -> tuple[float, float]:
    """Return the size in which the code of a layout is written: 758 wide, if it does not say another."""
    if found := layout.get("code", {}).get("screen"):
        return found[0], found[1]
    return 758, 758 * screen.height / screen.width


GAP = 0.5
"""What stays free around a widget of the dashboard in its squares, in mm."""


def place_of(card: dict[str, Any], layout: dict[str, Any], screen: Screen) -> tuple[float, float, float, float]:
    """Return where a card is drawn, in mm. A card of code can have an exact place in the size the code is written in, until somebody moves it."""
    if exact := card["options"].get("exact"):
        wide, high = design(layout, screen)
        a, b = screen.width / wide, screen.height / high
        if abs(a / b - 1) < 0.01 and exact[0] + exact[2] <= wide and exact[1] + exact[3] <= high:
            return exact[0] * a / screen.scale, exact[1] * a / screen.scale, exact[2] * a / screen.scale, exact[3] * a / screen.scale
    left, top, wide, high = screen.area(bar_of(layout))
    gap = GAP if card["options"].get("widget") else 0
    return left + card["x"] * wide + gap, top + card["y"] * high + gap, card["w"] * wide - 2 * gap, card["h"] * high - 2 * gap


def code_of(card: dict[str, Any], layout: dict[str, Any]) -> str:
    """Return the code that draws a card."""
    options = card["options"]
    return layout.get("code", {}).get("widgets", {}).get(options["widget"], {}).get("code", "") if options.get("widget") else options.get("code", "")


def bar_of(layout: dict[str, Any]) -> str | None:
    """Return where the tab bar is; one page has none."""
    return layout["bar"] if sum(not tab.get("hidden") for tab in layout["tabs"]) > 1 else None
