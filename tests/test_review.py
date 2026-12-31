"""Faults that a review found once. Each of these tests failed before its fix."""

import asyncio
from datetime import timedelta
import time

import pytest
from pytest_homeassistant_custom_component.common import async_mock_service
from test_integration import PAGE, admin, card, client, entry, page_of, paired, places  # noqa: F401

from custom_components.stillpanel.home import state_text
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import SupportsResponse
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM


async def test_old_buttons(hass, entry, client, admin):
    """What is not on the page any more does nothing; an open question does not outlive a change of the rules."""
    opened, on, off = async_mock_service(hass, "cover", "open_cover"), async_mock_service(hass, "switch", "turn_on"), async_mock_service(hass, "switch", "turn_off")
    bright = async_mock_service(hass, "light", "turn_on")
    hass.states.async_set("cover.garage", "closed", {"device_class": "garage"})
    hass.states.async_set("switch.pump", "on")
    hass.states.async_set("light.hall", "off", {"supported_color_modes": ["brightness"]})
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("change", panel=panel["id"], changes={"pin": "1234", "guard": "ask"})
    cards = card("cover", 0, 3, "cover.garage"), card("tile", 4, 2, "switch.pump"), card("light", 6, 3, "light.hall", look="levels")
    await admin("save", panel=panel["id"], rev=0, layout=page_of(*cards, tabs=2))
    seq = (await ask())["seq"]
    garage, pump, lamp = places(session, "cover", "cover.garage", "open_cover")[0], places(session, "switch", "switch.pump")[0], places(session, "level", "light.hall")[-1]
    seq = (await ask(seq, places(session, "tab", 1)[0]))["seq"]
    for old in (garage, pump, lamp):
        seq = (await ask(seq, old))["seq"]
    assert not (opened or on or off or bright) and session.state.window is None

    seq = (await ask(seq, places(session, "tab", 0)[0]))["seq"]
    seq = (await ask(seq, garage))["seq"]
    assert session.state.window["kind"] == "sure" and not opened
    sure = places(session, "sure")[0]
    seq = (await ask(seq, pump))["seq"]
    assert not off, "what lies under a window cannot be pressed"
    await admin("change", panel=panel["id"], changes={"guard": "pin"})
    seq = (await ask(seq, sure))["seq"]
    assert session.state.window is None and not opened
    await admin("save", panel=panel["id"], rev=1, layout=page_of(tabs=2))
    await ask(seq, pump)
    assert not off


async def test_a_key_that_ends(hass, entry, client, admin):
    """A touch that waits while the reader is removed or gets another key does nothing; its open question ends at once."""
    calls = async_mock_service(hass, "switch", "turn_on")
    hass.states.async_set("switch.pump", "off")
    made = await admin("package", name="Hall", model="623", host="192.168.1.10")
    hub, panel_id = entry.runtime_data, made["panel"]["id"]
    session = hub.sessions[panel_id]
    await admin("save", panel=panel_id, rev=0, layout=page_of(card("tile", 0, 2, "switch.pump")))
    seq = (await session.answer(0, None))["seq"]
    pump = places(session, "switch")[0]
    for end in (lambda: hub.new_key(panel_id, "other"), lambda: hub.remove(panel_id)):
        poll = asyncio.create_task(session.answer(seq, None))
        await asyncio.sleep(0.1)
        async with session.lock:
            touch = asyncio.create_task(session.answer(seq, pump))
            await asyncio.sleep(0.05)
            await end()
        for task in (touch, poll):
            with pytest.raises(session_gone()):
                await asyncio.wait_for(task, 3)
        assert not calls


def session_gone():
    """Return the exception of an ended key."""
    from custom_components.stillpanel.session import Gone

    return Gone


async def test_replaced_while_it_draws(hass, entry, client, admin):
    """Of two questions only one gets the new picture."""
    hass.states.async_set("switch.pump", "off")
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], rev=0, layout=page_of(card("tile", 0, 2, "switch.pump")))
    seq = (await ask())["seq"]
    old = asyncio.create_task(session.answer(seq, None))
    await asyncio.sleep(0.2)
    async with session.lock:
        hass.states.async_set("switch.pump", "on")
        await asyncio.sleep(0.2)
        new = asyncio.create_task(session.answer(seq, None))
        await asyncio.sleep(0.1)
    old, new = await asyncio.wait_for(asyncio.gather(old, new), 4)
    assert old.get("replaced") and not old["parts"] and new["parts"]


@pytest.mark.parametrize("expected_lingering_timers", [True])  # the connection of the editor in this test
async def test_home_assistant_stops(hass, entry, client, admin):
    """An open question does not hold up the end of Home Assistant."""
    _, ask, _ = await paired(client, admin)
    waiting = asyncio.create_task(ask((await ask())["seq"]))
    await asyncio.sleep(0.2)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    assert (await asyncio.wait_for(waiting, 2))["replaced"]


async def test_a_room_goes_out_at_once(hass, entry, client, admin):
    """Eight slow lamps are switched together, not one after another."""
    area, registry, got = ar.async_get(hass).async_create("Hall"), er.async_get(hass), []
    for i in range(8):
        lamp = registry.async_get_or_create("light", "test", str(i), suggested_object_id=f"l{i}")
        registry.async_update_entity(lamp.entity_id, area_id=area.id)
        hass.states.async_set(lamp.entity_id, "on")

    async def slow(call):
        got.append(call)
        await asyncio.sleep(4)

    hass.services.async_register("light", "turn_off", slow)
    panel, ask, _ = await paired(client, admin)
    await admin("save", panel=panel["id"], rev=0, layout=page_of(card("room", 0, 3, area=area.id)))
    seq, begun = (await ask())["seq"], time.monotonic()
    await ask(seq, places(entry.runtime_data.sessions[panel["id"]], "room", "room0", 0)[0])
    assert len(got) == 8 and time.monotonic() - begun < 3.8


async def test_a_slow_calendar(hass, entry, client, admin):
    """A touch does not wait for a slow calendar; its events come with the next question."""
    hass.states.async_set("calendar.family", "off")

    async def slow(call):
        await asyncio.sleep(3)
        return {"calendar.family": {"events": []}}

    hass.services.async_register("calendar", "get_events", slow, supports_response=SupportsResponse.ONLY)
    panel, ask, _ = await paired(client, admin)
    layout = page_of(tabs=2)
    layout["tabs"][1]["cards"] = [card("agenda", 0, 5, "calendar.family")]
    await admin("save", panel=panel["id"], rev=0, layout=layout)
    seq, begun = (await ask())["seq"], time.monotonic()
    answer = await ask(seq, places(entry.runtime_data.sessions[panel["id"]], "tab", 1)[0])
    assert time.monotonic() - begun < 2.2
    later = await ask(answer["seq"])
    assert later["parts"] and time.monotonic() - begun < 5


async def test_odd_devices(hass, entry, client, admin):
    """Degrees in °F go by one; a cover without a state can be moved; commands a device lacks are off; a lost device is a fault."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    warmer = async_mock_service(hass, "climate", "set_temperature")
    hass.states.async_set("climate.hall", "heat", {"temperature": 70, "current_temperature": 68})
    hass.states.async_set("cover.awning", "unknown", {"supported_features": 3})
    hass.states.async_set("binary_sensor.router", "off", {"device_class": "connectivity"})
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], rev=0, layout=page_of(card("climate", 0, 3, "climate.hall"), card("cover", 3, 3, "cover.awning"), card("status", 6, 2, "binary_sensor.router", "lock.gone")))
    seq = (await ask(app="\ud800x"))["seq"]
    await ask(seq, places(session, "warm", "climate.hall", 1)[0])
    assert warmer[0].data["temperature"] == 71
    assert {area.action[2] for area in session.areas if area.action[0] == "cover"} == {"open_cover", "close_cover"}
    assert places(session, "faults")
    assert (await admin("get"))["panels"][0]["device"]["app"] == "x"


async def test_a_question_in_two_pieces(entry, client, admin):
    """A slow network may split the body."""
    _, _, known = await paired(client, admin)

    async def pieces():
        import json

        body = json.dumps(known).encode()
        yield body[:40]
        await asyncio.sleep(0.1)
        yield body[40:]

    assert (await client.post(PAGE, data=pieces())).status == 200


async def test_forecasts(hass, entry):
    """Services without a forecast by days: by day and night, or by hours."""
    today = dt_util.start_of_local_day()
    answers = {
        "daily": [{"datetime": (today - timedelta(days=1)).isoformat(), "temperature": 1}, {"datetime": today.isoformat(), "temperature": 9, "templow": 2, "condition": "sunny"}],
        "twice_daily": [{"datetime": (today + timedelta(hours=6)).isoformat(), "is_daytime": True, "temperature": 9, "condition": "sunny"}, {"datetime": (today + timedelta(hours=18)).isoformat(), "is_daytime": False, "temperature": 2, "condition": "rainy"}],
        "hourly": [{"datetime": (today + timedelta(hours=hour)).isoformat(), "temperature": hour % 10, "condition": "sunny" if hour == 13 else "rainy"} for hour in range(24)],
    }

    async def ask(call):
        return {call.data["entity_id"]: {"forecast": answers[call.data["type"]]}}

    hass.services.async_register("weather", "get_forecasts", ask, supports_response=SupportsResponse.ONLY)
    home, found = entry.runtime_data.home, {}
    for features in (0, 1, 7, 4, 6, 2):
        hass.states.async_set("weather.home", "sunny", {"supported_features": features})
        found[features] = await home._forecast("weather.home")
        assert len(found[features]) == 1 and found[features][0].icon == found[1][0].icon if 1 in found else True
    assert (found[4][0].high, found[4][0].low) == (9, 2) == (found[1][0].high, found[1][0].low)
    assert (found[2][0].high, found[2][0].low) == (9, 0)


async def test_times_of_sensors(hass, entry):
    """The year 1 means never, and hours follow the clock of the home."""
    await hass.config.async_set_time_zone("America/New_York")
    for value, text in (("0001-01-01T00:00:00+00:00", "Never"), ("2026-12-30T20:05:00+00:00", "Dec 30, 15:05"), ("soon", "soon")):
        hass.states.async_set("sensor.last", value, {"device_class": "timestamp"})
        assert state_text(hass, hass.states.get("sensor.last")) == text
    hass.states.async_set("sensor.last", "2026-12-30T20:05:00+00:00", {"device_class": "timestamp"})
    assert state_text(hass, hass.states.get("sensor.last"), False) == "Dec 30, 3:05 PM"


async def test_guessing_a_pin(hass, entry, client, admin):
    """Every five wrong PINs the wait doubles, up to a quarter of an hour."""
    panel, _, _ = await paired(client, admin)
    await admin("change", panel=panel["id"], changes={"pin": "1234"})
    session, waits = entry.runtime_data.sessions[panel["id"]], []
    for _ in range(6):
        for _ in range(5):
            assert await session.right_pin("0000") == "Wrong PIN"
        waits.append(round(session.wait_until - time.monotonic()))
        assert "Wait" in await session.right_pin("1234")
        session.wait_until = 0
    assert waits == [60, 120, 240, 480, 900, 900]
    assert await session.right_pin("1234") == "" and session.wrong == 0


async def test_saved_while_it_draws(hass, entry, client, admin, monkeypatch):
    """A page that is saved during a drawing and looks the same keeps its buttons."""
    from custom_components.stillpanel import session as module

    calls, compose = async_mock_service(hass, "switch", "turn_on"), module.compose
    hass.states.async_set("switch.pump", "off")
    monkeypatch.setattr(module, "compose", lambda *args: (time.sleep(0.2), compose(*args))[1])
    panel, ask, _ = await paired(client, admin)
    session, layout = entry.runtime_data.sessions[panel["id"]], page_of(card("tile", 0, 2, "switch.pump"), tabs=2)
    await admin("save", panel=panel["id"], rev=0, layout=layout)
    seq = (await ask())["seq"]
    drawing = asyncio.create_task(session._draw())
    await asyncio.sleep(0.05)
    layout["tabs"][1]["name"] = "Tab 1"
    await admin("save", panel=panel["id"], rev=1, layout=layout)
    await drawing
    answer = await ask(seq)
    await ask(answer["seq"], places(session, "switch")[0])
    assert len(calls) == 1


async def test_a_touch_overtakes_a_slow_calendar(hass, entry, client, admin):
    """While an open question fetches a slow calendar, a touch is answered."""
    hass.states.async_set("calendar.family", "off")

    async def slow(call):
        await asyncio.sleep(4)
        return {"calendar.family": {"events": []}}

    hass.services.async_register("calendar", "get_events", slow, supports_response=SupportsResponse.ONLY)
    panel, ask, _ = await paired(client, admin)
    session, layout = entry.runtime_data.sessions[panel["id"]], page_of(tabs=2)
    layout["tabs"][1]["cards"] = [card("agenda", 0, 5, "calendar.family")]
    await admin("save", panel=panel["id"], rev=0, layout=layout)
    seq = (await ask())["seq"]
    seq = (await ask(seq, places(session, "tab", 1)[0]))["seq"]
    poll = asyncio.create_task(ask(seq))
    await asyncio.sleep(0.3)
    begun = time.monotonic()
    await ask(seq, places(session, "tab", 0)[0])
    assert time.monotonic() - begun < 1
    assert (await asyncio.wait_for(poll, 5)).get("replaced")


async def test_an_old_list_does_not_come_back(hass, entry):
    """An answer that was on its way when the list changed is not kept."""
    home, answers = entry.runtime_data.home, ["new", "old"]

    async def ask():
        value = answers.pop()
        await asyncio.sleep(0.3 if value == "old" else 0)
        return value

    key = ("todo.shopping", "items")
    first = asyncio.create_task(home._keep(key, 20, ask))
    await asyncio.sleep(0.05)
    home.forget("todo.shopping")
    assert await home._keep(key, 20, ask) == "new"
    await first
    assert await home._keep(key, 20, ask) == "new" and not home._asked
    home.forget("todo.shopping")

    async def later():
        await asyncio.sleep(0.2)
        return "newest"

    assert await home._keep(key, 20, later, 0.05) == "new", "the former list stays until the new one is there"
    assert await home._keep(key, 20, later) == "newest"


async def test_the_yes_of_another_question(hass, entry, client, admin):
    """A yes belongs to its own question; a new PIN ends the waiting."""
    opened, unlocked = async_mock_service(hass, "cover", "open_cover"), async_mock_service(hass, "lock", "unlock")
    hass.states.async_set("cover.garage", "closed", {"device_class": "garage"})
    hass.states.async_set("lock.front", "locked")
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], rev=0, layout=page_of(card("cover", 0, 3, "cover.garage"), card("lock", 4, 2, "lock.front")))
    seq = (await ask())["seq"]
    seq = (await ask(seq, places(session, "lock")[0]))["seq"]
    yes = places(session, "sure")[0]
    seq = (await ask(seq, places(session, "close")[0]))["seq"]
    seq = (await ask(seq, places(session, "cover", "cover.garage", "open_cover")[0]))["seq"]
    seq = (await ask(seq, yes))["seq"]
    assert not opened and not unlocked
    await ask(seq, places(session, "sure")[0])
    assert len(opened) == 1
    session.wrong, session.wait_until = 20, time.monotonic() + 900
    await admin("change", panel=panel["id"], changes={"pin": "4321"})
    assert await session.right_pin("4321") == ""
