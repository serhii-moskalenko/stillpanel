"""A made-up home: for the samples in the editor's library and for the tests."""

from __future__ import annotations

from datetime import datetime, timedelta
import math
from typing import Any

from .facts import Day, Event, Facts, Item, Room, Thing
from .model import KINDS

DIMS = {"supported_color_modes": ["color_temp"]}


def facts(now: datetime | None = None) -> Facts:
    """Return the made-up home at a moment."""
    now = now or datetime(2026, 12, 30, 19, 50)
    today = now.date()

    def at(day: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(today + timedelta(days=day), datetime.min.time(), now.tzinfo) + timedelta(hours=hour, minutes=minute)

    things = [
        Thing("light.ceiling", "Ceiling light", "on", "80%", "bright", "living", {"brightness": 204, "color_temp_kelvin": 2700, **DIMS}),
        Thing("light.floor", "Floor lamp", "on", "40%", "bright", "living", {"brightness": 102, **DIMS}),
        Thing("light.porch", "Porch", "off", "Off", "bright", "hall", {"supported_color_modes": ["onoff"]}),
        Thing("switch.coffee", "Coffee maker", "off", "Off", "plug", "kitchen"),
        Thing("switch.tree", "Tree lights", "on", "On", "plug", "living"),
        Thing("climate.house", "Heating", "heat", "21.5°", "temp", "hall", {"current_temperature": 21.4, "temperature": 21.5, "min_temp": 7, "max_temp": 30, "hvac_modes": ["off", "heat", "cool", "auto"], "hvac_action": "heating", "fan_mode": "auto", "fan_modes": ["auto", "on", "low"]}),
        Thing("cover.blinds", "Blinds", "open", "70% open", "window", "living", {"current_position": 70, "supported_features": 15}),
        Thing("cover.garage", "Garage door", "closed", "Closed", "garage", "garage", {"device_class": "garage"}),
        Thing("lock.front", "Front door", "locked", "Locked", "lock", "hall"),
        Thing("vacuum.robot", "Robot vacuum", "docked", "Docked", "vac", "hall"),
        Thing("media_player.kitchen", "Kitchen speaker", "playing", "Playing", "music", "kitchen", {"media_title": "Morning jazz", "media_artist": "The Quiet Trio"}),
        Thing("weather.home", "Home", "partlycloudy", "Partly cloudy", "w_partly", "", {"temperature": 4.2, "humidity": 62, "wind_speed": 11, "wind_speed_unit": "km/h"}),
        Thing("sensor.warmth", "Living room", "21.8", "21.8 °C", "temp", "living"),
        Thing("sensor.damp", "Living room humidity", "41", "41%", "drop", "living", {"device_class": "humidity"}),
        *(Thing(f"sensor.battery_{i}", name, str(value), f"{value}%", "bat", "hall", {"device_class": "battery"}) for i, (name, value) in enumerate((("Front door", 12), ("Hall button", 48), ("Garage door", 56), ("Bedroom window", 71), ("Stairs motion", 88)))),
        Thing("sensor.power", "Power now", "640", "640 W", "plug", "garage"),
        Thing("binary_sensor.door", "Front door", "off", "Closed", "door", "hall", {"device_class": "door"}),
        Thing("binary_sensor.balcony", "Balcony door", "on", "Open", "door", "living", {"device_class": "door"}),
        Thing("scene.movie", "Movie evening", "2026-12-29", "", "star", "living"),
        Thing("script.night", "Good night", "off", "", "moon", "hall"),
        Thing("calendar.family", "Family", "off", "", "cal", "", {"supported_features": 1}),
        Thing("calendar.work", "Work", "off", "", "cal"),
        Thing("todo.shopping", "Shopping", "5", "5", "list", "", {"supported_features": 79}),
        Thing("todo.chores", "Chores", "3", "3", "list", "", {"supported_features": 15}),
    ]
    return Facts(
        now=now,
        light={"mode": "sun", "level": 30, "evening": 30, "night": 5, "night_from": 23, "after_sunset": 0, "after_sunrise": 30, "touch": 30, "touched": True},
        hours={"weather.home": [(now.replace(minute=0) + timedelta(hours=2 + 3 * i), icon, warm) for i, (icon, warm) in enumerate((("w_partly", 4), ("w_cloudy", 3), ("w_snowy", 1), ("w_snowy", 0), ("w_clear", -1), ("w_sunny", 1)))]},
        changes={"binary_sensor.door": [(now - timedelta(minutes=12), "Closed"), (now - timedelta(minutes=14), "Open"), (now - timedelta(hours=5), "Closed")], "binary_sensor.balcony": [(now - timedelta(minutes=40), "Open")], "lock.front": [(now - timedelta(minutes=11), "Locked")]},
        things={thing.id: thing for thing in things},
        rooms={
            "living": Room("living", "Living room", ["light.ceiling", "light.floor"], "sensor.warmth"),
            "hall": Room("hall", "Hall", ["light.porch"]),
            "garage": Room("garage", "Garage"),
        },
        events={
            "calendar.family": [
                Event(at(0, 20), at(0, 21), False, "Piano lesson"),
                Event(at(1, 19), at(1, 22), False, "Dinner with friends"),
                Event(at(2, 0), at(3, 0), True, "New Year’s Day"),
                Event(at(5, 16), at(5, 17), False, "Swimming"),
                Event(at(6, 10, 30), at(6, 11), False, "Dentist"),
            ],
            "calendar.work": [Event(at(0, 10), at(0, 11), False, "Weekly plan")],
        },
        lists={
            "todo.shopping": [Item(str(i), text, i in (2, 6)) for i, text in enumerate(("Apples", "Tomatoes", "Milk", "Eggs", "Bread", "Coffee", "Rice"))],
            "todo.chores": [Item("a", "Water the plants", False, today), Item("b", "Change the filter", False, today - timedelta(days=2)), Item("c", "Call the plumber", False, today + timedelta(days=4)), Item("d", "Sort the photos", False)],
        },
        weather={"weather.home": [Day(today + timedelta(days=i), icon, high, low) for i, (icon, high, low) in enumerate((("w_partly", 5, 1), ("w_snowy", 1, -3), ("w_sunny", 2, -4), ("w_cloudy", 4, 0), ("w_rainy", 6, 2), ("w_rainy", 7, 3), ("w_cloudy", 5, 1)))]},
        history={("sensor.warmth", span): [(i / 60, 21 - 1.4 * math.sin(i / speed + 1) + 0.4 * math.sin(i / 7)) for i in range(61)] for span, speed in (("day", 11), ("week", 4.2))},
    )


FIRST = {"light": "light.ceiling", "tile": "switch.tree", "climate": "climate.house", "cover": "cover.blinds", "lock": "lock.front", "action": "scene.movie", "vacuum": "vacuum.robot", "media": "media_player.kitchen", "list": "todo.shopping", "sensor": "sensor.warmth", "graph": "sensor.warmth", "status": "binary_sensor.door", "agenda": "calendar.family", "weather": "weather.home"}

MANY = {"bars": [f"sensor.battery_{i}" for i in range(5)], "log": ["binary_sensor.door", "binary_sensor.balcony", "lock.front"], "back": ["sensor.warmth", "sensor.damp"], "page": ["light.ceiling", "light.floor"]}


def card(kind: str, w: int = 1, h: int = 1, **options: Any) -> dict[str, Any]:
    """Return a card of a kind that shows something of the made-up home."""
    looks = KINDS[kind].looks
    usual = {"look": next(iter(looks))} if looks else {}
    if kind == "room":
        usual["area"] = "living"
    if kind == "page":
        usual |= {"area": "living", "name": "Living room", "icon": "sofa"}
    if kind == "section":
        usual["title"] = "Living room"
    if kind == "text":
        usual["text"] = "Good morning"
    return {"id": "sample", "kind": kind, "x": 0, "y": 0, "w": w, "h": h, "entities": [*MANY[kind]] if kind in MANY else [FIRST[kind]] if kind in FIRST else [], "options": {**usual, **options}}



def stand_in(one: dict[str, Any], nth: int = 0) -> dict[str, Any]:
    """Return a card that has no device yet with one of the made-up home. nth: which of the lamps of a page it is."""
    like = card(one["kind"], one["w"], one["h"], **{key: value for key, value in one["options"].items() if value != ""})
    return {**one, "options": like["options"], "entities": ["light.floor"] if one["kind"] == "light" and nth % 2 else like["entities"]}


def _put(kind: str, x: int, y: int, w: int, h: int, **options: Any) -> dict[str, Any]:
    return {"kind": kind, "x": x, "y": y, "w": w, "h": h, "options": options}


TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "name": "Hallway",
        "hint": "Three tabs: rooms, lists, weather",
        "tabs": [
            {"name": "Home", "icon": "home", "cards": [_put("clock", 0, 0, 8, 4, look="date"), _put("weather", 8, 0, 4, 2), _put("status", 8, 2, 4, 2), _put("section", 0, 4, 12, 7, title="Lights", look="frame"), _put("light", 0, 5, 12, 3), _put("light", 0, 8, 12, 3), _put("agenda", 0, 11, 12, 5)]},
            {"name": "Lists", "icon": "list", "cards": [_put("list", 0, 0, 12, 12), _put("action", 0, 12, 6, 4), _put("action", 6, 12, 6, 4)]},
            {"name": "Weather", "icon": "w_partly", "cards": [_put("weather", 0, 0, 12, 5, look="days"), _put("graph", 0, 5, 12, 7), _put("sensor", 0, 12, 6, 4, box=True), _put("sensor", 6, 12, 6, 4, box=True)]},
        ],
    },
    {
        "name": "Bedside",
        "hint": "One page, no tabs",
        "tabs": [{"name": "Bedroom", "icon": "bed", "cards": [_put("clock", 0, 0, 12, 6, look="date"), _put("light", 0, 6, 12, 4), _put("climate", 0, 10, 12, 3), _put("action", 0, 13, 6, 3), _put("tile", 6, 13, 6, 3)]}],
    },
    {
        "name": "Kitchen",
        "hint": "Two tabs: today and shopping",
        "tabs": [
            {"name": "Today", "icon": "cal", "cards": [_put("clock", 0, 0, 7, 5, look="analog"), _put("date", 7, 0, 5, 5), _put("agenda", 0, 5, 12, 7), _put("media", 0, 12, 12, 4)]},
            {"name": "Shopping", "icon": "shop", "cards": [_put("list", 0, 0, 12, 16)]},
        ],
    },
)  # fmt: skip
"""Whole pages to begin with, on the 12 by 16 squares of a 6-inch reader. Every card asks for its device. A new template is one more entry here."""


def filled(tabs: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a template as a layout that shows the made-up home."""
    out = []
    for i, tab in enumerate(tabs):
        cards = [{**card(one["kind"], one["w"], one["h"], **one["options"]), "x": one["x"], "y": one["y"], "id": f"{i}-{n}"} for n, one in enumerate(tab["cards"])]
        lamps = [one for one in cards if one["kind"] == "light"]
        if len(lamps) > 1:
            lamps[1]["entities"] = ["light.floor"]
        out.append({"id": f"tab{i}", "name": tab["name"], "icon": tab["icon"], "cards": cards})
    return {"tabs": out, "bar": "bottom", "labels": "both", "position": "up"}
