"""What a page with code needs from whoever looks at it: its variables, what its touches do, and its picture."""

from __future__ import annotations

from abc import ABC, abstractmethod
import math
import time
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, State as EntityState

from . import light as lights
from .code import Answers, CodeError, Sheet, drawn, render, with_typed
from .model import BAR, Screen, bar_of, code_of, design, place_of
from .page import State, present

if TYPE_CHECKING:
    from .facts import Facts

SAY_S = 8
TOUCHED_S = 60
LONG = 200
"""The most letters that a keyboard of a page with code takes."""


class Coded(ABC):
    """The part of a viewer that belongs to code."""

    hass: HomeAssistant
    answers: Answers
    layout: dict[str, Any]
    state: State
    facts: Facts | None
    asked: int

    def begin(self) -> None:
        """Forget all variables: another dashboard is shown."""
        self.vars: dict[str, Any] = {}
        self.notes: dict[str, tuple[Any, float]] = {}
        self.said: tuple[str, float] = ("", 0.0)
        self.peek: tuple[int, float, int] = (0, 0.0, -1)
        self.tried: dict[str, EntityState] = {}

    # ---- the dashboard

    @property
    def own(self) -> dict[str, Any]:
        """Return what the code of all pages shares."""
        return self.layout.get("code", {})

    @property
    def icons(self) -> dict[str, str]:
        """Return the icons that the dashboard brings."""
        return self.own.get("icons", {})

    @property
    def programs(self) -> dict[str, Any]:
        """Return its programs."""
        return self.own.get("programs", {})

    def page(self, page_id: Any) -> dict[str, Any] | None:
        """Return a page or a window by its id."""
        return next((tab for tab in self.layout["tabs"] if tab["id"] == page_id), None)

    @property
    def here(self) -> dict[str, Any]:
        """Return the page that is open."""
        return self.layout["tabs"][min(self.state.tab, len(self.layout["tabs"]) - 1)]

    def _window(self) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Return the page of an open window with code, and its variables."""
        window = self.state.window
        while window and window["kind"] == "keys":  # the keyboard lies over it
            window = window.get("under")
        if window and window["kind"] == "code" and (page := self.page(window["page"])):
            return page, window["vars"]
        return None

    def values(self) -> dict[str, Any]:
        """Return the variables as the code sees them now."""
        out = {**self.own.get("vars", {})}
        out |= {name: value for name, value in self.vars.items() if name in out}
        for page, changed in ((self.here, self.state.view.vars), *([found] if (found := self._window()) else [])):
            first = page.get("vars", {})
            out |= {**first, **{name: value for name, value in changed.items() if name in first}}
        return out

    def put(self, values: dict[str, Any]) -> None:
        """Change variables: those of the window, of the page or of the dashboard."""
        places = [*([found] if (found := self._window()) else []), (self.here, self.state.view.vars), ({"vars": self.own.get("vars", {})}, self.vars)]
        for name, value in values.items():
            for page, kept in places:
                if name in page.get("vars", {}):
                    kept[name] = value
                    break
            else:
                raise CodeError(f"There is no variable “{name}” here.")

    def say(self, text: str) -> None:
        """Show a message for a few seconds."""
        self.said = (" ".join(str(text).split())[:200], time.monotonic() + SAY_S)

    def wakes(self) -> float:
        """Return in how many seconds something that was kept for a while ends."""
        now = time.monotonic()
        ends = [until for _, until in self.notes.values()] + [self.said[1], self.peek[1]]
        return min((end - now + 0.03 for end in ends if end > now), default=math.inf)

    def about(self) -> dict[str, Any]:
        """Return what the code can know about the reader."""
        settings = self.light
        now, touched = self.glow()
        part, until = lights.phase(self.hass, settings) if settings.get("mode") == "sun" else ("", None)
        idle = time.monotonic() - self.touched
        return {
            "name": self.name, "battery": self.battery, "charging": self.charging, "touched": idle < TOUCHED_S, "light": settings, "glow": touched if idle < TOUCHED_S else now, "glow_now": now, "glow_touched": touched, "glow_part": part, "glow_until": until,
            "peeks": self._peeks(), "hidden_calendars": sorted(self.hidden),
        }  # fmt: skip

    def _peeks(self) -> bool:
        return self.peek[1] > time.monotonic() and self.peek[2] == self.state.tab

    def glow(self) -> tuple[int, int]:
        """Return the light of the reader now and after a touch; a level that is being set is shown for a minute."""
        if self._peeks():
            return self.peek[0], self.peek[0]
        return lights.levels(self.hass, self.light) if self.light else (-1, -1)

    # ---- its picture

    async def run_code(self, screen: Screen, patience: float | None) -> None:
        """Run the code of everything on the screen; page.compose() draws it."""

        first = "below" not in (self.state.window or {})

        def make() -> dict[str, Sheet]:
            width, height = design(self.layout, screen)
            unit = min(screen.width / width, screen.height / height)
            out: dict[str, Sheet] = {}
            page, window = self.here, self.state.window
            size = (width, height if page.get("full") or not bar_of(self.layout) else height - BAR * screen.scale / unit)
            coded = "code" in page and not self.state.area


            def below() -> dict[str, Sheet]:
                values, found = self._values_below(), {}
                if coded:
                    found["page"] = render(self, page, values, size, f"“{page['name']}”")
                for card in present(self.layout, self.state):
                    if card["kind"] != "code":
                        continue
                    _, _, wide, high = place_of(card, self.layout, screen)
                    widget = self.own.get("widgets", {}).get(card["options"].get("widget"))
                    given = {name: field["default"] for name, field in widget.get("fields", {}).items()} | card["options"].get("with", {}) if widget else {}
                    found[card["id"]] = render(self, page, {**values, **given}, (round(wide * screen.scale / unit, 3), round(high * screen.scale / unit, 3)), f"the widget “{widget['name']}”" if widget else f"a card on “{page['name']}”", code_of(card, self.layout), card["id"])
                if not coded and self.own.get("menu") and bar_of(self.layout):
                    found["menu"] = render(self, page, values, (width, height), "the menu", self.own["menu"])
                return found

            if window and window["kind"] == "code" and (over := self.page(window["page"])):
                if first:
                    window["below"] = below()  # stays as it is now, so later only the window changes
                out |= window["below"]
                out["window"] = render(self, over, self.values(), (width, height), f"“{over['name']}”")
            else:
                out |= below()
            return out

        self.state.sheets = await drawn(make, patience) if self._has_code() else {}
        self.state.said = "" if any(sheet.says for sheet in self.state.sheets.values()) or self.said[1] < time.monotonic() else self.said[0]

    def _has_code(self) -> bool:
        return "code" in self.here or bool(self.state.window and self.state.window["kind"] == "code") or any(card["kind"] == "code" for card in present(self.layout, self.state))

    def _values_below(self) -> dict[str, Any]:
        """Return the variables without those of a window."""
        window, self.state.window = self.state.window, None
        try:
            return self.values()
        finally:
            self.state.window = window

    # ---- what a touch does

    async def _do_code(self, actions: list[dict[str, Any]]) -> None:
        """Do one thing after another, until one of them fails."""
        for one in actions:
            if not await self._step(one):
                return

    async def _do_code_typed(self, actions: list[dict[str, Any]], text: str) -> None:
        await self._do_code([with_typed(one, text) for one in actions])

    async def _step(self, one: dict[str, Any]) -> bool:
        return await getattr(self, f"_step_{one['do']}")(one) is not False

    def turn_to(self, page_id: str, values: dict[str, Any], *, instead: bool = False) -> None:
        """Open a page with first values for its variables."""
        tab = next((i for i, tab in enumerate(self.layout["tabs"]) if tab["id"] == page_id and not tab.get("window")), None)
        if tab is None:
            raise CodeError(f"There is no page “{page_id[:30]}”.")
        if instead:
            self.state = State(tab, trail=self.state.trail)
        else:
            self.state = self.state.forward(tab) if self.layout["tabs"][tab].get("hidden") else State(tab)
        self.state.view.vars.update(values)

    async def _step_go(self, one: dict[str, Any]) -> None:
        self.turn_to(one["page"], one["vars"])

    async def _step_swap(self, one: dict[str, Any]) -> None:
        self.turn_to(one["page"], one["vars"], instead=True)

    async def _step_back(self, one: dict[str, Any]) -> None:
        self.state = self.state.before()
        self.put(one["vars"])

    async def _step_open(self, one: dict[str, Any]) -> None:
        if self.page(one["page"]) is None:
            raise CodeError(f"There is no window “{one['page'][:30]}”.")
        self.state.window = {"kind": "code", "page": one["page"], "vars": dict(one["vars"])}

    async def _step_close(self, one: dict[str, Any]) -> None:
        self.state.window = None

    async def _step_put(self, one: dict[str, Any]) -> None:
        self.put(one["vars"])

    async def _step_remember(self, one: dict[str, Any]) -> None:
        now = time.monotonic()
        self.notes = {name: kept for name, kept in self.notes.items() if kept[1] > now}
        self.notes[one["name"]] = (one["value"], now + one["seconds"])

    async def _step_forget(self, one: dict[str, Any]) -> None:
        self.notes.pop(one["name"], None)

    async def _step_say(self, one: dict[str, Any]) -> None:
        self.say(one["text"])

    async def _step_hush(self, one: dict[str, Any]) -> None:
        self.said = ("", 0.0)

    async def _step_need(self, one: dict[str, Any]) -> bool:
        state = self.tried.get(one["entity"]) or self.hass.states.get(one["entity"])
        if state and state.state in one["state"]:
            return True
        if one["say"]:
            self.say(one["say"])
        return False

    async def _step_ask(self, one: dict[str, Any]) -> None:
        text = one["text"]
        window = self.state.window if self.state.window and self.state.window["kind"] == "code" else None
        self.state.window = {"kind": "keys", "title": one["title"], "keys": "abc" if text else "ABC", "typed": text or "", "yes": "Done", "then": ("code_typed", one["then"]), "under": window, "entities": (), "empty": text is not None, "most": LONG}

    async def _step_confirm(self, one: dict[str, Any]) -> None:
        self.asked += 1
        self.state.window = {"kind": "sure", "title": one["title"], "text": one["text"], "yes": one["yes"], "then": ("code", one["then"]), "id": self.asked}

    async def _step_pin(self, one: dict[str, Any]) -> None:
        self.asked += 1
        self.state.window = {"kind": "pin", "title": one["title"], "typed": "", "then": ("code", one["then"]), "id": self.asked}

    async def _step_reader(self, one: dict[str, Any]) -> None:
        if one["hidden"] is not None:
            await self.hide({str(entity) for entity in one["hidden"]})
        if changes := one["light"]:
            await self.shine(changes)
            levels = [value for key, value in changes.items() if key in ("level", "evening", "night", "touch")]
            self.peek = (levels[-1], time.monotonic() + TOUCHED_S, self.state.tab) if levels and type(levels[-1]) is int else (0, 0.0, -1)

    async def _step_call(self, one: dict[str, Any]) -> bool:
        return await self.serve(one)

    async def _step_run(self, one: dict[str, Any]) -> bool:
        return await self.run_program(one["program"], {**self.values(), **one["vars"]})

    # ---- what differs between a reader and a trial

    name = ""
    battery: int | None = None
    charging = False
    touched = 0.0

    @property
    @abstractmethod
    def light(self) -> dict[str, Any]:
        """Return the settings of the reader's own light."""

    @property
    @abstractmethod
    def hidden(self) -> set[str]:
        """Return the calendars this reader hides."""

    @abstractmethod
    async def shine(self, changes: dict[str, Any]) -> None:
        """Change the light."""

    @abstractmethod
    async def hide(self, calendars: set[str]) -> None:
        """Keep which calendars this reader hides."""

    @abstractmethod
    async def serve(self, one: dict[str, Any]) -> bool:
        """Call a service. Returns whether it worked."""

    @abstractmethod
    async def run_program(self, name: str, values: dict[str, Any]) -> bool:
        """Run a program of the dashboard. Returns whether it worked."""


def follows(hass: HomeAssistant, expect: dict[str, Any]) -> bool:
    """Tell whether entities have the states or attributes that a call should bring."""
    for entity, wanted in expect.items():
        state = hass.states.get(entity)
        if state is None:
            return False
        for name, value in wanted.items() if isinstance(wanted, dict) else (("", wanted),):
            now = state.attributes.get(name) if name else state.state
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                try:
                    if float(now) != float(value):
                        return False
                except (TypeError, ValueError):
                    return False
            elif now not in (value if isinstance(value, list) else [value]):
                return False
    return True

