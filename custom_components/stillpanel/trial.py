"""The editor's “Try it”: the page works, but nothing in the home is switched."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, State

from .code import Answers
from .facts import Event, Facts, Item
from .viewer import Viewer


if TYPE_CHECKING:
    from .hub import Hub


class Trial(Viewer):
    """A page whose taps change only a copy of the states."""

    pretends = True

    def __init__(self, hub: Hub, layout: dict[str, Any], guard: str) -> None:
        """Begin with the home as it is."""
        super().__init__(layout)
        self.guard = guard
        self.hass: HomeAssistant = hub.hass
        self.answers: Answers = hub.answers
        self._light: dict[str, Any] = {}
        self._hidden: set[str] = set()
        self.changes: dict[str, dict[str, Any]] = {}
        self.items: dict[str, list[Item]] = {}
        self.events: dict[str, list[Event]] = {}

    async def serve(self, one: dict[str, Any]) -> bool:
        """Pretend that a service did its work."""
        domain, service = one["service"].split(".", 1)
        data, done = one["data"], False
        ids = data.get("entity_id") or []
        for entity in [ids] if isinstance(ids, str) else ids:
            if (state := self.tried.get(entity) or self.hass.states.get(entity)) and (new := _pretended(domain, service, data, state)):
                self.tried[entity] = State(entity, new[0], {**state.attributes, **new[1]})
                done = True
        for entity, wanted in one["expect"].items():
            if entity in self.tried or (state := self.hass.states.get(entity)) is None:
                continue
            self.tried[entity] = State(entity, state.state, {**state.attributes, **wanted}) if isinstance(wanted, dict) else State(entity, str(wanted[0] if isinstance(wanted, list) else wanted), state.attributes)
            done = True
        if not done:
            self.say(f"Try it: {one['service']} was not called")
        return True

    async def run_program(self, name: str, values: dict[str, Any]) -> bool:
        """Leave it: a program may do anything."""
        self.say(f"Try it: the program “{name}” was not run")
        return True

    async def right_pin(self, typed: str) -> str:
        """Take any PIN."""
        return ""

    @property
    def light(self) -> dict[str, Any]:
        """Return the light settings that are tried."""
        return self._light

    async def shine(self, changes: dict[str, Any]) -> None:
        """Change only the copy."""
        self._light = {**self._light, **changes}

    @property
    def hidden(self) -> set[str]:
        """Return the calendars that are hidden in this trial."""
        return self._hidden

    async def hide(self, calendars: set[str]) -> None:
        """Hide them only here."""
        self._hidden = calendars

    def use(self, facts: Facts) -> None:
        """Lay the changes made here over the real states."""
        for entity, change in self.changes.items():
            if thing := facts.things.get(entity):
                thing.state, thing.text = change.get("state", thing.state), change.get("text", thing.text)
                thing.attributes = {**thing.attributes, **change.get("attributes", {})}
        for entity, items in self.items.items():
            if entity in facts.lists:
                facts.lists[entity] = items
        for entity, events in self.events.items():
            if facts.events.get(entity) is not None:
                facts.events[entity] = [*(facts.events[entity] or ()), *events]
            for (one, month), known in facts.months.items():
                if one == entity and known is not None:
                    facts.months[one, month] = [*known, *events]
        facts.off, facts.light = self._hidden, self._light
        self.facts = facts

    def _set(self, entity: str, state: str, text: str, **attributes: Any) -> None:
        kept = self.changes.setdefault(entity, {"attributes": {}})
        kept["state"], kept["text"] = state, text
        kept["attributes"].update(attributes)

    async def call(self, domain: str, service: str, entity: str, **data: Any) -> None:
        """Pretend to do it."""
        thing = self._thing(entity)
        if domain == "todo":
            self._todo(service, entity, data)
        elif domain == "calendar":
            timed = "start_date_time" in data
            begin, end = (datetime.fromisoformat(data[f"{key}_date_time" if timed else f"{key}_date"]) for key in ("start", "end"))
            zone = self.facts.now.tzinfo if self.facts else None
            self.events.setdefault(entity, []).append(Event(begin if timed else begin.replace(tzinfo=zone), end if timed else end.replace(tzinfo=zone), not timed, data["summary"]))
        elif thing is None:
            return
        elif service == "select_next":
            choices = thing.attributes.get("options") or [thing.state]
            following = choices[(choices.index(thing.state) + 1) % len(choices)] if thing.state in choices else choices[0]
            self._set(entity, following, following)
        elif service == "turn_off":
            self._set(entity, "off", "Off")
        elif domain == "light":
            level = data.get("brightness_pct", thing.level or 100)
            extra = {"color_temp_kelvin": data["color_temp_kelvin"]} if "color_temp_kelvin" in data else {}
            self._set(entity, "on", f"{level}%" if thing.dims else "On", brightness=round(level * 2.55), **extra)
        elif service == "turn_on" and domain not in ("scene", "script"):
            self._set(entity, "on", "On")
        elif domain == "climate":
            if service == "set_hvac_mode":
                self._set(entity, data["hvac_mode"], "Off" if data["hvac_mode"] == "off" else thing.text, hvac_action="off" if data["hvac_mode"] == "off" else None)
            elif service == "set_fan_mode":
                self._set(entity, thing.state, thing.text, fan_mode=data["fan_mode"])
            else:
                self._set(entity, thing.state, f"{data['temperature']:g}°" if "temperature" in data else thing.text, **data)
        elif domain == "cover" and service != "stop_cover":
            opened = service == "open_cover"
            self._set(entity, "open" if opened else "closed", "Open" if opened else "Closed", current_position=100 if opened else 0)
        elif domain == "lock":
            self._set(entity, f"{service}ed", f"{service}ed".capitalize())
        elif domain == "vacuum":
            state = {"start": "cleaning", "pause": "paused"}.get(service, "docked")
            self._set(entity, state, state.capitalize())
        elif domain == "media_player" and service == "media_play_pause":
            state = "paused" if thing.state == "playing" else "playing"
            self._set(entity, state, state.capitalize())

    def _todo(self, service: str, entity: str, data: dict[str, Any]) -> None:
        items = [Item(i.id, i.text, i.done, i.due, i.note) for i in (self.items[entity] if entity in self.items else None) or (self.facts.lists.get(entity) if self.facts else None) or []]
        if service == "add_item":
            items.append(Item(f"new{len(items)}", data["item"], False))
        for item in items:
            if service == "update_item" and item.id == data["item"]:
                item.done = data["status"] == "completed" if "status" in data else item.done
                item.text, item.note = data.get("rename", item.text), data.get("description", item.note)
        if service == "remove_item":
            items = [item for item in items if item.id != data["item"]]
        if service == "remove_completed_items":
            items = [item for item in items if not item.done]
        self.items[entity] = items


def _pretended(domain: str, service: str, data: dict[str, Any], state: State) -> tuple[str, dict[str, Any]] | None:
    """Return the state and the attributes an entity would have after a service, or None when nobody can tell."""
    if service in ("turn_on", "turn_off", "toggle") and state.domain not in ("script", "scene"):
        on = service == "turn_on" or service == "toggle" and state.state != "on"
        level = data.get("brightness", round(data["brightness_pct"] * 2.55) if "brightness_pct" in data else state.attributes.get("brightness") or 255)
        return ("on" if on else "off"), ({"brightness": level if on else None} if state.domain == "light" else {})
    if service in ("set_value", "select_option"):
        return str(data.get("value", data.get("option", state.state))), {}
    if domain == "climate" and service == "set_hvac_mode":
        return str(data.get("hvac_mode", state.state)), {}
    if domain == "climate":
        return state.state, {key: value for key, value in data.items() if key != "entity_id"}
    if (fixed := {"open_cover": "open", "close_cover": "closed", "lock": "locked", "unlock": "unlocked", "media_play": "playing", "media_pause": "paused"}.get(service)) and domain in ("cover", "lock", "media_player"):
        return fixed, {}
    return None
