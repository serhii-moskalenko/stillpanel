"""Every kind of card in every size: nothing outside, buttons large enough, no two on each other."""

from datetime import datetime
from itertools import product
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from loose import load

cards, draw, facts, icons, model, page, readers, sample = (load(name) for name in ("cards", "draw", "facts", "icons", "model", "page", "readers", "sample"))
READERS = {f"{m.width}x{m.height} {m.dpi}": (m.width, m.height, m.dpi) for m in readers.MODELS.values()} | {"13.3": (1650, 2200, 207), "wide": (1280, 800, 150)}
"""Every screen of the list, and two that somebody could type."""
SCREEN = model.Screen(*READERS["758x1024 212"])
AM = datetime(2026, 9, 30, 0, 5)
LONG = "A very long name of a thing that nobody can read whole"
PLAIN = [kind for kind in model.KINDS if kind != "slot"]


def variants(kind):
    """Return the options worth trying for a kind."""
    looks = list(model.KINDS[kind].looks) or [None]
    more = {"text": [{"size": size, "text": text, "align": align} for size, text, align in product("sml", ("Hi", LONG), ("left", "centre"))], "section": [{"title": LONG}, {"title": ""}], "clock": [{"box": True}, {}], "tile": [{}, {"icon": "sofa", "name": LONG}], "light": [{}, {"name": LONG}]}.get(kind, [{}, {"name": LONG}])
    for look, options in product(looks, more):
        yield options | ({"look": look} if look else {})


def sizes(kind, step=1):
    """Return all sizes a kind can have on a 6-inch reader."""
    low, high = model.KINDS[kind].least, SCREEN.grid
    return product(range(low[0], high[0] + 1, step), range(low[1], high[1] + 1, step))


def check(kind, w, h, options, state, screen=SCREEN, bar="bottom", entity=None):
    """Draw a card in the middle of a black sheet and look at what happened around it."""
    _, _, wide, high = screen.area(bar)
    room = 6
    canvas = draw.Canvas(w * wide + 2 * room, h * high + 2 * room, screen.scale)
    canvas.box(0, 0, canvas.w, canvas.h, fill=119)
    card = sample.card(kind, w, h, **options)
    if entity is not None:
        card["entities"] = entity
    part = canvas.part(room, room, w * wide, h * high)
    cards.draw_card(part, card, state, cards.View(), high)
    image, edge = canvas.picture(), round(room * screen.scale) - 1
    around = image.copy()
    around.paste(119, (edge, edge, image.width - edge, image.height - edge))
    what = f"{kind} {w}x{h} {options}"
    assert around.getextrema() == (119, 119), f"{what}: drawn outside"
    press = [area for area in canvas.areas if area.press]
    for area in canvas.areas:
        assert area.x >= edge and area.y >= edge and area.x + area.w <= image.width - edge + 1 and area.y + area.h <= image.height - edge + 1, f"{what}: a button outside"
        assert min(area.w, area.h) / screen.scale >= (3.5 if not area.press else 5.6 if area.action[0] == "level" else 7), f"{what}: a button of {area.w / screen.scale:.1f} x {area.h / screen.scale:.1f} mm"
    for i, a in enumerate(press):
        for b in press[i + 1 :]:
            assert a.x + a.w <= b.x + 1 or b.x + b.w <= a.x + 1 or a.y + a.h <= b.y + 1 or b.y + b.h <= a.y + 1, f"{what}: buttons on each other"
    return canvas


@pytest.mark.parametrize("kind", PLAIN)
def test_every_size(kind):
    """All sizes and looks on a 6-inch reader."""
    state = sample.facts()
    for (w, h), options in product(sizes(kind), variants(kind)):
        check(kind, w, h, options, state)


@pytest.mark.parametrize("reader", READERS)
def test_every_reader(reader):
    """The smallest and the usual size of every kind on other screens, with hours in 12s."""
    screen, state = model.Screen(*READERS[reader]), sample.facts(AM)
    state.clock24 = False
    for kind, bar in product(PLAIN, (None, "top")):
        for size in (model.KINDS[kind].least, model.KINDS[kind].size):
            w, h = min(size[0], screen.grid[0]), min(size[1], screen.grid[1])
            for options in variants(kind):
                check(kind, w, h, options, state, screen, bar)


@pytest.mark.parametrize("kind", PLAIN)
def test_nothing_known(kind):
    """No device, a lost one, one without a state, and no answers of lists, calendars and forecasts."""
    lost, state, empty = facts.Facts(now=AM), sample.facts(), sample.facts()
    for thing in state.things.values():
        thing.state, thing.text, thing.attributes = "unavailable", "Not available", {}
    state.events = state.lists = state.weather = state.history = {}
    empty.events, empty.lists, empty.weather = {"calendar.family": []}, {"todo.shopping": []}, {"weather.home": []}
    for w, h in sizes(kind, 3):
        for options in variants(kind):
            check(kind, w, h, options, sample.facts(), entity=[])
            check(kind, w, h, options, lost)
            check(kind, w, h, options, state)
            check(kind, w, h, options, empty)


def test_buttons_are_for_fingers():
    """In the usual size every button is at least 8 mm high and wide."""
    for kind in PLAIN:
        for options in variants(kind):
            for area in check(kind, *model.KINDS[kind].size, options, sample.facts()).areas:
                if area.press:
                    assert min(area.w, area.h) / SCREEN.scale >= (5.6 if kind == "room" and area.action[0] == "level" else 8), (kind, options, area)


@pytest.mark.parametrize("reader", READERS)
def test_windows(reader):
    """Every window lies on the screen, its buttons can be hit, and it can always be closed."""
    screen, state = model.Screen(*READERS[reader]), sample.facts()
    state.things["light.ceiling"].name = LONG
    layout = sample.filled(sample.TEMPLATES[1]["tabs"])
    windows = [{"kind": "sure", "title": LONG, "text": LONG, "yes": "Unlock"}, {"kind": "pin", "title": LONG, "typed": "123456789012"}, {"kind": "pin", "title": "x", "typed": "", "note": "Too many tries. Wait a minute."}, {"kind": "note", "title": "This did not work", "text": LONG * 3}, {"kind": "faults", "entities": list(state.things) * 3}]
    calendars = ["calendar.family", "calendar.work"]
    state.things |= {f"calendar.c{i}": facts.Thing(f"calendar.c{i}", LONG, "off", "", "cal", "", {"supported_features": 1}) for i in range(12)}
    many = [*calendars, *(f"calendar.c{i}" for i in range(12))]
    windows += [{"kind": "item", "entity": "todo.shopping", "item": item} for item in ("2", "gone")] + [{"kind": "more", "entity": "todo.shopping"}, {"kind": "calendars", "entities": calendars}, {"kind": "calendars", "entities": many}]
    windows += [{"kind": "event", "entities": them, "entity": them[-1], "day": "2026-12-31", "title_": title, "hour": 23, "minute": 55, "long": long} for them, title, long in product((calendars[:1], calendars, many), ("", LONG), (0, 30))]
    windows += [{"kind": "keys", "title": LONG, "keys": keys, "typed": LONG} for keys in page.KEYS]
    windows += [{"kind": "device", "entity": entity} for entity in ("light.ceiling", "light.floor", "light.porch", "climate.house", "cover.blinds", "media_player.kitchen", "vacuum.robot", "light.gone")]
    for window in windows:
        canvas = page.compose(layout, screen, state, page.State(window=window))
        assert any(area.action[0] == "close" for area in canvas.areas), window
        for area in canvas.areas:
            assert area.x >= 0 and area.y >= 0 and area.x + area.w <= screen.width and area.y + area.h <= screen.height, (window, area)
            if area.press:
                assert min(area.w, area.h) / screen.scale >= (5 if window["kind"] == "keys" else 8), (window["kind"], reader, area)


def test_pages():
    """Templates on all readers; ids of places are different on one page; the same page gives the same picture."""
    for template in sample.TEMPLATES:
        layout = sample.filled(template["tabs"])
        assert model.clean_layout(layout, {"kind": "pocketbook", "width": 758, "height": 1024, "dpi": 212}, set(icons.CHOICE)) == layout
        for tab in range(len(layout["tabs"])):
            one, two = (page.compose(layout, SCREEN, sample.facts(), page.State(tab)) for _ in range(2))
            assert one.picture().tobytes() == two.picture().tobytes()
            assert one.areas == two.areas
            assert len({area.id for area in one.areas}) == len({area.action for area in one.areas})


def test_changes():
    """The changed parts of two pictures, laid over the old one, give the new one."""
    layout = sample.filled(sample.TEMPLATES[0]["tabs"])
    first, later = sample.facts(), sample.facts(datetime(2026, 12, 30, 19, 51))
    later.things["light.floor"].state = "off"
    old, new = (page.compose(layout, SCREEN, state, page.State()).picture() for state in (first, later))
    boxes = draw.changes(old, new)
    assert 1 <= len(boxes) <= 4
    assert sum(w * h for _, _, w, h in boxes) < old.width * old.height / 2
    for x, y, w, h in boxes:
        old.paste(new.crop((x, y, x + w, y + h)), (x, y))
    assert old.tobytes() == new.tobytes()
    assert not draw.changes(new, new)


def test_list_shows_everything():
    """All items of a list can be reached by its pages, in both looks and in all sizes."""
    state = sample.facts()
    for entity, look, (w, h) in product(("todo.shopping", "todo.chores"), ("simple", "dates"), sizes("list")):
        card = sample.card("list", w, h, look=look) | {"entities": [entity]}
        _, _, wide, high = SCREEN.area("bottom")
        found, view = set(), cards.View()
        for _ in range(20):
            canvas = draw.Canvas(w * wide, h * high, SCREEN.scale)
            cards.draw_card(canvas, card, state, view, high)
            found |= {area.action[2] for area in canvas.areas if area.action[0] == "tick"}
            turn = [area.action for area in canvas.areas if area.action[0] == "turn"]
            if not turn or not turn[0][2]:
                break
            view.pages["sample"] = turn[0][2]
        assert found == {item.id for item in state.lists[entity]}, (entity, look, w, h)


def test_clean_layout():
    """What the editor sends is checked."""
    device, names = {"kind": "pocketbook", "width": 758, "height": 1024, "dpi": 212}, set(icons.CHOICE)

    def one(**change):
        card = {"id": "a", "kind": "light", "x": 0, "y": 0, "w": 12, "h": 3, "entities": ["light.hall"], "options": {"look": "levels"}} | change
        return {"tabs": [{"id": "t", "name": "  Home ", "icon": "home", "cards": [card]}], "bar": "left", "extra": 1}

    good = model.clean_layout(one(options={"look": "?", "name": " <b>x</b>  y ", "icon": "nope", "evil": 1}), device, names)
    assert good["bar"] == "bottom" and "extra" not in good and good["tabs"][0]["name"] == "Home"
    assert good["tabs"][0]["cards"][0]["options"] == {"look": "levels", "name": "<b>x</b> y"}
    bad = [{"kind": "camera"}, {"x": -1}, {"x": 1}, {"w": 2}, {"h": 99}, {"x": 0.5}, {"x": True}, {"entities": ["lock.door"]}, {"entities": ["light.a", "light.b"]}, {"entities": ["light.../x"]}, {"entities": "light.a"}, {"id": "a b"}, {"id": None}]
    for change in bad:
        with pytest.raises(model.LayoutError):
            model.clean_layout(one(**change), device, names)
    for raw in (None, [], {}, {"tabs": []}, {"tabs": [1]}, {"tabs": [{"id": "x", "cards": 5}]}, {"tabs": one()["tabs"] * 2}, {"tabs": [{"id": str(i)} for i in range(9)]}):
        with pytest.raises(model.LayoutError):
            model.clean_layout(raw, device, names)
    double = one()
    double["tabs"][0]["cards"].append(double["tabs"][0]["cards"][0] | {"id": "b", "y": 2})
    with pytest.raises(model.LayoutError, match="lie on each other"):
        model.clean_layout(double, device, names)


def test_pages_can_be_turned():
    """More events or lamps than fit: a button for the rest, in every size."""
    state, now = sample.facts(), sample.facts().now
    from datetime import timedelta

    state.events["calendar.family"] = [facts.Event(now + timedelta(days=i, hours=1), now + timedelta(days=i, hours=2), False, f"Event {i}") for i in range(1, 30)]
    room = next(iter(state.rooms.values()))
    for kind in ("agenda", "room"):
        for w, h in sizes(kind):
            canvas = check(kind, w, h, {}, state)
            shown = len([area for area in canvas.areas if area.action[0] == "switch"])
            if kind == "agenda" or shown and shown < len([one for one in room.lights if one in state.things]):
                assert any(area.action[0] == "turn" for area in canvas.areas), (kind, w, h)


def test_the_time_of_an_event_is_whole():
    """A far date with an hour is not cut."""
    from datetime import timedelta

    state = sample.facts()
    state.clock24 = False
    start = state.now.replace(hour=23, minute=45) + timedelta(days=30)
    state.events["calendar.family"] = [facts.Event(start, start + timedelta(hours=1), False, "Late")]
    canvas = draw.Canvas(90, 40, SCREEN.scale)
    seen, text = [], draw.Canvas.text
    draw.Canvas.text = lambda self, x, y, w, h, words, size, **more: (seen.append((str(words), w, self.width(str(words), size, more.get("bold", False)))), text(self, x, y, w, h, words, size, **more))[1]
    try:
        cards.DRAW["agenda"](canvas, sample.card("agenda", 12, 5), state, cards.View())
    finally:
        draw.Canvas.text = text
    assert any("11:45" in words for words, _, _ in seen)
    assert all(long <= wide + 0.1 for words, wide, long in seen if "11:45" in words)


def test_stand_in():
    """In the editor a card without a device shows the made-up home; on a reader it only asks."""
    facts, asked = sample.facts(), 0
    for kind in model.KINDS:
        if kind == "slot":
            continue
        bare = {**sample.card(kind, 12, 6), "entities": []}
        bare["options"] = {key: "" if key in ("area", "goto") else value for key, value in bare["options"].items()}
        if not cards.needs(bare):
            continue
        asked += 1
        filled = sample.stand_in(bare)
        assert not cards.needs(filled) and bare["entities"] == [], kind
        pictures = []
        for one in (bare, filled):
            canvas = draw.Canvas(80, 40, 6)
            cards.draw_card(canvas, one, facts, cards.View(), 6.5)
            pictures.append(canvas.picture().tobytes())
        assert pictures[0] != pictures[1], kind
    assert asked > 10
    lamp = {**sample.card("light", 12, 3), "entities": []}
    assert sample.stand_in(lamp, 0)["entities"] != sample.stand_in(lamp, 1)["entities"]
