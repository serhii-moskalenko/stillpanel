"""What a touch does. The same rules serve a reader (session.py) and the editor's trial (trial.py)."""

from __future__ import annotations

import asyncio
from abc import abstractmethod
from datetime import UTC, date, datetime, timedelta
from typing import Any

from .cards import room_parts
from .coded import Coded
from .facts import Facts, Thing
from .light import LIMITS, MODES
from .page import State, present

GUARDED_COVERS = ("garage", "gate", "door")
TYPED = 80


class Viewer(Coded):
    """Somebody looking at a layout: the page they are on and what their taps start."""

    pretends = False
    """Nothing in the home is switched, so the lamps must follow without its automations."""
    guard = "ask"
    """How a door is opened: "ask", "pin" or "off"."""

    def __init__(self, layout: dict[str, Any]) -> None:
        """Begin on the first page."""
        self.layout, self.state, self.facts = layout, State(), None
        self.asked = 0
        self.begin()

    @abstractmethod
    async def call(self, domain: str, service: str, entity: str, **data: Any) -> None:
        """Start a service of Home Assistant."""

    @abstractmethod
    async def right_pin(self, typed: str) -> str:
        """Check a PIN. Returns nothing when it is right, else what to say."""

    @property
    def light(self) -> dict[str, Any]:
        """Return the settings of the reader's own light."""
        return {}

    async def shine(self, changes: dict[str, Any]) -> None:
        """Change them."""

    async def hide(self, calendars: set[str]) -> None:
        """Keep which calendars this reader hides."""

    @property
    def hidden(self) -> set[str]:
        """Return the calendars this reader hides."""
        return set()

    def _card(self, card_id: str) -> dict[str, Any] | None:
        return next((card for card in present(self.layout, self.state) if card["id"] == card_id), None)

    def _thing(self, entity: str) -> Thing | None:
        facts: Facts | None = self.facts
        return facts.things.get(entity) if facts else None

    async def tap(self, action: tuple[Any, ...]) -> None:
        """Do what a place on the page stands for."""
        kind, *args = action
        await getattr(self, f"_do_{kind}")(*args)

    # ---- moving around

    async def _do_stay(self) -> None:
        """The ground of a window."""

    async def _do_close(self) -> None:
        self.state.window = (self.state.window or {}).get("under")

    async def _do_tab(self, tab: int) -> None:
        self.state = State(tab)

    async def _do_goto(self, tab_id: str) -> None:
        tab = next((i for i, tab in enumerate(self.layout["tabs"]) if tab["id"] == tab_id), None)
        if tab is None:
            return
        self.state = self.state.forward(tab) if self.layout["tabs"][tab].get("hidden") else State(tab)

    async def _do_enter(self, area: str) -> None:
        self.state = self.state.forward(self.state.tab, area)

    async def _do_back(self) -> None:
        self.state = self.state.before()

    async def _do_day(self, card: str, day: str) -> None:
        self.state.view.days[card] = day

    async def _do_turn(self, card: str, page: int) -> None:
        self.state.view.pages[card] = page
        self.state.view.days.pop(card, None)

    async def _do_open(self, entity: str) -> None:
        self.state.window = {"kind": "device", "entity": entity}

    async def _do_faults(self, card: str) -> None:
        if found := self._card(card):
            self.state.window = {"kind": "faults", "entities": found["entities"]}

    # ---- lamps and devices

    async def _do_level(self, entity: str, value: int) -> None:
        thing = self._thing(entity)
        if (domain := entity.split(".")[0]) != "light":
            await self.call(domain, "turn_on" if value else "turn_off", entity)
        elif not value:
            await self.call("light", "turn_off", entity)
        elif thing and not thing.dims:
            await self.call("light", "turn_on", entity)
        else:
            await self.call("light", "turn_on", entity, brightness_pct=value)

    async def _do_white(self, entity: str, kelvin: int) -> None:
        await self.call("light", "turn_on", entity, color_temp_kelvin=kelvin)

    async def _do_switch(self, entity: str) -> None:
        if thing := self._thing(entity):  # not there: the page changed under the finger
            await self.call(entity.split(".")[0], "turn_off" if thing.on else "turn_on", entity)

    async def _do_next(self, entity: str) -> None:
        await self.call(entity.split(".")[0], "select_next", entity)

    async def _do_room(self, card_id: str, value: int) -> None:
        card = self._card(card_id)
        if card is None or self.facts is None:
            return
        run = card["options"].get("run_off" if not value else "run_bright" if value == 100 else "run_dim")
        if run:  # an automation of the home does it, and Off makes sure of the lamps
            await self._do_run(run)
            if value and not self.pretends:
                return
        lamps = [thing for entity in room_parts(card, self.facts)[0] if (thing := self._thing(entity)) and thing.reachable and (value or thing.level or not thing.known)]
        await asyncio.gather(*(self._do_level(lamp.id, value) for lamp in lamps))

    async def _do_warm(self, entity: str, direction: int) -> None:
        thing = self._thing(entity)
        if not thing:
            return
        step = thing.attributes.get("target_temp_step") or 0.5
        low, high = thing.attributes.get("min_temp", 5), thing.attributes.get("max_temp", 95)

        def moved(target: float) -> float:
            return round(min(high, max(low, target + direction * step)), 2)

        target, cold, warm = (thing.attributes.get(key) for key in ("temperature", "target_temp_low", "target_temp_high"))
        if isinstance(target, (int, float)):
            await self.call("climate", "set_temperature", entity, temperature=moved(target))
        elif isinstance(cold, (int, float)) and isinstance(warm, (int, float)):
            await self.call("climate", "set_temperature", entity, target_temp_low=moved(cold), target_temp_high=moved(warm))

    async def _do_mode(self, entity: str, mode: str) -> None:
        await self.call("climate", "set_hvac_mode", entity, hvac_mode=mode)

    async def _do_blow(self, entity: str, mode: str) -> None:
        await self.call("climate", "set_fan_mode", entity, fan_mode=mode)

    async def _do_shine(self, key: str, value: Any) -> None:
        if key == "mode" and value in MODES:
            await self.shine({"mode": value})
        elif key in LIMITS and key in self.light:
            low, high = LIMITS[key]
            now = self.light[key]
            step = 1 if value < 0 and now <= 5 and key != "night_from" or value > 0 and now < 5 and key in ("night", "evening", "level", "touch") else abs(value)
            await self.shine({key: min(high, max(low, now + (step if value > 0 else -step)))})

    async def _do_cover(self, entity: str, service: str) -> None:
        if (thing := self._thing(entity)) is None:
            return
        if service == "open_cover" and thing.attributes.get("device_class") in GUARDED_COVERS:
            await self._ask(f"Open {thing.name}?", "Open", ("sure_cover", entity))
        else:
            await self.call("cover", service, entity)

    async def _do_sure_cover(self, entity: str) -> None:
        await self.call("cover", "open_cover", entity)

    async def _do_lock(self, entity: str) -> None:
        thing = self._thing(entity)
        if thing and thing.state in ("locked", "locking"):
            await self._ask(f"Unlock {thing.name}?", "Unlock", ("sure_unlock", entity))
        else:
            await self.call("lock", "lock", entity)

    async def _do_sure_unlock(self, entity: str) -> None:
        await self.call("lock", "unlock", entity)

    async def _do_run(self, entity: str) -> None:
        domain = entity.split(".")[0]
        await self.call(domain, {"button": "press", "input_button": "press", "automation": "trigger"}.get(domain, "turn_on"), entity)

    async def _do_sure_run(self, entity: str, name: str) -> None:
        """Ask before a button starts something; the PIN is only for doors."""
        self.asked += 1
        self.state.window = {"kind": "sure", "title": f"{name}?", "text": "It starts as soon as you say yes.", "yes": "Start", "then": ("run", entity), "id": self.asked}

    async def _do_vacuum(self, entity: str, service: str) -> None:
        await self.call("vacuum", service, entity)

    async def _do_media(self, entity: str, service: str) -> None:
        await self.call("media_player", service, entity)

    # ---- lists

    async def _do_tick(self, entity: str, item: str, done: bool) -> None:
        await self.call("todo", "update_item", entity, item=item, status="completed" if done else "needs_action")

    async def _do_add(self, entity: str) -> None:
        thing = self._thing(entity)
        self.state.window = {"kind": "keys", "title": f"Add to {thing.name if thing else 'the list'}", "keys": "ABC", "typed": "", "then": ("put", entity)}

    def _type(self, title: str, typed: str, yes: str, then: tuple[Any, ...], under: dict[str, Any] | None = None) -> None:
        self.state.window = {"kind": "keys", "title": title, "keys": "abc" if typed else "ABC", "typed": typed, "yes": yes, "then": then, "under": under, "entities": (under or {}).get("entities", ())}

    async def _do_put(self, entity: str, text: str) -> None:
        await self.call("todo", "add_item", entity, item=text)

    def _item(self, entity: str, item: str) -> Any:
        return next((one for one in (self.facts.lists.get(entity) if self.facts else None) or () if one.id == item), None)

    async def _do_item(self, entity: str, item: str) -> None:
        self.state.window = {"kind": "item", "entity": entity, "item": item}

    async def _do_rename(self, entity: str, item: str) -> None:
        if one := self._item(entity, item):
            self._type("Change it", one.text, "Save", ("renamed", entity, item))

    async def _do_renamed(self, entity: str, item: str, text: str) -> None:
        await self.call("todo", "update_item", entity, item=item, rename=text)

    async def _do_annotate(self, entity: str, item: str) -> None:
        if one := self._item(entity, item):
            self._type(f"Note for {one.text}", one.note, "Save", ("annotated", entity, item))

    async def _do_annotated(self, entity: str, item: str, text: str) -> None:
        await self.call("todo", "update_item", entity, item=item, description=text)

    async def _do_delete(self, entity: str, item: str) -> None:
        self.state.window = None
        await self.call("todo", "remove_item", entity, item=item)

    async def _do_more(self, entity: str) -> None:
        self.state.window = {"kind": "more", "entity": entity}

    async def _do_undo_all(self, entity: str) -> None:
        self.state.window = None
        done = [one.id for one in (self.facts.lists.get(entity) if self.facts else None) or () if one.done]
        for item in done:  # one after another: many lists take only one change at a time
            await self.call("todo", "update_item", entity, item=item, status="needs_action")

    async def _do_clean(self, entity: str) -> None:
        self.state.window = None
        await self.call("todo", "remove_completed_items", entity)

    # ---- calendars

    async def _do_calendars(self, card: str) -> None:
        if found := self._card(card):
            self.state.window = {"kind": "calendars", "entities": found["entities"]}

    async def _do_hide(self, entity: str) -> None:
        await self.hide(self.hidden ^ {entity})

    async def _do_event(self, card: str, day: str) -> None:
        if (found := self._card(card)) is None or self.facts is None:
            return
        able = [one for one in found["entities"] if (thing := self._thing(one)) and int(thing.attributes.get("supported_features") or 0) & 1]
        if able:
            hour = min(23, self.facts.now.hour + 1) if day == self.facts.now.date().isoformat() else 12
            self.state.window = {"kind": "event", "entities": able, "entity": next((one for one in able if one not in self.hidden), able[0]), "day": day, "title_": "", "hour": hour, "minute": 0, "long": 60}

    async def _do_event_set(self, key: str, value: Any) -> None:
        if (window := self.state.window) and window["kind"] == "event":
            window[key] = value

    async def _do_event_name(self) -> None:
        if (window := self.state.window) and window["kind"] == "event":
            self._type("What is it?", window["title_"], "Done", ("event_named",), window)

    async def _do_event_named(self, text: str) -> None:
        await self._do_event_set("title_", text)

    async def _do_event_add(self) -> None:
        window = self.state.window
        if not window or window["kind"] != "event" or not window["title_"] or self.facts is None:
            return
        self.state.window = None
        day = date.fromisoformat(window["day"])
        if window["long"]:
            begin = datetime(day.year, day.month, day.day, window["hour"], window["minute"], tzinfo=self.facts.now.tzinfo)
            begin = begin.astimezone(UTC).astimezone(begin.tzinfo)  # an hour that the clocks leave out becomes the next one
            end = (begin.astimezone(UTC) + timedelta(minutes=window["long"])).astimezone(begin.tzinfo)
            when = {"start_date_time": begin.isoformat(), "end_date_time": end.isoformat()}
        else:
            when = {"start_date": day.isoformat(), "end_date": (day + timedelta(days=1)).isoformat()}
        await self.call("calendar", "create_event", window["entity"], summary=window["title_"], **when)

    async def _do_keys(self, keys: str) -> None:
        if (window := self.state.window) and window["kind"] == "keys":
            window["keys"] = keys

    async def _do_key(self, key: str) -> None:
        window = self.state.window
        if not window or window["kind"] != "keys":
            return
        if key == "<":
            window["typed"] = window["typed"][:-1]
        elif len(window["typed"]) < window.get("most", TYPED):
            window["typed"] += key
        if window["keys"] != "123":
            window["keys"] = "abc" if window["typed"] else "ABC"

    # ---- questions

    async def _ask(self, title: str, yes: str, then: tuple[Any, ...]) -> None:
        self.asked += 1
        if self.guard == "off":
            await self.tap(then)
        elif self.guard == "pin":
            self.state.window = {"kind": "pin", "title": title, "typed": "", "then": then, "id": self.asked}
        else:
            self.state.window = {"kind": "sure", "title": title, "text": "It opens as soon as you say yes.", "yes": yes, "then": then, "id": self.asked}

    async def _do_digit(self, key: str) -> None:
        window = self.state.window
        if not window or window["kind"] != "pin":
            return
        window.pop("note", None)
        window["typed"] = window["typed"][:-1] if key == "<" else (window["typed"] + key)[:12]

    async def _do_sure(self, number: int = 0) -> None:
        window = self.state.window
        if not window or window.get("id", 0) != number:
            return  # the yes of an earlier question
        if window["kind"] == "keys":
            self.state.window = window.get("under")
            if (text := " ".join(window["typed"].split())) or window.get("empty"):
                await self.tap((*window["then"], text))
            return
        if window["kind"] == "pin" and (wrong := await self.right_pin(window["typed"])):
            window["typed"], window["note"] = "", wrong
            return
        if self.state.window is not window:
            return  # the rules changed while the PIN was checked
        if window["kind"] in ("pin", "sure"):
            self.state.window = None
            await self.tap(window["then"])
