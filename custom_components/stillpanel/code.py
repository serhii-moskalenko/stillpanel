"""Pages and cards that are written as code: Home Assistant's own templates, with functions that draw and that switch.

A template runs in Home Assistant's sandbox. It draws nothing itself: every function adds a simple shape or a place to
touch to a sheet, and pen.py makes the picture. docs/CODE.md describes the language for people and for an AI.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time as clock_time, timedelta
import json
import logging
import math
import re
import time
from typing import TYPE_CHECKING, Any

import jinja2
from jinja2 import nodes
import voluptuous as vol

from homeassistant.components.recorder import get_instance, history as recorded, statistics
from homeassistant.core import HomeAssistant, State, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, TemplateError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.script import async_validate_actions_config
from homeassistant.helpers.template import Template
from homeassistant.helpers.template.states import TemplateState
from homeassistant.util import dt as dt_util

from . import light
from .icons import ICONS
from .model import LayoutError
from .pen import Shape

if TYPE_CHECKING:
    from .viewer import Viewer

_LOGGER = logging.getLogger(__name__)
SHAPES, TOUCHES = 3000, 500
RUN_S = 2.0
"""A page that takes longer than this is stopped: Home Assistant must go on."""
TEMPLATES = 200
"""So many pieces of code are kept ready to run."""
ANSWER_S = 20
KEPT = 200
BAD = ("unavailable", "unknown", "none", "")
COLORS = {"INK": 0x00, "SOFT": 0x44, "EDGE": 0x88, "RULE": 0xCC, "PAPER": 0xFF}
NAMED = {"black": 0x00, "dark": 0x44, "grey": 0x88, "gray": 0x88, "light": 0xCC, "white": 0xFF, **{key.lower(): value for key, value in COLORS.items()}}
TYPED = "\x00typed\x00"
"""Stands for what somebody types on the reader."""

# How wide letters are, in hundredths of the size, from the space on. The same on every computer, so a page never jumps.
_THIN = [int(n) for n in "28,28,35,56,56,89,67,19,33,33,39,58,28,33,28,28,56,56,56,56,56,56,56,56,56,56,28,28,58,58,58,56,102,67,67,72,72,67,61,78,72,28,50,67,56,83,72,78,67,78,72,67,61,72,67,94,67,67,61,28,28,28,47,56,33,56,56,50,56,56,28,56,56,22,22,50,22,83,56,56,56,56,33,50,28,56,50,72,50,50,50,33,26,33,58".split(",")]
_THICK = [int(n) for n in "28,33,47,56,56,89,72,24,33,33,39,58,28,33,28,28,56,56,56,56,56,56,56,56,56,56,33,33,58,58,58,61,98,72,72,72,72,67,61,78,72,28,56,72,61,83,72,78,67,78,72,67,61,72,67,94,67,67,61,33,28,33,58,56,33,56,61,56,61,56,33,61,61,28,28,56,28,89,61,61,61,61,39,56,33,61,56,78,56,56,50,39,28,39,58".split(",")]


class CodeError(LayoutError):
    """Code that does not work; the text says where and why."""

    page = ""
    """The id of the page, when it is known."""


def width(text: Any, size: float = 30, bold: bool = True) -> int:
    """Return how wide a text is."""
    table = _THICK if bold else _THIN
    return math.ceil(sum(table[ord(c) - 32] if 32 <= ord(c) < 127 else 40 if c == "°" else 65 for c in str(text)) * size / 100)


def short(text: Any, size: float, room: float, bold: bool = True) -> str:
    """Return a text that fits, with dots for what is left out."""
    text = str(text)
    if width(text, size, bold) <= room:
        return text
    while text and width(text + "…", size, bold) > room:
        text = text[:-1]
    return text.rstrip() + "…"


def grey(value: Any) -> int:
    """Return a grey for a name, for "44" or for "#444444"."""
    if type(value) is int:
        return min(255, max(0, value))
    text = str(value).strip().lower().lstrip("#")
    if text in NAMED:
        return NAMED[text]
    try:
        if len(text) == 6:
            r, g, b = (int(text[i : i + 2], 16) for i in (0, 2, 4))
            return round(0.299 * r + 0.587 * g + 0.114 * b)
        return int(text, 16) if len(text) == 2 else int(text * 2, 16) if len(text) == 1 else int(text[0] * 2, 16)
    except ValueError as err:
        raise CodeError(f"“{str(value)[:20]}” is not a grey. Write black, dark, grey, light, white or two digits from 00 to ff.") from err


def plain(value: Any, deep: int = 0) -> Any:
    """Return a value as simple data that can be kept."""
    if value is None or isinstance(value, (bool, int, float, str, datetime, date, clock_time, timedelta)):
        return str(value) if isinstance(value, str) else value
    if deep > 12:
        raise CodeError("A value has too many levels.")
    if isinstance(value, Mapping):
        return {str(key): plain(one, deep + 1) for key, one in value.items()}
    if isinstance(value, State):
        return value.state
    if isinstance(value, Iterable):
        return [plain(one, deep + 1) for one in value]
    return str(value)


def with_typed(value: Any, text: str) -> Any:
    """Return an action with what was typed in its place."""
    if isinstance(value, str):
        return text if value == TYPED else value.replace(TYPED, text)
    if isinstance(value, dict):
        return {key: with_typed(one, text) for key, one in value.items()}
    if isinstance(value, list):
        return [with_typed(one, text) for one in value]
    return value


# ---- slow data


@dataclass
class _Kept:
    value: Any
    until: float
    after: Any
    failed: bool = False


class Answers:
    """What services and the recorder answered, for all pages. A page asks, gets what is there and is drawn again when more comes."""

    def __init__(self, hass: HomeAssistant, tell: Callable[[str], None]) -> None:
        """Remember whom to tell about a new answer."""
        self.hass, self.tell = hass, tell
        self.kept: dict[str, _Kept] = {}
        self.asked: dict[str, tuple[asyncio.Task[None], Any]] = {}
        self.templates: dict[tuple[str, str], Template] = {}
        self.shared: tuple[str, list[nodes.Node]] = ("", [])

    def template(self, shared: str, code: str) -> Template:
        """Return the template of a piece of code. It is made once, with only that of the shared code that it uses: this is what takes long."""
        key = (shared, code)
        if (made := self.templates.pop(key, None)) is None:
            made = Template(_source(shared, code), self.hass)
            made._strict = True  # noqa: SLF001 - the same environment as when it runs
            env = made._env  # noqa: SLF001
            try:
                if self.shared[0] != shared:
                    self.shared = (shared, env.parse(shared).body)
                own = env.parse("\n" * (shared.count("\n") + 1) + code)
                own.body = [*_used(self.shared[1], own), *own.body]
                made._compiled_code = jinja2.Environment.compile(env, own)  # noqa: SLF001
            except jinja2.TemplateError:
                pass  # Home Assistant tells what is wrong when it runs
        self.templates[key] = made
        while len(self.templates) > TEMPLATES:
            del self.templates[next(iter(self.templates))]
        return made

    def get(self, key: str, every: float, after: Any, load: Callable[[], Awaitable[Any]]) -> tuple[_Kept | None, asyncio.Task[None] | None]:
        """Return the last answer and, when it is old, the task that reads a new one."""
        kept = self.kept.get(key)
        if kept and kept.until > time.monotonic() and kept.after == after:
            return kept, None
        if (asked := self.asked.get(key)) is None or asked[1] != after:
            task = self.hass.async_create_background_task(self._load(key, every, after, load), "stillpanel code reads", eager_start=False)
            asked = self.asked[key] = (task, after)
        return kept, asked[0]

    async def _load(self, key: str, every: float, after: Any, load: Callable[[], Awaitable[Any]]) -> None:
        try:
            async with asyncio.timeout(ANSWER_S):
                made = _Kept(await load(), time.monotonic() + max(5, every), after)
        except Exception as err:  # noqa: BLE001 - other integrations may fail in any way
            _LOGGER.debug("No answer for %s: %s", key[:80], type(err).__name__)
            old = self.kept.get(key)
            made = _Kept(old.value if old else None, time.monotonic() + 60, after, failed=True)
        if self.asked.get(key, (None,))[0] is not asyncio.current_task():
            return  # a newer question is on its way
        del self.asked[key]
        self.kept.pop(key, None)
        self.kept[key] = made
        while len(self.kept) > KEPT:
            del self.kept[next(iter(self.kept))]
        self.tell(key)

    def forget(self, start: str) -> None:
        """Read again what begins so."""
        for key in [*self.kept]:
            if key.startswith(start):
                self.kept[key].until = 0
        for key in [key for key in self.asked if key.startswith(start)]:
            self.asked[key] = (self.asked[key][0], object())  # it may have been read before the change


# ---- a sheet


@dataclass
class Touch:
    """A place to touch. box: the button in it, which turns black."""

    x: float
    y: float
    w: float
    h: float
    actions: list[dict[str, Any]]
    box: tuple[float, float, float, float, float] | None = None


@dataclass
class Sheet:
    """What the code of one page or card asked for."""

    width: float
    height: float
    shapes: list[Shape] = field(default_factory=list)
    touches: list[Touch] = field(default_factory=list)
    name: str = ""
    """Another name than before clears the screen."""
    entities: set[str] = field(default_factory=set)
    domains: set[str] = field(default_factory=set)
    keys: set[str] = field(default_factory=set)
    waits: set[asyncio.Task[None]] = field(default_factory=set)
    error: str = ""
    says: bool = False
    """The code shows messages itself."""


FUNCTIONS: dict[str, Callable[..., Any]] = {}


def function(work: Callable[..., Any]) -> Callable[..., Any]:
    """Make a method of Code a function of the templates; an underscore at its end is left out."""
    FUNCTIONS[work.__name__.rstrip("_")] = work
    return work


class Code:
    """The functions of one run."""

    def __init__(self, viewer: Viewer, sheet: Sheet, page: dict[str, Any], known: set[str]) -> None:
        """Begin an empty sheet."""
        self.viewer, self.sheet, self.page, self.known = viewer, sheet, page, known
        self.hass, self.answers = viewer.hass, viewer.answers
        self.until = time.monotonic() + RUN_S

    def functions(self) -> dict[str, Callable[..., Any]]:
        """Return everything a template can call."""
        return {name: work.__get__(self) for name, work in FUNCTIONS.items()}

    def _add(self, *shape: Any) -> str:
        if len(self.sheet.shapes) >= SHAPES:
            raise CodeError(f"More than {SHAPES} shapes on one page.")
        if time.monotonic() > self.until:
            raise CodeError("This takes too long. Draw less, or do less in loops.")
        numbers = shape[1:5]
        if not all(isinstance(n, (int, float)) and math.isfinite(n) and abs(n) < 20000 for n in numbers):
            raise CodeError(f"{shape[0]}() needs numbers for its place, got {', '.join(str(n)[:20] for n in numbers)}.")
        self.sheet.shapes.append(shape)
        return ""

    # ---- drawing

    @function
    def box(self, x: float, y: float, w: float, h: float, r: float = 22, line: float = 2, edge: Any = "88", fill: Any = "ff", around: Any = None) -> str:
        """Draw a rectangle with round corners. around: the grey its corners melt into, when that is not what is there."""
        return self._add("box", x, y, w, h, r, line, grey(edge), None if fill is None or fill == "none" else grey(fill), None if around is None else grey(around))

    @function
    def rule(self, x: float, y: float, w: float, h: float = 2, color: Any = "cc") -> str:
        """Draw a straight line, or a filled rectangle without round corners."""
        return self._add("box", x, y, w, h, 0, 0, grey(color), grey(color), None)

    @function
    def text(self, x: float, y: float, w: float, h: float, text: Any, size: float = 30, bold: bool = True, align: str = "left", color: Any = "00", wrap: bool = False) -> str:
        """Write a text in the middle of the height of its place."""
        words = " ".join(str("" if text is None else text).split())
        if not words:
            return ""
        side = str(align)[:1].lower()
        return self._add("text", x, y, w, h, words[:2000], size, bool(bold), side if side in "lcr" else "l", grey(color), bool(wrap))

    @function
    def icon(self, name: str, x: float, y: float, size: float = 44, color: Any = "00") -> str:
        """Draw an icon."""
        if name not in ICONS and name not in self.viewer.icons:
            raise CodeError(f"There is no icon “{str(name)[:30]}”.")
        return self._add("icon", x, y, size, size, name, grey(color))

    @function
    def stroke(self, points: Any, thick: float = 4) -> list[Any]:
        """Return a line through points for draw()."""
        return [thick, [(float(x), float(y)) for x, y in points]]

    @function
    def shape(self, points: Any) -> list[Any]:
        """Return a filled shape for draw()."""
        return [0, [(float(x), float(y)) for x, y in points]]

    @function
    def draw(self, x: float, y: float, w: float, h: float, *parts: Any, color: Any = "00", around: Any = None) -> str:
        """Draw lines and shapes; their points are counted from x, y."""
        if w * h > 4_000_000 or sum(len(points) for _, points in parts) > 5000:
            raise CodeError("draw() is too large.")
        return self._add("draw", x, y, w, h, [(thick, points) for thick, points in parts], grey(color), None if around is None else grey(around))

    @function
    def chart(self, x: float, y: float, w: float, h: float, points: Any, low: float | None = None, high: float | None = None, thick: float = 4, color: Any = "00") -> str:
        """Draw a line through the points of history()."""
        points = [(float(a), float(b)) for a, b in points or ()]
        if len(points) < 2:
            return ""
        low = min(b for _, b in points) if low is None else low
        high = max(b for _, b in points) if high is None else high
        span = (high - low) or 1
        return self.draw(x, y, w, h, [thick, [(thick + a * (w - 2 * thick), thick + (high - b) / span * (h - 2 * thick)) for a, b in points]], color=color)

    @function
    def button(self, x: float, y: float, w: float, h: float, tap: Any = None, text: Any = "", icon: str = "", on: bool = False, size: float = 30, pic: float = 44, line: float = 3, r: float = 18, edge: Any = "00", bold: bool = True) -> str:
        """Draw a button with an icon, a text or both in the middle; black when it is on."""
        ink, fill, text = ("ff", "00", str(text or "")) if on else ("00", "ff", str(text or ""))
        self.box(x, y, w, h, r, line, "00" if on else edge, fill)
        gap = 12 if text and icon else 0
        long = min(width(text, size, bold), w - 12 - (pic + gap if icon else 0)) if text else 0
        at = x + (w - long - gap - (pic if icon else 0)) // 2
        if icon:
            self.icon(icon, at, y + (h - pic) // 2, pic, ink)
            at += pic + gap
        if text:
            self.text(at - 4, y, long + 8, h, text, size, bold, "c", ink)
        return self.tap(x, y, w, h, tap) if tap else ""

    @function
    def switch(self, x: float, y: float, on: bool) -> str:
        """Draw a switch of 104 by 58."""
        self.box(x, y, 104, 58, 29, 4, "00", "00" if on else "ff")
        knob = "ff" if on else "00"
        return self.box(x + (56 if on else 10), y + 10, 38, 38, 19, 0, knob, knob)

    @function
    def width(self, text: Any, size: float = 30, bold: bool = True) -> int:
        """Return how wide a text is."""
        return width(text, size, bold)

    @function
    def short(self, text: Any, size: float, room: float, bold: bool = True) -> str:
        """Return a text that fits."""
        return short(text, size, room, bold)

    @function
    def tap(self, x: float, y: float, w: float, h: float, *actions: Any) -> str:
        """Let a finger start something here."""
        done = _listed(actions)
        if len(self.sheet.touches) >= TOUCHES:
            raise CodeError(f"More than {TOUCHES} places to touch on one page.")
        touch = Touch(x, y, w, h, done)
        for kind, a, b, c, d, *rest in reversed(self.sheet.shapes):
            if kind == "box" and a >= x and b >= y and a + c <= x + w and b + d <= y + h and c * d * 10 >= w * h * 7:
                if (rest[3] if rest[3] is not None else 255) >= 0x80:
                    touch.box = (a, b, c, d, rest[0])
                break
        self.sheet.touches.append(touch)
        return ""

    @function
    def fresh(self, name: Any) -> str:
        """Clear the whole screen whenever this name is another one than before."""
        self.sheet.name = f"{self.page['id']} {name}"
        return ""

    # ---- what a touch does

    def _vars(self, values: dict[str, Any]) -> dict[str, Any]:
        for name in values:
            if name not in self.known:
                raise CodeError(f"There is no variable “{name}”. Add it to vars, with its first value.")
        return plain(values)

    def _open(self, kind: str, page: str, values: dict[str, Any]) -> dict[str, Any]:
        there = self.viewer.page(page)
        if there is None:
            raise CodeError(f"There is no page “{str(page)[:30]}”.")
        if bool(there.get("window")) != (kind == "open"):
            raise CodeError(f"“{page}” is a window: use open('{page}')." if there.get("window") else f"“{page}” is a page: use go('{page}').")
        for name in values:
            if name not in there.get("vars", {}):
                raise CodeError(f"The page “{page}” has no variable “{name}”.")
        return {"do": kind, "page": page, "vars": plain(values)}

    @function
    def go(self, page: str, **values: Any) -> dict[str, Any]:
        """Open a page. Values go to its variables."""
        return self._open("go", page, values)

    @function
    def swap(self, page: str, **values: Any) -> dict[str, Any]:
        """Open a page in place of this one: the way back leads past it."""
        return self._open("swap", page, values)

    @function
    def open_(self, window: str, **values: Any) -> dict[str, Any]:
        """Open a window over the page."""
        return self._open("open", window, values)

    @function
    def back(self, **values: Any) -> dict[str, Any]:
        """Go back to the page before."""
        return {"do": "back", "vars": plain(values)}

    @function
    def close(self) -> dict[str, Any]:
        """Close the window."""
        return {"do": "close"}

    @function
    def put(self, **values: Any) -> dict[str, Any]:
        """Change variables."""
        return {"do": "put", "vars": self._vars(values)}

    @function
    def remember(self, seconds: float, name: str, value: Any = True) -> dict[str, Any]:
        """Keep a value for some seconds; remembered() gives it back."""
        return {"do": "remember", "seconds": min(86400, max(0, float(seconds))), "name": str(name), "value": plain(value)}

    @function
    def forget(self, name: str) -> dict[str, Any]:
        """Forget such a value."""
        return {"do": "forget", "name": str(name)}

    @function
    def call(self, service: str, entity_id: Any = None, *, expect: Any = None, called: str = "", within: float = 2.5, **data: Any) -> dict[str, Any]:
        """Call a service of Home Assistant."""
        if not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", str(service)):
            raise CodeError(f"“{str(service)[:40]}” is not a service.")
        data = plain(data)
        if entity_id is not None:
            data = {"entity_id": plain(entity_id), **data}
        return {"do": "call", "service": str(service), "data": data, "expect": plain(expect or {}), "called": str(called), "within": min(8, max(0, float(within)))}

    @function
    def run(self, program: str, **values: Any) -> dict[str, Any]:
        """Run a program of this dashboard."""
        if program not in self.viewer.programs:
            raise CodeError(f"There is no program “{str(program)[:30]}”.")
        return {"do": "run", "program": program, "vars": plain(values)}

    @function
    def say(self, text: Any) -> dict[str, Any]:
        """Show a message for eight seconds."""
        return {"do": "say", "text": str(text)[:200]}

    @function
    def hush(self) -> dict[str, Any]:
        """Take the message away."""
        return {"do": "hush"}

    @function
    def need(self, entity_id: str, state: Any, otherwise: str = "") -> dict[str, Any]:
        """Go on only when an entity has this state at the moment of the touch."""
        return {"do": "need", "entity": str(entity_id), "state": [str(one) for one in (state if isinstance(state, (list, tuple)) else [state])], "say": str(otherwise)}

    @function
    def ask(self, title: str, *actions: Any, text: Any = None) -> dict[str, Any]:
        """Open the keyboard; `typed` stands for the text in the actions."""
        return {"do": "ask", "title": str(title)[:60], "text": None if text is None else str(text)[:200], "then": _listed(actions)}

    @function
    def confirm(self, title: str, *actions: Any, text: str = "", yes: str = "Yes") -> dict[str, Any]:
        """Ask before something is done."""
        return {"do": "confirm", "title": str(title)[:60], "text": str(text)[:160], "yes": str(yes)[:16], "then": _listed(actions)}

    @function
    def pin(self, title: str, *actions: Any) -> dict[str, Any]:
        """Ask for the PIN of this reader before something is done."""
        return {"do": "pin", "title": str(title)[:60], "then": _listed(actions)}

    @function
    def set_reader(self, light: Any = None, hidden_calendars: Any = None) -> dict[str, Any]:
        """Change the light of the reader or the calendars it hides."""
        return {"do": "reader", "light": plain(light), "hidden": plain(hidden_calendars)}

    # ---- what a page can read

    @function
    def remembered(self, name: str, default: Any = None) -> Any:
        """Return what remember() keeps."""
        value, until = self.viewer.notes.get(name, (default, math.inf))
        return value if until > time.monotonic() else default

    @function
    def once(self, name: str, value: Any) -> Any:
        """Return the value this had when the page was opened."""
        kept = self.viewer.state.view.once
        if name in kept:
            return kept[name]
        if not self.sheet.waits:  # it may come from data that is just being read again
            kept[name] = plain(value)
        return plain(value)

    @function
    def message(self) -> str:
        """Return the message that is shown now; a page that asks for it draws it itself."""
        self.sheet.says = True
        return self.viewer.said[0] if self.viewer.said[1] > time.monotonic() else ""

    def _slow(self, key: str, every: float, after: Any, load: Callable[[], Awaitable[Any]], nothing: Any) -> Any:
        kept, task = self.answers.get(key, float(every), plain(after), load)
        self.sheet.keys.add(key)
        if task:
            self.sheet.waits.add(task)
        return None if kept is None else kept.value if kept.value is not None else nothing

    @function
    def fetch(self, service: str, *, every: float = 900, after: Any = None, **data: Any) -> Any:
        """Return the answer of a service that only reads; none until it is there, {} when there is none."""
        domain, _, name = str(service).partition(".")
        if not self.hass.services.has_service(domain, name):
            return {}
        if self.hass.services.supports_response(domain, name) is not SupportsResponse.ONLY:
            raise CodeError(f"fetch() only reads, and {service} may change something. Use call() for a touch.")
        data = plain(data)

        async def load() -> Any:
            return await self.hass.services.async_call(domain, name, data, blocking=True, return_response=True)

        return self._slow(f"{service} {json.dumps(data, sort_keys=True, default=str)}", every, after, load, {})

    @function
    def events(self, calendars: Any, first: Any = None, days: int = 7, every: float = 900) -> Any:
        """Return the events of calendars by day: {"2026-12-31": [{text, name, cal, id, at, end}]}."""
        first = _day(first) or dt_util.now().date()
        days = min(100, max(1, int(days)))
        start, end = dt_util.start_of_local_day(first), dt_util.start_of_local_day(first + timedelta(days=days))
        out: dict[str, list[dict[str, Any]]] = {}
        missing = False
        for calendar in [calendars] if isinstance(calendars, str) else [str(one) for one in calendars]:
            got = self.fetch("calendar.get_events", every=every, after=self.hass.states.get(calendar) is not None, entity_id=calendar, start_date_time=start.isoformat(), end_date_time=end.isoformat())
            if got is None:
                missing = True
                continue
            state = self.hass.states.get(calendar)
            for one in (got.get(calendar) or {}).get("events", ()):
                _spread(out, one, calendar, state.name if state else calendar, first, days)
        for rows in out.values():
            rows.sort(key=lambda one: (one["at"] is not None, one["at"] or 0))
        return None if missing else out

    @function
    def history(self, entity_id: str, hours: float = 24, points: int = 150, every: float = 600) -> Any:
        """Return [(0 to 1, value)] of a sensor: its states for up to two days, hourly averages for longer."""
        hours = min(24 * 60, max(1, float(hours)))

        async def load() -> list[tuple[float, float]]:
            now = dt_util.utcnow()
            start, span = now - timedelta(hours=hours), hours * 3600

            def read() -> list[tuple[float, float]]:
                if hours > 48:
                    got = statistics.statistics_during_period(self.hass, start, None, {entity_id}, "hour", None, {"mean"})
                    return [((row["start"] - start.timestamp()) / span, row["mean"]) for row in got.get(entity_id, []) if row.get("mean") is not None]
                out = []
                for state in recorded.state_changes_during_period(self.hass, start, None, entity_id, no_attributes=True).get(entity_id, []):
                    try:
                        out.append(((state.last_changed - start).total_seconds() / span, float(state.state)))
                    except ValueError:
                        continue
                return out

            return _fewer([(min(1.0, max(0.0, at)), value) for at, value in await get_instance(self.hass).async_add_executor_job(read)], int(points))

        return self._slow(f"history {entity_id} {hours} {points}", every, None, load, [])

    @function
    def changes(self, entity_ids: Any, hours: float = 24, every: float = 600) -> Any:
        """Return what entities did, the newest first: [{at, entity, state, was}]."""
        ids = [entity_ids] if isinstance(entity_ids, str) else [str(one) for one in entity_ids]
        hours = min(24 * 14, max(1, float(hours)))

        async def load() -> list[dict[str, Any]]:
            start = dt_util.utcnow() - timedelta(hours=hours)
            rows: list[dict[str, Any]] = []
            for entity in ids:
                got = await get_instance(self.hass).async_add_executor_job(lambda e=entity: recorded.state_changes_during_period(self.hass, start, None, e, no_attributes=True))
                was = None
                for state in got.get(entity, []):
                    if state.state in BAD or state.state == was:
                        continue
                    if was is not None:
                        rows.append({"at": dt_util.as_local(state.last_changed), "entity": entity, "state": state.state, "was": was})
                    was = state.state
            return sorted(rows, key=lambda row: row["at"], reverse=True)[:500]

        now = [state.state if (state := self.hass.states.get(one)) else "" for one in ids]
        self.sheet.entities |= set(ids)
        return self._slow(f"changes {' '.join(ids)} {hours}", every, now, load, [])

    @function
    def sun(self, event: str = "sunset", day: int = 0) -> datetime:
        """Return when the sun rises or sets today, or some days from now."""
        if event not in ("sunrise", "sunset"):
            raise CodeError("sun() knows “sunrise” and “sunset”.")
        return light.sun(self.hass, event, dt_util.now(), int(day), 7 if event == "sunrise" else 18)


def _listed(actions: Iterable[Any]) -> list[dict[str, Any]]:
    """Return actions in one list, and nothing else than actions."""
    out: list[dict[str, Any]] = []
    for one in actions:
        if one is None or one == "":
            continue
        if isinstance(one, dict) and "do" in one:
            out.append(one)
        elif isinstance(one, (list, tuple)):
            out += _listed(one)
        else:
            raise CodeError(f"“{str(one)[:40]}” is nothing a touch can do. Use go(), call(), put() or another action.")
    return out


def _day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return dt_util.as_local(value).date()
    if isinstance(value, date):
        return value
    return dt_util.parse_date(str(value)) if value else None


def _spread(out: dict[str, list[dict[str, Any]]], one: dict[str, Any], calendar: str, name: str, first: date, days: int) -> None:
    """Add an event to every day it touches."""
    timed = "T" in one["start"]
    at, stop = (dt_util.as_local(datetime.fromisoformat(one[key])) for key in ("start", "end")) if timed else (None, None)
    begin = at.date() if at else dt_util.parse_date(one["start"])
    last = (stop - timedelta(seconds=1)).date() if stop else (dt_util.parse_date(one["end"]) or begin) - timedelta(days=1)
    last, day = max(begin, last), max(begin, first)
    while day <= last and day < first + timedelta(days=days):
        text = "All day" if at is None or begin < day < last else f"{at:%H:%M}" if day == begin else f"to {stop:%H:%M}"
        out.setdefault(day.isoformat(), []).append({"text": text, "at": at if at and day == begin else None, "end": stop, "name": one.get("summary") or "Busy", "cal": name, "id": calendar})
        day += timedelta(days=1)


def _fewer(rows: list[tuple[float, float]], most: int) -> list[tuple[float, float]]:
    """Return at most so many points: the mean of each slice, and the last one."""
    most = min(500, max(2, most))
    if len(rows) <= most:
        return rows
    slices = [rows[i * len(rows) // most : (i + 1) * len(rows) // most] for i in range(most)]
    return [(sum(x for x, _ in part) / len(part), sum(v for _, v in part) / len(part)) for part in slices] + [rows[-1]]


# ---- running it


def _source(shared: str, code: str) -> str:
    return f"{{# #}}{shared}\n{code}"  # the comment keeps Home Assistant from cutting empty lines off the beginning


def _used(shared: list[nodes.Node], own: nodes.Template) -> list[nodes.Node]:
    """Return the parts of the shared code that a piece of code needs: macros and variables by their names, and everything that is no such thing."""
    makes: dict[int, set[str]] = {}
    for i, node in enumerate(shared):
        if isinstance(node, nodes.Macro):
            makes[i] = {node.name}
        elif isinstance(node, (nodes.Assign, nodes.AssignBlock)):
            makes[i] = {one.name for one in node.target.find_all((nodes.Name, nodes.NSRef))} | ({node.target.name} if isinstance(node.target, (nodes.Name, nodes.NSRef)) else set())
        elif isinstance(node, nodes.Output) and all(isinstance(one, nodes.TemplateData) for one in node.nodes):
            makes[i] = set()
    kept = {i for i in range(len(shared)) if i not in makes}
    new: list[nodes.Node] = [own, *(shared[i] for i in kept)]
    names: set[str] = set()
    while new:
        names |= {one.name for node in new for one in node.find_all((nodes.Name, nodes.NSRef))}
        more = {i for i, made in makes.items() if i not in kept and made & names}
        kept |= more
        new = [shared[i] for i in more]
    return [shared[i] for i in sorted(kept)]


def _where(err: BaseException, shared: str, text: str) -> str:
    """Return the message of an error with the line it is about."""
    cause = err.__cause__ if isinstance(err, TemplateError) and err.__cause__ else err
    line = getattr(cause, "lineno", None)
    trace = cause.__traceback__
    while trace:
        if trace.tb_frame.f_code.co_filename in ("<template>", "<unknown>"):
            line = trace.tb_lineno
        trace = trace.tb_next
    words = str(cause).split("\n", 1)[0][:300]
    if not isinstance(cause, (CodeError, jinja2.TemplateError, HomeAssistantError)) or not words:
        words = f"{type(cause).__name__} {words}".strip()
    if line is None:
        return words
    before = shared.count("\n") + 1
    return f"line {line - before} of {text}: {words}" if line > before else f"line {line} of the shared code: {words}"


class Shown:
    """The states of a trial laid over the real ones, so that a tried switch looks switched."""

    def __init__(self, hass: HomeAssistant, over: dict[str, State], functions: dict[str, Any]) -> None:
        """Take the functions of Home Assistant that are covered."""
        self._hass, self._over, self._real = hass, over, functions

    @staticmethod
    def _plain(work: Any) -> Any:
        """Return a function of a template that can be called without the context Jinja gives it. Home Assistant wants it, but does not use it."""
        return (lambda *args, **more: work(None, *args, **more)) if hasattr(work, "jinja_pass_arg") else work

    def _get(self, entity_id: str) -> State | None:
        return self._over.get(entity_id)

    def functions(self) -> dict[str, Any]:
        """Return the covering functions by their names in a template."""
        real = {name: self._plain(self._real[name]) for name in ("is_state", "state_attr", "has_value")}

        def is_state(entity_id: str, state: Any) -> bool:
            if one := self._get(entity_id):
                real["is_state"](entity_id, state)
                return one.state == state or isinstance(state, list) and one.state in state
            return real["is_state"](entity_id, state)

        def state_attr(entity_id: str, name: str) -> Any:
            got = real["state_attr"](entity_id, name)
            return one.attributes.get(name) if (one := self._get(entity_id)) else got

        def is_state_attr(entity_id: str, name: str, value: Any) -> bool:
            return state_attr(entity_id, name) == value

        def has_value(entity_id: str) -> bool:
            return self._get(entity_id) is not None or real["has_value"](entity_id)

        return {"states": _States(self._hass, self._over, self._real["states"]), "is_state": is_state, "state_attr": state_attr, "is_state_attr": is_state_attr, "has_value": has_value}


class _States:
    def __init__(self, hass: HomeAssistant, over: dict[str, State], real: Any) -> None:
        self._hass, self._over, self._real = hass, over, real

    def __call__(self, entity_id: str, *args: Any, **more: Any) -> Any:
        got = self._real(entity_id, *args, **more)
        return self._over[entity_id].state if entity_id in self._over else got

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._real, name)

    def __getitem__(self, name: str) -> Any:
        got = self._real[name]
        return TemplateState(self._hass, self._over[name]) if name in self._over else got

    def __iter__(self) -> Any:
        return iter(self._real)


@callback
def render(viewer: Viewer, page: dict[str, Any], values: dict[str, Any], size: tuple[float, float], text: str, code: str | None = None, card: str = "") -> Sheet:
    """Run the code of a page or a card. text: what it is called in a message."""
    sheet = Sheet(*size, name=page["id"])
    shared = viewer.layout.get("code", {}).get("shared", "")
    work = Code(viewer, sheet, page, set(values))
    source = viewer.answers.template(shared, page["code"] if code is None else code)
    given = {**{key: f"{value:02x}" for key, value in COLORS.items()}, "W": size[0], "H": size[1], "w": size[0], "h": size[1], "page": page["id"], "card": card, "typed": TYPED, "reader": viewer.about(), **work.functions()}
    if viewer.tried:
        given |= Shown(viewer.hass, viewer.tried, source._env.globals).functions()  # noqa: SLF001 - there is no other way to them
    info = source.async_render_to_info({**given, **values}, strict=True, log_fn=None)
    sheet.entities |= info.entities
    sheet.domains = set(info.domains | info.domains_lifecycle) | ({"*"} if info.all_states or info.all_states_lifecycle else set())
    if info.exception:
        sheet.error = _where(info.exception, shared, text)
    return sheet


async def drawn(make: Callable[[], dict[str, Sheet]], patience: float | None) -> dict[str, Sheet]:
    """Run code, wait a moment for the slow data it asks for, and run it again when that is there."""
    until = time.monotonic() + (8 if patience is None else patience)
    sheets = make()
    for _ in range(4):
        waits = {task for sheet in sheets.values() for task in sheet.waits if not task.done()}
        if not waits or any(sheet.error for sheet in sheets.values()) or (left := until - time.monotonic()) <= 0:
            break
        await asyncio.wait(waits, timeout=left)
        sheets = make()
    return sheets


# ---- checking what somebody wrote


def check(hass: HomeAssistant, layout: dict[str, Any]) -> None:
    """Raise CodeError when a template cannot be read."""
    code = layout.get("code", {})
    shared = code.get("shared", "")
    texts = [("", "", shared)] if shared else []  # each for itself: they are only read here
    if code.get("menu"):
        texts.append(("menu:", "the menu", code["menu"]))
    texts += [(f"widget:{key}", f"the widget “{one['name']}”", one["code"]) for key, one in code.get("widgets", {}).items()]
    for tab in layout["tabs"]:
        if "code" in tab:
            texts.append((tab["id"], f"“{tab['name']}”", tab["code"]))
        texts += [(tab["id"], f"a card on “{tab['name']}”", card["options"].get("code", "")) for card in tab["cards"] if card["kind"] == "code" and not card["options"].get("widget")]
    for page, name, text in texts:
        source = Template(_source("", text), hass)
        try:
            source._strict = True  # noqa: SLF001 - the same environment as when it runs
            source.ensure_valid()
        except TemplateError as err:
            words = _where(err, "", name or "the shared code")
            wrong = CodeError(words[0].upper() + words[1:] if name.startswith("the") else words)
            wrong.page = page
            raise wrong from err


async def sequence(hass: HomeAssistant, name: str, raw: Any) -> list[dict[str, Any]]:
    """Return a program as Home Assistant runs it."""
    try:
        return await async_validate_actions_config(hass, cv.SCRIPT_SCHEMA(raw))
    except (vol.Invalid, HomeAssistantError) as err:
        raise CodeError(f"The program “{name}”: {str(err)[:300]}") from err


async def check_all(hass: HomeAssistant, layout: dict[str, Any]) -> None:
    """Check templates and programs of a layout."""
    check(hass, layout)
    for name, raw in layout.get("code", {}).get("programs", {}).items():
        await sequence(hass, name, raw)
