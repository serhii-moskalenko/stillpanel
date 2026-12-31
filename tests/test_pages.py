"""Pages that are not in the tab bar, rooms, and what the cards that fill a page do."""

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_mock_service
from test_integration import admin, card, client, entry, paired, places  # noqa: F401

from homeassistant.core import SupportsResponse
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.util import dt as dt_util

BACK = {"id": "way", "kind": "back", "x": 0, "y": 0, "w": 12, "h": 2, "entities": [], "options": {}}


def pages(home, *more, tabs=1):
    """Return a layout: tabs in the bar, the first with cards, then hidden pages (id, cards)."""
    bar = [{"id": f"t{i}", "name": f"Tab {i}", "icon": "home", "cards": list(home) if not i else []} for i in range(tabs)]
    return {"tabs": [*bar, *({"id": one, "name": one, "icon": "star", "hidden": True, "cards": [BACK | {"id": f"way{one}"}, *cards]} for one, cards in more)], "bar": "bottom", "labels": "both", "position": "up"}


async def shown(admin, ask, entry, panel, layout):
    """Save a layout and return the session and a way to tap: tap(action, ...)."""
    rev = entry.runtime_data.panels[panel["id"]]["boards"]["main"]["rev"]
    await admin("save", panel=panel["id"], rev=rev, layout=layout)
    session = entry.runtime_data.sessions[panel["id"]]
    seq = (await ask())["seq"]

    async def tap(*action):
        nonlocal seq
        found = places(session, *action)
        assert found, (action, [area.action for area in session.areas])
        answer = await ask(seq, found[0])
        seq = answer["seq"]
        return answer

    return session, tap


async def test_there_and_back(hass, entry, client, admin):
    """A card opens a page, the page leads back; a page can lead on; the tab stays marked; a save keeps the reader where it is."""
    hass.states.async_set("switch.pump", "off")
    panel, ask, _ = await paired(client, admin)
    layout = pages([card("page", 0, 4, goto="cellar"), card("tile", 6, 2, "switch.pump", goto="cellar")], ("cellar", [card("page", 3, 2, goto="attic")]), ("attic", []), tabs=2)
    session, tap = await shown(admin, ask, entry, panel, layout)
    assert len(places(session, "tab")) == 2 and not places(session, "back") and not places(session, "switch")
    await tap("goto", "cellar")
    assert session.state.tab == 2 and places(session, "back")
    await tap("goto", "attic")
    assert [tab for tab, _, _ in session.state.trail] == [0, 2]
    layout["tabs"].insert(1, {"id": "new", "name": "New", "icon": "home", "cards": []})
    await admin("save", panel=panel["id"], rev=1, layout=layout)
    await ask()
    assert session.state.tab == 4 and [tab for tab, _, _ in session.state.trail] == [0, 3]
    await tap("back")
    assert session.state.tab == 3
    await tap("back")
    assert session.state.tab == 0 and not session.state.trail
    await tap("goto", "cellar")
    del layout["tabs"][3]
    layout["tabs"][0]["cards"] = []
    await admin("save", panel=panel["id"], rev=2, layout=layout)
    await ask()
    assert session.state.tab == 0, "the page is gone, so the first one is shown"


async def test_what_cannot_be_saved(hass, entry, client, admin):
    """A page without a way back, too many tabs, a hidden first page; a link to nowhere is only dropped."""
    panel, _, _ = await paired(client, admin)

    async def save(layout):
        return await admin("save", panel=panel["id"], rev=0, layout=layout)

    lost = pages([], ("cellar", []))
    lost["tabs"][1]["cards"] = []
    with pytest.raises(RuntimeError, match="no way back"):
        await save(lost)
    first = pages([], ("cellar", []))
    first["tabs"].reverse()
    with pytest.raises(RuntimeError, match="first page"):
        await save(first)
    with pytest.raises(RuntimeError, match="8 tabs"):
        await save(pages([], tabs=9))
    many = pages([card("page", 0, 4, goto="nowhere")], *((f"p{i}", []) for i in range(20)), tabs=8)
    saved = (await save(many))["boards"][0]["layout"]
    assert "goto" not in saved["tabs"][0]["cards"][0]["options"] and len(saved["tabs"]) == 28


async def test_page_of_a_room(hass, entry, client, admin):
    """The name of a room opens everything in it; new devices come by themselves; the editor can begin an own page with it."""
    off, on = async_mock_service(hass, "light", "turn_off"), async_mock_service(hass, "switch", "turn_on")
    area, registry = ar.async_get(hass).async_create("Kitchen"), er.async_get(hass)

    def device(domain, name, state, **attributes):
        found = registry.async_get_or_create(domain, "test", name, suggested_object_id=name)
        registry.async_update_entity(found.entity_id, area_id=area.id)
        hass.states.async_set(found.entity_id, state, attributes)
        return found.entity_id

    lamps = [device("light", f"lamp_{i}", "on", brightness=128, supported_color_modes=["brightness"]) for i in range(2)]
    warm = device("sensor", "warmth", "21.4", device_class="temperature", unit_of_measurement="°C")
    device("sensor", "signal", "-60", device_class="signal_strength")
    panel, ask, _ = await paired(client, admin)
    session, tap = await shown(admin, ask, entry, panel, pages([card("room", 0, 3, area=area.id, look="list")]))
    await tap("enter", area.id)
    assert session.state.area == area.id and [one["kind"] for one in session.state.made] == ["back", "room", "light", "light"]
    assert session.state.made[0]["entities"] == [warm] and set(lamps) <= session.watched
    await tap("room", "r0", 0)
    assert {call.data["entity_id"] for call in off} == set(lamps)
    fan = device("switch", "fan", "off")
    session.poke()
    await ask()
    await tap("switch", fan)
    assert [call.data["entity_id"] for call in on] == [fan]
    for i in range(12):
        device("switch", f"more_{i:02}", "off")
    session.poke()
    await ask()
    await tap("turn", "room", 1)
    assert places(session, "switch", "switch.more_11") and not places(session, "switch", fan)
    await tap("back")
    assert not session.state.area and not session.state.trail

    made = (await admin("room", panel=panel["id"], area=area.id))["pages"]
    assert len(made) == 2 and [one["entities"] for one in made[0] if one["kind"] == "light"] == [[one] for one in lamps]
    own = pages([card("room", 0, 3, area=area.id, goto="own")])
    own["tabs"].append({"id": "own", "name": "Kitchen", "icon": "pot", "hidden": True, "cards": made[0]})
    session, tap = await shown(admin, ask, entry, panel, own)
    await tap("goto", "own")
    await tap("room", "r0", 0)
    assert len(off) == 4


async def test_room_of_chosen_lamps(hass, entry, client, admin):
    """A room card can name its lamps, needs no area then, and its buttons can start automations."""
    calls = {name: async_mock_service(hass, *name.split(".")) for name in ("light.turn_on", "light.turn_off", "switch.turn_on", "switch.turn_off", "automation.trigger", "script.turn_on")}
    hass.states.async_set("light.a", "off", {"supported_color_modes": ["brightness"]})
    hass.states.async_set("switch.b", "on")
    hass.states.async_set("sensor.c", "20.5", {"unit_of_measurement": "°C"})
    hass.states.async_set("automation.dim", "on")
    hass.states.async_set("script.off", "off")
    panel, ask, _ = await paired(client, admin)
    one = card("room", 0, 3, "light.a", look="list", name="Den", run_dim="automation.dim", run_off="script.off", run_bright="light.a")
    one["entities"] = ["light.a", "switch.b", "sensor.c"]
    two = card("room", 3, 3, "switch.b", look="list", name="Shed")
    session, tap = await shown(admin, ask, entry, panel, pages([one, two]))
    kept = entry.runtime_data.panels[panel["id"]]["boards"]["main"]["layout"]["tabs"][0]["cards"][0]["options"]
    assert "run_bright" not in kept and kept["run_dim"] == "automation.dim"
    assert len(places(session, "room", one["id"])) == 3 and len(places(session, "room", two["id"])) == 2
    await tap("room", one["id"], 30)
    assert calls["automation.trigger"] and not calls["light.turn_on"]
    await tap("room", one["id"], 100)
    assert calls["light.turn_on"][0].data == {"entity_id": "light.a", "brightness_pct": 100} and calls["switch.turn_on"][0].data["entity_id"] == "switch.b"
    await tap("room", one["id"], 0)
    assert calls["script.turn_on"] and calls["switch.turn_off"] and not calls["light.turn_off"], "Off also switches what is still on"


async def test_calendar_to_use(hass, entry, client, admin):
    """Days and months can be chosen, calendars hidden for this reader, events added."""
    asked, made = [], async_mock_service(hass, "calendar", "create_event")
    today = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)

    async def events(call):
        entity = call.data["entity_id"]
        entity = entity if isinstance(entity, str) else entity[0]
        asked.append((entity, call.data["start_date_time"]))
        return {entity: {"events": [{"start": (today + timedelta(hours=9)).isoformat(), "end": (today + timedelta(hours=10)).isoformat(), "summary": entity}]}}

    hass.services.async_register("calendar", "get_events", events, supports_response=SupportsResponse.ONLY)
    for name, can in (("family", 1), ("holidays", 0), ("work", 1)):
        hass.states.async_set(f"calendar.{name}", "off", {"supported_features": can})
    one = card("agenda", 0, 16, "calendar.family", look="planner")
    one["entities"] = ["calendar.family", "calendar.holidays", "calendar.work"]
    panel, ask, _ = await paired(client, admin)
    session, tap = await shown(admin, ask, entry, panel, pages([one]))
    await tap("turn", one["id"], 1)
    assert len(asked) == 6 and len(session.facts.months) == 3
    await tap("turn", one["id"], 0)
    other = (today + timedelta(days=1 if today.day < 15 else -1)).date().isoformat()
    await tap("day", one["id"], other)
    assert session.state.view.days == {one["id"]: other}
    await tap("calendars", one["id"])
    await tap("hide", "calendar.family")
    assert entry.runtime_data.panels[panel["id"]]["off"] == ["calendar.family"] and session.facts.off == {"calendar.family"}
    await tap("close")
    await tap("event", one["id"], other)
    window = session.state.window
    assert window["entities"] == ["calendar.family", "calendar.work"] and window["entity"] == "calendar.work"
    assert not places(session, "event_add"), "it needs a name first"
    await tap("event_name")
    for key in "Tea":
        await tap("key", key)
    await tap("close")
    assert session.state.window is window and not window["title_"], "the way out of the keyboard leads back to the event"
    await tap("event_set", "title_", "Dentist")
    await tap("event_set", "long", 0)
    await tap("event_add")
    assert made[0].data == {"entity_id": "calendar.work", "summary": "Dentist", "start_date": other, "end_date": (dt_util.parse_date(other) + timedelta(days=1)).isoformat()}
    await tap("event", one["id"], other)
    await tap("event_set", "title_", "Trip")
    hour = session.state.window["hour"]
    await tap("event_set", "hour", (hour + 1) % 24)
    await tap("event_add")
    begin = dt_util.parse_datetime(made[1].data["start_date_time"])
    assert (begin.date().isoformat(), begin.hour) == (other, (hour + 1) % 24) and dt_util.parse_datetime(made[1].data["end_date_time"]) - begin == timedelta(hours=1)


async def test_line_of_a_list(hass, entry, client, admin):
    """A line can be renamed, get a note and be deleted; what is crossed off goes or comes back at once."""
    items = [{"uid": str(i), "summary": f"Item {i}", "status": "completed" if i > 2 else "needs_action"} for i in range(5)]

    async def get(call):
        return {"todo.food": {"items": items}}

    hass.services.async_register("todo", "get_items", get, supports_response=SupportsResponse.ONLY)
    calls = {name: async_mock_service(hass, "todo", name) for name in ("update_item", "remove_item", "remove_completed_items")}
    hass.states.async_set("todo.food", "3", {"supported_features": 79})
    panel, ask, _ = await paired(client, admin)
    session, tap = await shown(admin, ask, entry, panel, pages([card("list", 0, 16, "todo.food", look="simple")]))
    await tap("item", "todo.food", "1")
    await tap("rename", "todo.food", "1")
    assert session.state.window["typed"] == "Item 1"
    await tap("key", "<")
    await tap("sure")
    assert calls["update_item"][0].data == {"entity_id": "todo.food", "item": "1", "rename": "Item"}
    await tap("item", "todo.food", "1")
    await tap("annotate", "todo.food", "1")
    await tap("key", "X")
    await tap("sure")
    assert calls["update_item"][1].data["description"] == "X"
    await tap("item", "todo.food", "0")
    await tap("delete", "todo.food", "0")
    assert calls["remove_item"][0].data["item"] == "0" and session.state.window is None
    await tap("more", "todo.food")
    await tap("undo_all", "todo.food")
    assert [call.data["item"] for call in calls["update_item"][2:]] == ["3", "4"]
    await tap("more", "todo.food")
    await tap("clean", "todo.food")
    assert len(calls["remove_completed_items"]) == 1


async def test_thermostat_button_and_light(hass, entry, client, admin):
    """Modes and fan of a thermostat, a target of two numbers, a button that asks, and the reader's own light."""
    calls = {name: async_mock_service(hass, *name.split(".")) for name in ("climate.set_hvac_mode", "climate.set_fan_mode", "climate.set_temperature", "script.turn_on")}
    hass.states.async_set("climate.house", "heat_cool", {"hvac_modes": ["off", "heat", "heat_cool"], "fan_modes": ["auto", "on"], "fan_mode": "auto", "target_temp_low": 20, "target_temp_high": 24, "current_temperature": 21, "min_temp": 7, "max_temp": 24})
    hass.states.async_set("script.night", "off")
    made = await admin("package", name="Hall", model="623", host="192.168.1.10")
    panel, session = made["panel"], entry.runtime_data.sessions[made["panel"]["id"]]

    async def ask(have=0, touch=None):
        return await session.answer(have, touch)

    session, tap = await shown(admin, ask, entry, panel, pages([card("climate", 0, 9, "climate.house", look="full"), card("action", 9, 2, "script.night", ask=True, name="Good night")], ("light", [card("screen", 2, 12)])))
    await tap("mode", "climate.house", "heat")
    await tap("blow", "climate.house", "on")
    await tap("warm", "climate.house", 1)
    assert calls["climate.set_hvac_mode"][0].data["hvac_mode"] == "heat" and calls["climate.set_fan_mode"][0].data["fan_mode"] == "on"
    assert calls["climate.set_temperature"][0].data == {"entity_id": "climate.house", "target_temp_low": 20.5, "target_temp_high": 24}
    await tap("sure_run", "script.night", "Good night")
    assert not calls["script.turn_on"] and session.state.window["title"] == "Good night?"
    await tap("sure")
    assert len(calls["script.turn_on"]) == 1

    await session.tap(("goto", "light"))
    await ask()
    settings = entry.runtime_data.panels[panel["id"]]["settings"]
    await tap("shine", "mode", "sun")
    await tap("shine", "evening", 5)
    for _ in range(7):
        if places(session, "shine", "night", -5):
            await tap("shine", "night", -5)
    assert settings["light"]["mode"] == "sun" and settings["light"]["evening"] == 35 and settings["light"]["night"] == 0


async def test_time_of_a_dashboard(hass, entry, client, admin):
    """A dashboard can write the time in its own way, whatever the country; it goes with the layout."""
    hass.config.country = "US"
    panel, ask, _ = await paired(client, admin)
    session, _ = await shown(admin, ask, entry, panel, pages([]))
    assert not session.facts.clock24 and session.facts.sunday_first
    session, _ = await shown(admin, ask, entry, panel, pages([]) | {"clock": "24", "week": "monday"})
    assert session.facts.clock24 and not session.facts.sunday_first
    assert "clock" not in (await admin("save", panel=panel["id"], rev=2, layout=pages([]) | {"clock": "x"}))["boards"][0]["layout"]


async def test_what_happened(hass, entry, client, admin):
    """The changes of a day come from the recorder; without it the card says that there is nothing."""
    hass.states.async_set("binary_sensor.door", "off", {"device_class": "door"})
    panel, ask, _ = await paired(client, admin)
    session, _ = await shown(admin, ask, entry, panel, pages([card("log", 0, 8, "binary_sensor.door"), card("bars", 8, 8, "sensor.none")]))
    assert session.facts.changes == {"binary_sensor.door": None}


async def test_faults_a_reader_must_not_meet(hass, entry, client, admin):
    """Turned cards that become another look, a switch in a room with steps, scripts in a room, and long lists."""
    hass.states.async_set("switch.fan", "on")
    hass.states.async_set("light.x", "on", {"brightness": 100, "supported_color_modes": ["brightness"], "color_mode": "brightness"})
    hass.states.async_set("calendar.home", "off", {"supported_features": 1})
    async_mock_service(hass, "calendar", "get_events", supports_response=SupportsResponse.ONLY, response={"calendar.home": {"events": [{"start": (dt_util.now() + timedelta(hours=3)).isoformat(), "end": (dt_util.now() + timedelta(hours=4)).isoformat(), "summary": "Dinner"}]}})
    panel, ask, _ = await paired(client, admin)
    plan = card("agenda", 0, 16, "calendar.home", look="planner")
    session, tap = await shown(admin, ask, entry, panel, pages([plan]))
    await tap("turn", plan["id"], -1)
    assert session.state.view.pages
    session, tap = await shown(admin, ask, entry, panel, pages([plan | {"options": {"look": "agenda"}}]))
    assert not session.state.view.pages and not session.state.view.days
    room = card("room", 0, 8, "light.x", "switch.fan", look="levels", name="Den")
    session, tap = await shown(admin, ask, entry, panel, pages([room]))
    assert places(session, "open", "light.x") and not places(session, "open", "switch.fan")


async def test_an_hour_the_clocks_leave_out(hass, entry, client, admin, freezer):
    """Two hours stay two hours in the night when the clocks change."""
    from datetime import datetime

    await hass.config.async_set_time_zone("America/New_York")
    hass.states.async_set("calendar.home", "off", {"supported_features": 1})
    async_mock_service(hass, "calendar", "get_events", supports_response=SupportsResponse.ONLY, response={"calendar.home": {"events": []}})
    made = async_mock_service(hass, "calendar", "create_event")
    panel, ask, _ = await paired(client, admin)
    session, _ = await shown(admin, ask, entry, panel, pages([card("agenda", 0, 16, "calendar.home", look="planner")]))
    freezer.move_to("2027-03-14 04:30:00+00:00")  # only now: a connection does not outlive such a leap
    session.state.window = {"kind": "event", "entities": ["calendar.home"], "entity": "calendar.home", "day": "2027-03-14", "title_": "Night", "hour": 1, "minute": 30, "long": 120}
    await session._do_event_add()
    await hass.async_block_till_done()
    begin, end = (datetime.fromisoformat(str(made[0].data[key])) for key in ("start_date_time", "end_date_time"))
    assert (end - begin).total_seconds() == 7200


def test_rooms_on_small_screens():
    """Every generated page can be saved as an own page, also on the smallest grid; nothing on it starts a script."""
    from custom_components.stillpanel import rooms
    from custom_components.stillpanel.facts import Thing
    from custom_components.stillpanel.model import KINDS

    things = [Thing(f"{kind}.{i}", f"{kind} {i}", "off", "Off", "star") for kind in ("light", "switch", "climate", "cover", "lock", "media_player", "vacuum", "script", "scene") for i in range(3)]
    for grid in ((6, 8), (8, 6), (12, 16), (16, 12)):
        cards = [one for found in rooms.pages("den", "Den", things, grid) for one in found]
        assert not any(entity.startswith(("script.", "scene.")) for one in cards for entity in one["entities"])
        for one in cards:
            least = KINDS[one["kind"]].least
            assert one["w"] >= min(least[0], grid[0]) and one["h"] >= min(least[1], grid[1]) and one["x"] + one["w"] <= grid[0] and one["y"] + one["h"] <= grid[1], (grid, one)
