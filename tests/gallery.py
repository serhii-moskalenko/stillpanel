"""Draws a gallery of cards, pages and windows to look at. Usage: python3 tests/gallery.py <folder>"""

from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).parent))
from loose import load

cards, draw, model, page, rooms, sample = (load(name) for name in ("cards", "draw", "model", "page", "rooms", "sample"))
OUT = Path(sys.argv[1])
FACTS = sample.facts()
SCREEN = model.Screen(758, 1024, 212)


def put(kind, x, y, w, h, entity=None, **options):
    """Return a card at a place."""
    card = sample.card(kind, w, h, **options) | {"id": f"{kind}{x}_{y}", "x": x, "y": y}
    return card | ({"entities": entity if isinstance(entity, list) else [entity]} if entity else {})


def layout(*tabs, bar="bottom", labels="both"):
    """Return a layout of tabs: (name, icon, cards)."""
    return {"tabs": [{"id": f"t{i}", "name": name, "icon": icon, "cards": list(found)} for i, (name, icon, found) in enumerate(tabs)], "bar": bar, "labels": labels, "position": "up"}


HOME = [
    put("clock", 0, 0, 8, 4, look="date"), put("weather", 8, 0, 4, 2), put("status", 8, 2, 4, 2, ["binary_sensor.door", "lock.front"]),
    put("section", 0, 4, 12, 7, title="Lights"), put("light", 0, 5, 12, 3), put("light", 0, 8, 12, 3, "light.floor", look="modes"), put("agenda", 0, 11, 12, 5),
]
LISTS = [put("list", 0, 0, 12, 9), put("list", 0, 9, 12, 7, "todo.chores", look="dates")]
SKY = [put("weather", 0, 0, 12, 5, look="days"), put("graph", 0, 5, 12, 5), put("sensor", 0, 10, 6, 3, box=1), put("sensor", 6, 10, 6, 3, "sensor.power"), put("text", 0, 13, 12, 2, align="centre"), put("line", 0, 15, 12, 1)]
DEVICES = [
    put("room", 0, 0, 12, 6), put("climate", 0, 6, 6, 4), put("cover", 6, 6, 6, 4), put("media", 0, 10, 12, 4), put("lock", 0, 14, 6, 2), put("tile", 6, 14, 3, 2), put("action", 9, 14, 3, 2),
]
ONE = [put("clock", 0, 0, 6, 6, look="analog"), put("date", 6, 0, 6, 6), put("vacuum", 0, 6, 12, 3), put("agenda", 0, 9, 12, 7, look="month")]
PAGES = {
    "month": [put("agenda", 0, 0, 12, 16, ["calendar.family", "calendar.work"], look="planner")],
    "thermostat": [put("back", 0, 0, 12, 2), put("climate", 0, 2, 12, 9, look="full"), put("climate", 0, 11, 12, 5, look="full")],
    "weather": [put("back", 0, 0, 12, 2, title="Weather"), put("weather", 0, 2, 12, 14, look="full")],
    "more": [put("back", 0, 0, 12, 2, title="More"), put("page", 0, 2, 6, 4, area="", goto="t1", name="", icon=""), put("page", 6, 2, 6, 4, ["weather.home"], name="Weather", icon="w_partly"), put("page", 0, 6, 6, 4, ["binary_sensor.balcony", "binary_sensor.door"], name="Security", icon="shield"), put("page", 6, 6, 6, 4, [f"sensor.battery_{i}" for i in range(5)], name="Batteries", icon="bat"), put("page", 0, 10, 12, 2, name="Screen light", icon="sun"), put("status", 0, 12, 12, 4, ["binary_sensor.balcony", "sensor.battery_0"], look="list")],
    "info": [put("back", 0, 0, 12, 2), put("bars", 0, 2, 12, 7), put("log", 0, 9, 12, 7)],
    "light": [put("back", 0, 0, 12, 2, title="Screen light"), put("screen", 0, 2, 12, 12)],
    "course": [put("back", 0, 0, 12, 2, goto="t1"), put("graph", 0, 2, 12, 14, ["sensor.warmth", "sensor.damp"], look="both")],
    "room": rooms.pages("living", "Living room", [one for one in FACTS.things.values() if one.area == "living"], (12, 16), "sensor.warmth")[0],
    "homes": [put("clock", 0, 0, 8, 4, look="date"), put("agenda", 0, 4, 12, 2, goto="t1"), put("room", 0, 6, 12, 4, look="levels", icon="sofa"), put("room", 0, 10, 12, 2, ["light.floor", "sensor.warmth"], area="", name="Bedroom", icon="bed", look="levels", goto="t1"), put("room", 0, 12, 12, 2, ["light.porch", "switch.tree"], area="", name="Hall", icon="door"), put("page", 0, 14, 12, 2, ["light.floor", "light.ceiling"], name="All lamps")],
}
if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    whole = layout(("Home", "home", HOME), ("Lists", "list", LISTS), ("Weather", "w_partly", SKY), ("Devices", "plug", DEVICES))
    shots = {f"tab{i}": (whole, page.State(i)) for i in range(4)}
    for name, found in PAGES.items():
        what = layout(("Home", "home", []), ("Living room", "sofa", found), ("Lists", "list", []))
        what["tabs"][1]["hidden"] = True
        shots[name] = (what, page.State().forward(1))
    shots["one"] = (layout(("Home", "home", ONE)), page.State())
    shots["empty"] = (layout(("Home", "home", [])), page.State())
    shots["bare"] = (layout(("Home", "home", [c | {"entities": []} for c in HOME]), ("Lists", "list", []), bar="top", labels="icon"), page.State())
    for name, window in {
        "sure": {"kind": "sure", "title": "Unlock Front door?", "text": "It opens as soon as you say yes.", "yes": "Unlock"},
        "pin": {"kind": "pin", "title": "Unlock Front door?", "typed": "12"},
        "keys": {"kind": "keys", "title": "Add to Shopping", "keys": "abc", "typed": "Oranges"},
        "lamp": {"kind": "device", "entity": "light.ceiling"},
        "climate": {"kind": "device", "entity": "climate.house"},
        "item": {"kind": "item", "entity": "todo.shopping", "item": "2"},
        "crossed": {"kind": "more", "entity": "todo.shopping"},
        "calendars": {"kind": "calendars", "entities": ["calendar.family", "calendar.work"]},
        "event": {"kind": "event", "entities": ["calendar.family", "calendar.work"], "entity": "calendar.family", "day": f"{FACTS.now:%Y-%m-%d}", "title_": "Dentist", "hour": 16, "minute": 0, "long": 60},
        "player": {"kind": "device", "entity": "media_player.kitchen"},
        "faults": {"kind": "faults", "entities": ["binary_sensor.balcony", "binary_sensor.door"]},
    }.items():
        shots[name] = (whole, page.State(0, window=window))
    for name, (what, state) in shots.items():
        begin = time.perf_counter()
        canvas = page.compose(what, SCREEN, FACTS, state)
        picture = canvas.picture()
        drawn = time.perf_counter() - begin
        data = draw.png(picture)
        (OUT / f"{name}.png").write_bytes(data)
        print(f"{name:8} {drawn * 1000:5.0f} ms  png {len(data) / 1024:5.1f} KB  packed {len(draw.packed(picture)) / 1024:5.1f} KB  {len(canvas.areas)} areas")
