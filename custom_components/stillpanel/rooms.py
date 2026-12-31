"""Makes the page of a room from its devices: what a tap on the name of a room opens, and a start for an own page."""

from __future__ import annotations

from typing import Any

from .facts import Thing
from .model import KINDS

FIRST = ("temperature", "humidity")
WORTH = ("carbon_dioxide", "pm25", "illuminance", "power", "moisture", "aqi", "volatile_organic_compounds")
"""Sensors besides temperature and humidity that people look at."""
ORDER = ("light", "switch", "fan", "input_boolean", "humidifier", "siren", "climate", "cover", "valve", "lock", "media_player", "vacuum", "water_heater", "select", "input_select", "binary_sensor", "sensor")
"""Scenes and scripts are left out: they may do anything, also open a door. Who wants one puts it on an own page."""
WIDE = {"climate": "climate", "cover": "cover", "media_player": "media", "vacuum": "vacuum"}


def worth(thing: Thing) -> bool:
    """Tell whether a device belongs on the page of its room."""
    if thing.domain == "sensor":
        return thing.attributes.get("device_class") in (*FIRST, *WORTH)
    if thing.domain == "binary_sensor":
        return thing.attributes.get("device_class") not in ("connectivity", "update", "battery", "problem", "tamper", "running", "power", "plug")
    return thing.domain in ORDER


def pages(area: str, name: str, things: list[Thing], grid: tuple[int, int], warm: str = "") -> list[list[dict[str, Any]]]:
    """Return the cards of one page or more: the title, the buttons for all lamps, then every device."""
    columns, rows = grid
    things = sorted((one for one in things if worth(one)), key=lambda one: (ORDER.index(one.domain), one.domain == "light" and not one.dims, one.name.casefold()))
    first = {one.attributes.get("device_class"): one.id for one in reversed(things) if one.domain == "sensor"}
    if warm:
        first["temperature"] = warm
    head = [first[kind] for kind in FIRST if kind in first]
    lamps = [one for one in things if one.domain == "light"]
    out: list[list[dict[str, Any]]] = []
    number = iter(range(10_000))

    def put(kind: str, x: int, y: int, w: int, h: int, entities: list[str], **options: Any) -> None:
        looks = KINDS[kind].looks
        out[-1].append({"id": "room" if kind == "back" else f"r{next(number)}", "kind": kind, "x": x, "y": y, "w": w, "h": h, "entities": entities, "options": {**({"look": next(iter(looks))} if looks else {}), **options}})

    def begin() -> int:
        out.append([])
        put("back", 0, 0, columns, 2, head, title=name)
        return 2

    y = begin()
    if len(lamps) > 1:
        put("room", 0, y, columns, 2, [one.id for one in lamps], look="modes", area=area)
        y += 2
    half, left = columns // 2, False
    for one in things:
        if one.id in head:
            continue
        wide = "light" if one.domain == "light" and one.dims else WIDE.get(one.domain, "")
        kind = wide or {"lock": "lock"}.get(one.domain, "tile")
        wide = wide or (kind if half < KINDS[kind].least[0] else "")  # a small screen has no room for two of them side by side
        high = max(4 if kind == "media" else 3 if wide and kind != "lock" else 2, KINDS[kind].least[1])
        if wide and left:
            y, left = y + 2, False
        if y + high > rows:
            y, left = begin(), False
        put(kind, half if left else 0, y, columns if wide else columns - half if left else half, high, [one.id])
        if wide:
            y += high
        else:
            y, left = (y + high, False) if left else (y, True)
    return out
