"""Reads Home Assistant for the cards: states, rooms, events, lists, forecasts and history."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from datetime import date, datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.components.sensor import async_rounded_state
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from . import rooms as room_pages
from .cards import View
from .facts import Day, Event, Facts, Item, Room, Thing
from .model import KINDS, RUNS

_LOGGER = logging.getLogger(__name__)
DOMAINS = frozenset(domain for kind in KINDS.values() for domain in kind.domains)
DAYS_AHEAD = 45
SUNDAY_FIRST = frozenset(("US", "CA", "MX", "BR", "JP", "IL", "IN", "KR", "TW", "HK", "PH", "ZA", "AU"))
CLOCK_12 = frozenset(("US", "CA", "AU", "NZ", "PH", "IN", "PK", "EG", "CO"))

BINARY = {
    "battery": ("Low", "Normal"), "battery_charging": ("Charging", "Not charging"), "carbon_monoxide": ("Gas", "Clear"), "cold": ("Cold", "Normal"), "connectivity": ("Connected", "Disconnected"), "door": ("Open", "Closed"), "garage_door": ("Open", "Closed"),
    "gas": ("Gas", "Clear"), "heat": ("Hot", "Normal"), "light": ("Light", "Dark"), "lock": ("Unlocked", "Locked"), "moisture": ("Wet", "Dry"), "motion": ("Motion", "Clear"), "moving": ("Moving", "Still"), "occupancy": ("Somebody", "Nobody"), "opening": ("Open", "Closed"),
    "plug": ("Plugged in", "Unplugged"), "power": ("Power", "No power"), "presence": ("Home", "Away"), "problem": ("Problem", "OK"), "running": ("Running", "Stopped"), "safety": ("Unsafe", "Safe"), "smoke": ("Smoke", "Clear"), "sound": ("Sound", "Quiet"), "tamper": ("Tampered", "OK"),
    "update": ("Update", "Up to date"), "vibration": ("Vibration", "Still"), "window": ("Open", "Closed"),
}  # fmt: skip
ICON = {
    "light": "bright", "switch": "plug", "fan": "fan", "input_boolean": "tune", "humidifier": "drop", "siren": "alert", "sensor": "graph", "binary_sensor": "ok", "cover": "window", "lock": "lock", "climate": "temp", "vacuum": "vac", "media_player": "music", "person": "person",
    "input_number": "tune", "number": "tune", "input_select": "list", "select": "list", "alarm_control_panel": "shield", "valve": "drop", "water_heater": "temp", "sun": "sun", "update": "reader", "scene": "star", "script": "play", "button": "play", "input_button": "play", "automation": "play",
    "calendar": "cal", "todo": "list", "weather": "w_partly",
}  # fmt: skip
CLASS_ICON = {
    "temperature": "temp", "humidity": "drop", "moisture": "drop", "power": "plug", "energy": "plug", "current": "plug", "voltage": "plug", "battery": "bat", "carbon_dioxide": "wind", "pm25": "wind", "aqi": "wind", "door": "door", "garage_door": "garage", "garage": "garage", "gate": "garage",
    "window": "window", "opening": "window", "motion": "person", "occupancy": "person", "presence": "person", "smoke": "alert", "gas": "alert", "problem": "alert", "connectivity": "net", "illuminance": "sun", "timestamp": "clk", "outlet": "plug", "lock": "lock", "speaker": "music", "wind_speed": "wind", "precipitation": "w_rainy",
}  # fmt: skip
SKY = {
    "clear-night": "w_clear", "cloudy": "w_cloudy", "fog": "w_cloudy", "hail": "w_snowy", "lightning": "w_rainy", "lightning-rainy": "w_rainy", "partlycloudy": "w_partly", "pouring": "w_rainy", "rainy": "w_rainy", "snowy": "w_snowy", "snowy-rainy": "w_snowy", "sunny": "w_sunny", "windy": "wind",
    "windy-variant": "wind", "exceptional": "alert",
}  # fmt: skip
KEPT = (
    "brightness", "color_temp_kelvin", "supported_color_modes", "current_temperature", "temperature", "target_temp_step", "min_temp", "max_temp", "current_position", "device_class", "supported_features", "media_title", "media_artist",
    "hvac_modes", "hvac_action", "fan_mode", "fan_modes", "target_temp_low", "target_temp_high", "humidity", "wind_speed", "wind_speed_unit",
)  # fmt: skip


def _plain(text: str) -> str:
    text = text.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def _when(value: str, clock24: bool) -> str:
    """Return a time of a sensor; some devices report the year 1 for never."""
    at = dt_util.parse_datetime(value)
    if at is None:
        return value
    if at.year < 1971:
        return "Never"
    try:
        at = dt_util.as_local(at)
    except (OverflowError, ValueError):
        return value
    return f"{at:%b} {at.day}, {Facts(now=at, clock24=clock24).time(at)}"


def state_text(hass: HomeAssistant, state: State, clock24: bool = True) -> str:
    """Return a state as a person reads it."""
    value, attributes = state.state, state.attributes
    if value == "unavailable":
        return "Not available"
    if value == "unknown":
        return "Unknown"
    if state.domain == "light" and value == "on":
        bright = attributes.get("brightness")
        return "On" if bright is None else f"{max(1, round(bright / 2.55))}%"
    if state.domain == "cover":
        position = attributes.get("current_position")
        return f"{position}% open" if value == "open" and position not in (None, 100) else _plain(value)
    if state.domain == "binary_sensor":
        names = BINARY.get(attributes.get("device_class") or "", ("On", "Off"))
        return names[0] if value == "on" else names[1]
    if state.domain == "climate" and value != "off" and isinstance(attributes.get("temperature"), (int, float)):
        return f"{attributes['temperature']:g}°"
    if state.domain == "person":
        return {"home": "Home", "not_home": "Away"}.get(value, value)
    if attributes.get("device_class") == "timestamp":
        return _when(value, clock24)
    if state.domain in ("sensor", "number", "input_number"):
        if state.domain == "sensor":
            value = async_rounded_state(hass, state.entity_id, state)
        unit = attributes.get("unit_of_measurement")
        if unit:
            return f"{value}{unit}" if unit in ("%", "°") else f"{value} {unit}"
        return value if any(char.isdigit() for char in value) else _plain(value)
    if state.domain in ("scene", "script", "button", "input_button", "automation", "calendar"):
        return ""
    return _plain(value)


class Home:
    """The home as the cards see it. Slow answers are kept for a while."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Remember Home Assistant."""
        self.hass = hass
        self._kept: dict[tuple[str, str], tuple[float, Any]] = {}
        self._asked: dict[tuple[str, str], asyncio.Task[Any]] = {}

    @property
    def clock24(self) -> bool:
        """Tell whether people here read 19:50 or 7:50 PM."""
        return self.hass.config.country not in CLOCK_12

    def _area(self, entity: er.RegistryEntry | None) -> str:
        if entity is None:
            return ""
        if entity.area_id:
            return entity.area_id
        device = dr.async_get(self.hass).async_get(entity.device_id) if entity.device_id else None
        return (device.area_id if device else None) or ""

    def thing(self, entity_id: str) -> Thing | None:
        """Return one entity, or None when Home Assistant does not know it."""
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        attributes = {key: state.attributes[key] for key in KEPT if key in state.attributes}
        if attributes.get("supported_color_modes"):
            attributes["supported_color_modes"] = [str(mode) for mode in attributes["supported_color_modes"]]
        if state.domain == "climate" and not attributes.get("target_temp_step") and self.hass.config.units.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            attributes["target_temp_step"] = 1  # Home Assistant rounds to whole degrees there
        kind = str(attributes.get("device_class") or "")
        icon = SKY.get(state.state, "w_partly") if state.domain == "weather" else CLASS_ICON.get(kind) or ICON.get(state.domain, "dots")
        return Thing(entity_id, state.name, state.state, state_text(self.hass, state, self.clock24), icon, self._area(er.async_get(self.hass).async_get(entity_id)), attributes)

    def entities(self) -> list[dict[str, str]]:
        """Return everything a card can show, for the editor."""
        registry, areas = er.async_get(self.hass), ar.async_get(self.hass)
        found = []
        for state in self.hass.states.async_all(DOMAINS):
            entry = registry.async_get(state.entity_id)
            if entry and (entry.hidden_by or entry.entity_category == er.EntityCategory.CONFIG):
                continue
            thing = self.thing(state.entity_id)
            if thing is None:
                continue
            area = areas.async_get_area(thing.area) if thing.area else None
            source = ""
            if state.domain in ("todo", "calendar") and entry and entry.platform:
                source = _plain(entry.platform)
            found.append({"id": thing.id, "name": thing.name, "area": area.name if area else source, "text": thing.text, "icon": thing.icon, "class": str(thing.attributes.get("device_class") or "")})
        return sorted(found, key=lambda one: (not one["area"], one["area"].casefold(), one["name"].casefold()))

    def rooms(self) -> dict[str, Room]:
        """Return the areas with their lamps and thermometer."""
        rooms = {area.id: Room(area.id, area.name, temperature=area.temperature_entity_id or "") for area in ar.async_get(self.hass).async_list_areas()}
        registry = er.async_get(self.hass)
        for state in self.hass.states.async_all(room_pages.ORDER):
            entry = registry.async_get(state.entity_id)
            if entry is None or entry.hidden_by or entry.entity_category or not (room := rooms.get(self._area(entry))):
                continue
            room.things.append(state.entity_id)
            if state.domain == "light":
                room.lights.append(state.entity_id)
            elif state.domain == "sensor" and not room.temperature and state.attributes.get("device_class") == "temperature":
                room.temperature = state.entity_id
        for room in rooms.values():
            room.lights.sort()
        return rooms

    def room_page(self, area: str, grid: tuple[int, int]) -> list[list[dict[str, Any]]]:
        """Return the cards that show everything in a room, on one page or more."""
        room = self.rooms().get(area) or Room(area, "This room is gone")
        ids = [*room.things, *([room.temperature] if room.temperature and room.temperature not in room.things else [])]
        things = [thing for one in ids if (thing := self.thing(one))]
        return room_pages.pages(area, room.name, things, grid, room.temperature if any(thing.id == room.temperature for thing in things) else "")

    def made(self, area: str, grid: tuple[int, int], view: View) -> list[dict[str, Any]]:
        """Return the page of a room that a reader has open."""
        found = self.room_page(area, grid)
        cards = found[min(view.pages.get("room", 0), len(found) - 1)]
        cards[0]["options"]["pages"] = len(found)
        return cards

    # ---- what a page needs

    async def facts(self, cards: Iterable[dict[str, Any]], window: dict[str, Any] | None = None, patience: float | None = None, view: View | None = None) -> Facts:
        """Return everything the cards of a page and its window ask for."""
        facts = Facts(now=dt_util.now(), clock24=self.clock24, sunday_first=self.hass.config.country in SUNDAY_FIRST)
        cards = list(cards)
        ids = {entity for card in cards for entity in card["entities"]}
        if window:
            ids |= {*window.get("entities", ()), *([window["entity"]] if "entity" in window else [])}
        for card in cards:
            ids |= {card["options"][key] for key in RUNS if key in card["options"]}
        if any(card["options"].get("area") for card in cards):
            facts.rooms = self.rooms()
            for card in cards:
                if card["kind"] == "room" and (room := facts.rooms.get(card["options"].get("area"))):
                    ids |= {*room.lights, room.temperature} - {""}
        facts.things = {entity: thing for entity in ids if (thing := self.thing(entity))}
        jobs: list[Awaitable[None]] = []

        def job(into: dict[Any, Any], key: Any, entity: str, topic: str, seconds: float, ask: Callable[[], Awaitable[Any]]) -> None:
            async def run() -> None:
                into[key] = await self._keep((entity, topic), seconds, ask, patience)

            jobs.append(run())

        for card in cards:
            for entity in card["entities"]:
                if entity not in facts.things:
                    continue
                if card["kind"] == "agenda":
                    job(facts.events, entity, entity, "events", 300, lambda entity=entity: self._events(entity))
                    if card["options"].get("look") == "planner" and (turned := view.pages.get(card["id"], 0) if view else 0):
                        at = facts.now.year * 12 + facts.now.month - 1 + turned
                        first = date(at // 12, at % 12 + 1, 1)
                        job(facts.months, (entity, f"{first:%Y-%m}"), entity, f"{first:%Y-%m}", 300, lambda entity=entity, first=first: self._events(entity, first))
                elif card["kind"] == "list":
                    job(facts.lists, entity, entity, "items", 20, lambda entity=entity: self._items(entity))
                elif card["kind"] == "weather" and card["options"].get("look") in ("days", "full"):
                    job(facts.weather, entity, entity, "days", 1800, lambda entity=entity: self._forecast(entity))
                    if card["options"]["look"] == "full":
                        job(facts.hours, entity, entity, "hours", 1800, lambda entity=entity: self._hours(entity))
                elif card["kind"] == "log":
                    job(facts.changes, entity, entity, "changes", 60, lambda entity=entity: self._changes(entity))
                elif card["kind"] == "graph":
                    span = card["options"].get("look", "day")
                    if span == "both":
                        span = "week" if view and view.pages.get(card["id"], 0) == 1 else "day"
                    job(facts.history, (entity, span), entity, span, 600, lambda entity=entity, span=span: self._history(entity, span))
        await asyncio.gather(*jobs)
        return facts

    def forget(self, entity: str) -> None:
        """Ask again next time: the entity has changed."""
        for key in [key for key in {*self._kept, *self._asked} if key[0] == entity and key[1] not in ("days", "hours", "day", "week")]:
            self._asked.pop(key, None)  # an answer on its way is already old
            if key in self._kept:
                self._kept[key] = (0.0, self._kept[key][1])

    async def _keep(self, key: tuple[str, str], seconds: float, ask: Callable[[], Awaitable[Any]], patience: float | None = None) -> Any:
        """Return a kept answer, or ask once for everybody who waits."""
        if (kept := self._kept.get(key)) and kept[0] > time.monotonic():
            return kept[1]
        if (task := self._asked.get(key)) is None:

            async def run() -> Any:
                try:
                    async with asyncio.timeout(8):
                        answer = await ask()
                except Exception as err:  # noqa: BLE001 - other integrations may fail in any way
                    _LOGGER.debug("No answer for %s: %s", key[0], err)
                    until, answer = 60.0, kept[1] if kept else None
                else:
                    until = seconds
                if self._asked.get(key) is asyncio.current_task():
                    self._kept[key] = (time.monotonic() + until, answer)
                    del self._asked[key]
                return answer

            task = self._asked[key] = self.hass.async_create_background_task(run(), "stillpanel asks", eager_start=False)
        done, _ = await asyncio.wait([task], timeout=patience)  # the task goes on; the next question gets its answer
        return task.result() if done else kept[1] if kept else None

    async def _call(self, domain: str, service: str, entity: str, **data: Any) -> dict[str, Any]:
        answer = await self.hass.services.async_call(domain, service, {"entity_id": entity, **data}, blocking=True, return_response=True)
        return (answer or {}).get(entity) or {}  # type: ignore[return-value]

    async def _events(self, entity: str, month: date | None = None) -> list[Event]:
        today = dt_util.start_of_local_day(month)
        begin = today.replace(day=1) - timedelta(days=7)
        answer = await self._call("calendar", "get_events", entity, start_date_time=begin.isoformat(), end_date_time=(today + timedelta(days=DAYS_AHEAD)).isoformat())
        return [Event(_moment(event["start"]), _moment(event["end"]), "T" not in str(event["start"]), str(event.get("summary") or "Event")) for event in answer.get("events", ())]

    async def _items(self, entity: str) -> list[Item]:
        answer = await self._call("todo", "get_items", entity, status=["needs_action", "completed"])
        items = [Item(str(item.get("uid") or item["summary"]), str(item.get("summary") or ""), item.get("status") == "completed", _due(item.get("due")), str(item.get("description") or "")) for item in answer.get("items", ())]
        return [item for item in items if not item.done] + [item for item in items if item.done]

    async def _forecast(self, entity: str) -> list[Day]:
        state = self.hass.states.get(entity)
        can = state.attributes.get("supported_features") or 0 if state else 0
        kind = "daily" if can & 1 or not can & 6 else "twice_daily" if can & 4 else "hourly"
        answer = await self._call("weather", "get_forecasts", entity, type=kind)
        today, days = dt_util.now().date(), {}
        for one in answer.get("forecast", ()):
            days.setdefault((at := _moment(one["datetime"])).date(), []).append((at, one))
        return [_day(day, found) for day, found in sorted(days.items()) if day >= today]

    async def _hours(self, entity: str) -> list[tuple[datetime, str, float | None]]:
        """Return the weather of the next hours, three hours apart."""
        state = self.hass.states.get(entity)
        if not state or not (state.attributes.get("supported_features") or 0) & 2:
            return []
        answer = await self._call("weather", "get_forecasts", entity, type="hourly")
        found = [(at, one) for one in answer.get("forecast", ()) if (at := _moment(one["datetime"])) > dt_util.now()]
        return [(at, SKY.get(one.get("condition") or "", "w_partly"), one.get("temperature")) for at, one in found[2::3]][:6]

    async def _changes(self, entity: str) -> list[tuple[datetime, str]]:
        """Return what an entity was in the last 24 hours, the newest first."""
        end = dt_util.utcnow()
        begin = end - timedelta(days=1)

        def read() -> list[State]:
            return [state for state in get_significant_states(self.hass, begin, end, [entity], None, False, False).get(entity, []) if isinstance(state, State)]

        out: list[tuple[datetime, str]] = []
        last = ""
        for state in await get_instance(self.hass).async_add_executor_job(read):
            text = state_text(self.hass, state, self.clock24)
            if state.state not in ("unknown", "unavailable") and text != last:
                if last:  # the first is only what it was when the day began
                    out.append((dt_util.as_local(state.last_changed), text))
                last = text
        return out[::-1][:60]

    async def _history(self, entity: str, span: str) -> list[tuple[float, float]]:
        end = dt_util.utcnow()
        begin = end - timedelta(days=7 if span == "week" else 1)

        def read() -> list[tuple[float, float]]:
            states = get_significant_states(self.hass, begin, end, [entity], None, True, False, True, True).get(entity, [])
            points = []
            for state in states:
                value, at = (state["state"], state["last_changed"]) if isinstance(state, dict) else (state.state, state.last_changed)
                at = dt_util.parse_datetime(at) if isinstance(at, str) else at
                try:
                    points.append((max(0.0, (at - begin) / (end - begin)), float(value)))
                except (TypeError, ValueError):
                    continue
            return _fewer(points)

        return await get_instance(self.hass).async_add_executor_job(read)


def _day(day: date, found: list[tuple[datetime, dict[str, Any]]]) -> Day:
    """Make one day of its forecast, of day and night, or of its hours."""
    warm = [one["temperature"] for _, one in found if isinstance(one.get("temperature"), (int, float))]
    cold = [one["templow"] for _, one in found if isinstance(one.get("templow"), (int, float))]
    noon = min(found, key=lambda pair: (pair[1].get("is_daytime") is False, abs(pair[0].hour - 13)))[1]
    low = min([*cold, *warm]) if cold or len(warm) > 1 else None
    return Day(day, SKY.get(noon.get("condition") or "", "w_partly"), max(warm) if warm else None, low)


def _fewer(points: list[tuple[float, float]], most: int = 180) -> list[tuple[float, float]]:
    """Return the averages of short spans, and the last value up to now."""
    if not points:
        return []
    groups: dict[int, list[tuple[float, float]]] = {}
    for at, value in points:
        groups.setdefault(min(most - 1, int(at * most)), []).append((at, value))
    out = [(sum(a for a, _ in group) / len(group), sum(v for _, v in group) / len(group)) for _, group in sorted(groups.items())]
    return [*out, (1.0, points[-1][1])]


def _moment(value: Any) -> datetime:
    """Return a local time for a date or a date with time."""
    if isinstance(value, str):
        value = (dt_util.parse_datetime(value) if "T" in value or " " in value else None) or dt_util.parse_date(value)
    if isinstance(value, datetime):
        return dt_util.as_local(value)
    if isinstance(value, date):
        return dt_util.start_of_local_day(value)
    raise ValueError("not a time")


def _due(value: Any) -> date | None:
    try:
        return _moment(value).date() if value else None
    except ValueError:
        return None
