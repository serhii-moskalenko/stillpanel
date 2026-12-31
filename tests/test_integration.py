"""The integration inside Home Assistant: readers, pages, touches, settings, the editor's commands."""

import asyncio
import base64
from datetime import timedelta
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile
import zlib

from PIL import Image
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.stillpanel import light, session as session_module
from custom_components.stillpanel.const import DOMAIN
from custom_components.stillpanel.readers import find
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

SIZE = {"width": 758, "height": 1024}
PAGE = "/api/stillpanel/page"


@pytest.fixture
async def entry(hass, hass_ws_client):
    """A running integration."""
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Stillpanel")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def client(entry, hass_client_no_auth):
    """A reader without any login."""
    return await hass_client_no_auth()


@pytest.fixture
async def admin(hass, entry, hass_ws_client):
    """The editor: call(name, **data) returns the answer or raises with its message."""
    ws, number = await hass_ws_client(hass), 100

    async def call(command, /, **data):
        nonlocal number
        number += 1
        await ws.send_json({"id": number, "type": f"stillpanel/{command}", **data})
        while (answer := await ws.receive_json())["id"] != number or answer["type"] != "result":
            pass
        if not answer["success"]:
            raise RuntimeError(answer["error"]["message"])
        return answer["result"]

    return call


def key_of(answer):
    """The key in the ZIP of a reader."""
    text = zipfile.ZipFile(io.BytesIO(base64.b64decode(answer["zip"]))).read("applications/stillpanel/stillpanel.cfg").decode()
    return dict(line.split(" = ") for line in text.splitlines() if " = " in line)["key"]


def read_frame(body):
    """What a reader makes of an answer (PROTOCOL.md)."""
    head, data = body.split(b"\n\n", 1)
    out = {"full": False, "areas": None, "parts": []}
    for line in head.decode().split("\n"):
        name, *words = line.split()
        if name == "seq":
            out["seq"] = int(words[0])
        elif name == "refresh":
            out["full"] = words[0] == "full"
        elif name == "replaced":
            out["replaced"] = True
        elif name == "areas":
            out["areas"] = []
        elif name == "area":
            out["areas"].append([words[0], *map(int, words[1:])])
        elif name == "part":
            x, y, w, h, size = map(int, words)
            out["parts"].append([x, y, w, h, Image.frombytes("L", (w, h), zlib.decompress(data[:size]))])
            data = data[size:]
    assert not data
    return out


async def paired(client, admin, name="Hall", **more):
    """Connect a reader. Returns its panel and its way to ask for a page."""
    made = await admin("package", name=name, model="623", host="192.168.1.10")
    panel = await admin("change", panel=made["panel"]["id"], changes={"clear_tabs": False})
    known = {"panel": panel["id"], "key": key_of(made), "format": "frame", **SIZE, **more}

    async def ask(have=0, touch=None, **extra):
        answer = await client.post(PAGE, json={**known, "have": have, **extra, **({"touch": touch} if touch else {})})
        assert answer.status == 200, answer.status
        return read_frame(await answer.read())

    return panel, ask, known


def card(kind, y, h, *entities, **options):
    return {"id": f"{kind}{y}", "kind": kind, "x": 0, "y": y, "w": 12, "h": h, "entities": list(entities), "options": options}


def page_of(*cards, tabs=1, **more):
    return {"tabs": [{"id": "one", "name": "Home", "icon": "home", "cards": list(cards)}, *({"id": f"t{i}", "name": f"Tab {i}", "icon": "star", "cards": []} for i in range(1, tabs))], "bar": "bottom", "labels": "both", "position": "up", **more}


def places(session, *action):
    """Return the ids of places whose action begins like this."""
    return [area.id for area in session.areas if area.action[: len(action)] == action]


async def test_key(hass, entry, client, admin):
    """A key works for its own page only; a removed reader is told so."""
    panel, _, good = await paired(client, admin, "  Hall   panel ")
    assert panel["name"] == "Hall panel" and panel["device"]["width"] == 758
    assert (await client.post(PAGE, json=good)).status == 200
    for wrong in ({"key": "0" * 64}, {"key": None}, {"key": ""}, {"panel": "nobody"}, {"panel": 5}):
        assert (await client.post(PAGE, json={**good, **wrong})).status == 410
    saved = json.dumps(entry.runtime_data.panels)
    assert good["key"] not in saved and good["key"] not in json.dumps(await admin("get"))
    assert hass.states.get("binary_sensor.hall_panel_connectivity").state == "on"

    await admin("remove", panel=panel["id"])
    assert (await client.post(PAGE, json=good)).status == 410
    await hass.async_block_till_done()
    assert not dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


async def test_bad_questions(entry, client, admin):
    """Nonsense is refused, and only the home network is answered."""
    for body, status in ((b"", 400), (b"[1]", 400), (b"\xff", 400), (b"{" * 5000, 413)):
        assert (await client.post(PAGE, data=body)).status == status
    assert (await client.get(PAGE)).status == 405
    panel, _, known = await paired(client, admin)
    assert (await client.post(PAGE, json={**known, "width": 4000, "height": 4000})).status == 400
    assert (await client.post(PAGE, json={**known, "width": "x", "height": -5, "model": "\n<b>" * 50, "firmware": ["x"] * 99, "battery": "full"})).status == 200
    device = entry.runtime_data.panels[panel["id"]]["device"]
    assert (device["width"], device["height"]) == (758, 1024) and len(device["firmware"]) <= 40 and "\n" not in device["model"]
    with patch("custom_components.stillpanel.http.is_local", return_value=False):
        assert (await client.post(PAGE, json=known)).status == 403
    with patch("custom_components.stillpanel.http.is_cloud_connection", return_value=True):
        assert (await client.post(PAGE, json=known)).status == 403


async def test_no_browser(hass, client, admin, entry, hass_storage):
    """A browser of 0.1.0 is told that it is over; its pages stay and wait for a PocketBook."""
    assert (await client.post("/api/stillpanel/hello", json=SIZE)).status == 410
    assert (await client.get("/stillpanel-reader")).status == 410
    panel, _, known = await paired(client, admin)
    assert (await client.post(PAGE, json={**known, "format": "json"})).status == 410
    await admin("save", panel=panel["id"], layout=page_of(tabs=2), rev=0)
    entry.runtime_data.panels[panel["id"]]["device"].update(kind="browser", model="Test")
    await entry.runtime_data.save()
    assert await hass.config_entries.async_reload(entry.entry_id)
    now = (await admin("get"))["panels"][0]
    assert now["device"]["kind"] == "pocketbook" and now["model"] is None and len(now["boards"][0]["layout"]["tabs"]) == 2


async def test_models(hass, entry, client, admin):
    """A chosen model has its own screen; a reader corrects a wrong choice, but not under a page that is made."""
    known = await admin("get")
    assert {"number": "1040", "name": "InkPad X", "width": 1404, "height": 1872, "inches": 10.3, "light": True, "colour": False, "tested": False} in known["models"]
    assert not {model["number"] for model in known["models"]} & set(known["no_touch"])
    for name, title in (("623", "Touch Lux"), ("PocketBook 740 (PB740)", "InkPad 3"), ("626(2)-TL3", "Touch Lux 2, Touch Lux 3"), ("740-3", "InkPad 3 Pro"), ("PB700K3", "Era Color"), ("743g", "InkPad 4"), ("PocketBook Color Lux", "Color Lux"), ("615W", None), ("1040D", None), ("", None)):
        assert getattr(find(name), "name", None) == title, name
    with pytest.raises(RuntimeError, match="Choose your reader"):
        await admin("package", name="x", host="192.168.1.10")
    with pytest.raises(RuntimeError, match="do not make a screen"):
        await admin("package", name="x", host="192.168.1.10", screen={"width": 758, "height": 1024, "inches": 40})

    own = (await admin("package", name="Own", host="192.168.1.10", screen={"width": 1000, "height": 1500, "inches": 7.5}))["panel"]
    assert own["model"] is None and (own["device"]["width"], own["device"]["inches"]) == (1000, 7.5)

    made = await admin("package", name="Hall", host="192.168.1.10", model="740")
    ask = {"panel": made["panel"]["id"], "key": key_of(made), "format": "frame", "width": 1404, "height": 1872, "model": "PocketBook 1040", "firmware": "U1040.6.8.1", "app": "0.2.0"}
    assert (await client.post(PAGE, json=ask)).status == 200
    now = next(panel for panel in (await admin("get"))["panels"] if panel["name"] == "Hall")
    assert now["device"]["inches"] == 10.3 and now["device"]["model"] == "PocketBook 1040 InkPad X" and now["device"]["firmware"] == "U1040.6.8.1" and now["other_size"] is None
    device = next(one for one in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id) if one.name == "Hall")
    assert (device.model, device.sw_version) == ("PocketBook 1040 InkPad X", "0.2.0")
    assert (await client.post(PAGE, json={**ask, "model": "PocketBook 901"})).status == 200
    assert entry.runtime_data.panels[now["id"]]["device"]["model"] == "PocketBook 1040 InkPad X", "a reader that does not know itself"
    await admin("save", panel=now["id"], layout=page_of(), rev=0)
    assert (await client.post(PAGE, json={**ask, "model": "623", "width": 758, "height": 1024})).status == 200
    now = next(panel for panel in (await admin("get"))["panels"] if panel["name"] == "Hall")
    assert now["other_size"] == [758, 1024, 212] and now["device"]["width"] == 1404
    now = await admin("change", panel=now["id"], changes={"use_size": True})
    assert (now["device"]["width"], now["device"]["inches"], now["other_size"]) == (758, 6.0, None)


async def test_page_and_touch(hass, entry, client, admin):
    """The first answer is whole; a touch switches a lamp; the change comes as a part that fits onto the old page."""
    calls = async_mock_service(hass, "light", "turn_on"), async_mock_service(hass, "light", "turn_off")
    hass.states.async_set("light.hall", "off", {"friendly_name": "Hall", "supported_color_modes": ["brightness"]})
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    empty = await ask()
    assert empty["full"] and empty["parts"][0][:4] == [0, 0, 758, 1024]
    saved = await admin("save", panel=panel["id"], layout=page_of(card("light", 0, 3, "light.hall", look="levels")), rev=0)
    assert saved["boards"][0]["rev"] == 1
    first = await ask(empty["seq"])
    assert first["full"], "a new layout is drawn afresh"
    top = [area for area in session.areas if area.action[:1] == ("level",)]
    await ask(first["seq"], touch=top[-1].id)
    assert calls[0][0].data == {"entity_id": "light.hall", "brightness_pct": 100}
    await ask(first["seq"], touch=top[0].id)
    assert calls[1][0].data == {"entity_id": "light.hall"}
    await ask(first["seq"], touch="nothing-here")

    waiting = asyncio.create_task(ask(first["seq"]))
    await asyncio.sleep(0.3)
    assert not waiting.done()
    hass.states.async_set("light.hall", "on", {"friendly_name": "Hall", "supported_color_modes": ["brightness"], "brightness": 255})
    second = await asyncio.wait_for(waiting, 3)
    assert not second["full"] and second["seq"] > first["seq"]
    whole = first["parts"][0][4]
    for x, y, _, h, part in second["parts"]:
        assert h < 300
        whole.paste(part, (x, y))
    assert whole.tobytes() == session.image.tobytes()
    assert (await ask(first["seq"]))["parts"] and not (await ask(first["seq"]))["full"], "a lost answer can be asked for again"
    assert (await ask(12345))["full"]
    same = await asyncio.wait_for(ask(session.seq, now=True), 3)
    assert same["seq"] == session.seq and not same["parts"] and not same["full"], "after a lost connection the answer comes at once"


async def test_frame(hass, entry, client, admin):
    """The form for an app in C."""
    _, _, known = await paired(client, admin)
    body = await (await client.post(PAGE, json={**known, "format": "frame", "have": 0})).read()
    head, data = body.split(b"\n\n", 1)
    lines = head.decode().split("\n")
    assert lines[0] == "stillpanel 1" and lines[2] == "light -1 -1" and lines[3] == "refresh full"
    x, y, w, h, size = map(int, lines[-1].split()[1:])
    assert (x, y, w, h) == (0, 0, 758, 1024) and size == len(data) and len(zlib.decompress(data)) == 758 * 1024


async def test_a_newer_question_replaces_the_older(entry, client, admin):
    """Two windows with one key do not hold two places."""
    _, ask, _ = await paired(client, admin)
    first = await ask()
    old = asyncio.create_task(ask(first["seq"]))
    await asyncio.sleep(0.2)
    new = asyncio.create_task(ask(first["seq"]))
    assert (await asyncio.wait_for(old, 3)).get("replaced")
    assert not new.done()
    new.cancel()


async def test_doors(hass, entry, client, admin):
    """A lock asks first, then takes a PIN; wrong ones are counted."""
    unlock, lock, cover = async_mock_service(hass, "lock", "unlock"), async_mock_service(hass, "lock", "lock"), async_mock_service(hass, "cover", "open_cover")
    hass.states.async_set("lock.front", "locked", {"friendly_name": "Front"})
    hass.states.async_set("cover.garage", "closed", {"friendly_name": "Garage", "device_class": "garage"})
    hass.states.async_set("cover.blind", "closed", {"friendly_name": "Blind", "device_class": "blind"})
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], layout=page_of(card("lock", 0, 2, "lock.front"), card("cover", 2, 3, "cover.garage"), card("cover", 5, 3, "cover.blind")), rev=0)
    seq = (await ask())["seq"]

    async def touch(*action):
        nonlocal seq
        seq = (await ask(seq, touch=places(session, *action)[-1]))["seq"]

    await touch("lock", "lock.front")
    assert not unlock and session.state.window["kind"] == "sure"
    await touch("close")
    assert not unlock and session.state.window is None
    await touch("lock", "lock.front")
    await touch("sure")
    assert len(unlock) == 1
    await touch("cover", "cover.garage", "open_cover")
    assert not cover and session.state.window
    await touch("close")
    await touch("cover", "cover.blind", "open_cover")
    assert len(cover) == 1

    with pytest.raises(RuntimeError, match="Set a PIN first"):
        await admin("change", panel=panel["id"], changes={"guard": "pin"})
    for pin in ("12", "12ab", "1" * 13, "١٢٣٤"):
        with pytest.raises(RuntimeError, match="4 to 12 digits"):
            await admin("change", panel=panel["id"], changes={"pin": pin})
    changed = await admin("change", panel=panel["id"], changes={"pin": "2580", "guard": "pin"})
    assert changed["has_pin"] and "2580" not in json.dumps(entry.runtime_data.panels)
    seq = (await ask())["seq"]
    await touch("lock", "lock.front")

    async def pin(digits):
        for digit in digits:
            await touch("digit", digit)
        await touch("sure")

    for _ in range(5):
        await pin("1111")
        assert session.state.window["note"] == "Wrong PIN"
    await pin("2580")
    assert "Wait" in session.state.window["note"] and len(unlock) == 1
    session.wait_until = 0
    await pin("2580")
    assert len(unlock) == 2 and session.state.window is None
    hass.states.async_set("lock.front", "unlocked", {"friendly_name": "Front"})
    seq = (await ask(seq))["seq"]
    await touch("lock", "lock.front")
    assert len(lock) == 1, "locking needs no question"


async def test_a_failed_call_is_told(hass, entry, client, admin):
    """An error of a device becomes a window, not a lost touch."""

    async def fail(call):
        raise ValueError("The lamp is out of reach")

    hass.services.async_register("switch", "turn_on", fail)
    hass.states.async_set("switch.pump", "off", {"friendly_name": "Pump"})
    panel, ask, _ = await paired(client, admin)
    await admin("save", panel=panel["id"], layout=page_of(card("tile", 0, 2, "switch.pump")), rev=0)
    session = entry.runtime_data.sessions[panel["id"]]
    seq = (await ask())["seq"]
    await ask(seq, touch=places(session, "switch")[0])
    assert session.state.window == {"kind": "note", "title": "This did not work", "text": "The lamp is out of reach"}


async def test_lists(hass, entry, client, admin):
    """A list of Home Assistant: shown, ticked, and something added with the keyboard."""
    Path(hass.config.path(".storage")).mkdir(parents=True, exist_ok=True)
    todo = MockConfigEntry(domain="local_todo", data={"todo_list_name": "Shopping", "storage_key": "shopping"})
    todo.add_to_hass(hass)
    assert await hass.config_entries.async_setup(todo.entry_id)
    await hass.async_block_till_done()
    for item in ("Milk", "Bread"):
        await hass.services.async_call("todo", "add_item", {"entity_id": "todo.shopping", "item": item}, blocking=True)
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], layout=page_of(card("list", 0, 8, "todo.shopping")), rev=0)
    seq = (await ask())["seq"]
    assert [item.text for item in session.facts.lists["todo.shopping"]] == ["Milk", "Bread"]
    seq = (await ask(seq, touch=places(session, "tick")[0]))["seq"]
    assert hass.states.get("todo.shopping").state == "1"
    assert [item.done for item in session.facts.lists["todo.shopping"]] == [False, True]
    seq = (await ask(seq, touch=places(session, "add")[0]))["seq"]
    for key in ("E", "g", "g"):
        seq = (await ask(seq, touch=places(session, "key", key)[0]))["seq"]
    await ask(seq, touch=places(session, "sure")[0])
    assert hass.states.get("todo.shopping").state == "2"
    assert "Egg" in [item.text for item in session.facts.lists["todo.shopping"]]


async def test_rooms(hass, entry, client, admin):
    """A room finds its lamps and thermometer; a button sets them all."""
    on = async_mock_service(hass, "light", "turn_on")
    area, registry = ar.async_get(hass).async_create("Living room"), er.async_get(hass)
    for name, state, more in (("a", "on", {"brightness": 128, "supported_color_modes": ["brightness"]}), ("b", "off", {"supported_color_modes": ["onoff"]}), ("c", "unavailable", {})):
        entity = registry.async_get_or_create("light", "test", name, suggested_object_id=name)
        registry.async_update_entity(entity.entity_id, area_id=area.id)
        hass.states.async_set(entity.entity_id, state, more)
    entity = registry.async_get_or_create("sensor", "test", "t", suggested_object_id="t")
    registry.async_update_entity(entity.entity_id, area_id=area.id)
    hass.states.async_set("sensor.t", "21.5", {"device_class": "temperature", "unit_of_measurement": "°C"})
    known = await admin("entities")
    assert known["rooms"][0]["id"] == area.id and len(known["rooms"][0]["lights"]) == 3
    assert {one["id"] for one in known["entities"]} >= {"light.a", "sensor.t"}
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], layout=page_of(card("room", 0, 6, area=area.id)), rev=0)
    seq = (await ask())["seq"]
    await ask(seq, touch=places(session, "room", "room0", 30)[0])
    assert [(call.data["entity_id"], call.data.get("brightness_pct")) for call in on] == [("light.a", 30), ("light.b", None)]


async def test_tabs_and_home(hass, entry, client, admin):
    """A tab is a full refresh; after two minutes the first page is back; the hour clears the screen."""
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]
    await admin("save", panel=panel["id"], layout=page_of(tabs=3), rev=0)
    await admin("change", panel=panel["id"], changes={"clear_tabs": True})
    seq = (await ask())["seq"]
    answer = await ask(seq, touch=places(session, "tab", 2)[0])
    assert session.state.tab == 2 and answer["full"]
    session.touched -= 121
    answer = await asyncio.wait_for(ask(answer["seq"]), 3)
    assert session.state.tab == 0 and answer["full"]
    session.cleared -= 3601
    assert (await asyncio.wait_for(ask(answer["seq"]), 3))["full"]


async def test_editor(hass, entry, client, admin, hass_ws_client, hass_read_only_access_token):
    """The editor's commands: pictures, a trial that switches nothing, a second editor, and no way in for others."""
    calls = async_mock_service(hass, "light", "turn_on")
    hass.states.async_set("light.hall", "off", {"supported_color_modes": ["brightness"]})
    panel, _, _ = await paired(client, admin)
    layout = page_of(card("light", 0, 3, "light.hall", look="levels"), card("text", 4, 2, text="Hello"), card("agenda", 7, 4), tabs=2)
    pictures = await admin("draw", panel=panel["id"], layout=layout, tab=0)
    assert set(pictures) == {"light0", "text4", "agenda7"} and all(p.startswith("data:image/png;base64,") for p in pictures.values())
    bare = page_of(card("light", 0, 3, look="levels"))
    bare["tabs"][0]["cards"][0]["entities"] = []
    example, trial = (await admin("draw", panel=panel["id"], layout=bare, tab=0))["light0"], await admin("try", panel=panel["id"], layout=bare, tab=0)
    assert example != pictures["light0"] and not any(area[6] for area in trial["areas"]), "an example is only a picture: nothing on it can be pressed"
    samples = await admin("samples")
    assert len(samples["kinds"]) == 26 and len(samples["templates"]) == 3
    with pytest.raises(RuntimeError, match="does not fit"):
        await admin("draw", panel=panel["id"], layout=page_of(card("text", 40, 2, text="x")), tab=0)
    trial = await admin("try", panel=panel["id"], layout=layout, tab=0)
    button = next(area for area in sorted(trial["areas"], key=lambda a: (a[2], a[1])) if area[6])
    after = await admin("try", panel=panel["id"], touch=sorted((a for a in trial["areas"] if a[6] and a[2] == button[2]), key=lambda a: a[1])[-1][0])
    assert after["image"] != trial["image"] and not calls
    await admin("save", panel=panel["id"], layout=layout, rev=0)
    with pytest.raises(RuntimeError, match="somewhere else"):
        await admin("save", panel=panel["id"], layout=layout, rev=0)
    assert (await admin("preview", panel=panel["id"]))["image"]
    with pytest.raises(RuntimeError, match="was removed"):
        await admin("save", panel="nobody", layout=layout, rev=0)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    for i, name in enumerate(("get", "entities", "samples", "watch")):
        await ws.send_json({"id": i + 1, "type": f"stillpanel/{name}"})
        assert (await ws.receive_json())["error"]["code"] == "unauthorized"


async def test_package(hass, entry, client, admin):
    """The ZIP for a PocketBook holds the app and a key that works; a new one makes the old key useless."""
    with pytest.raises(RuntimeError, match="must be a number"):
        await admin("package", name="x", host="homeassistant.local")
    with pytest.raises(RuntimeError, match="must be a number"):
        await admin("package", name="x", host="fd00::1")
    assert not entry.runtime_data.panels
    made = await admin("package", name="Hall", model="623", host="192.168.1.10")
    settings = []
    for answer in (made, await admin("package", panel=made["panel"]["id"], host="192.168.1.10")):
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(answer["zip"])))
        assert set(archive.namelist()) == {"applications/stillpanel.app", "applications/stillpanel/stillpanel.bin", "applications/stillpanel/stillpanel.cfg"}
        assert archive.read("applications/stillpanel/stillpanel.bin")[:4] == b"\x7fELF"
        text = archive.read("applications/stillpanel/stillpanel.cfg").decode()
        settings.append(dict(line.split(" = ") for line in text.splitlines() if " = " in line))
    assert settings[0]["host"] == "192.168.1.10" and settings[0]["panel"] == settings[1]["panel"] and settings[0]["key"] != settings[1]["key"]
    reader = {"panel": settings[1]["panel"], "format": "frame", "model": "631", "app": "0.2.0", "battery": 55, "charging": False, "width": 1072, "height": 1448}
    assert (await client.post(PAGE, json={**reader, "key": settings[0]["key"]})).status == 410
    assert (await client.post(PAGE, json={**reader, "key": settings[1]["key"]})).status == 200
    device = entry.runtime_data.panels[reader["panel"]]["device"]
    assert (device["width"], device["height"], device["dpi"], device["model"]) == (1072, 1448, 300, "PocketBook 631 Touch HD, Touch HD 2")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.hall_battery").state == "55"


async def test_sideways(hass, entry, client, admin):
    """A reader on its side gets a turned picture; the places turn with it."""
    made = await admin("package", name="Hall", model="623", host="192.168.1.10")
    session = entry.runtime_data.sessions[made["panel"]["id"]]
    await admin("save", panel=made["panel"]["id"], layout=page_of(tabs=2, position="side"), rev=0)
    await session.answer(0, None)
    assert session.image.size == (758, 1024)
    tabs = [area for area in session.areas if area.action[0] == "tab"]
    assert all(area.h > 3 * area.w and area.x == 0 for area in tabs) and tabs[0].y < tabs[1].y


async def test_light(hass):
    """The light of the reader follows the sun, also over midnight and far in the north."""
    hass.config.latitude, hass.config.longitude = 52.5, 13.4
    await hass.config.async_set_time_zone("Europe/Berlin")
    settings = light.clean({"mode": "sun", "evening": 30, "night": 5, "night_from": 23, "after_sunrise": 30, "touch": 40, "level": 999})
    assert settings["level"] == 30

    def at(text):
        return light.levels(hass, settings, dt_util.parse_datetime(text).replace(tzinfo=dt_util.get_time_zone("Europe/Berlin")))

    assert at("2026-12-30 12:00") == (0, 0) and at("2026-12-30 18:00") == (30, 40) and at("2026-12-30 23:30") == (5, 40)
    assert at("2026-12-31 03:00") == (5, 40) and at("2026-12-31 08:10") == (5, 40) and at("2026-12-31 09:00") == (0, 0)
    settings["night_from"] = 25
    assert at("2026-12-31 00:30") == (30, 40) and at("2026-12-31 01:30") == (5, 40)
    hass.config.latitude = 78.2
    assert at("2026-06-21 12:00") == (0, 0) and at("2026-12-21 23:30") == (30, 40)
    assert light.levels(hass, light.clean(None)) == (-1, -1)


async def test_reload_and_remove(hass, entry, client, admin, hass_storage):
    """Pages survive a reload; after the integration is removed nothing is left."""
    panel, ask, known = await paired(client, admin)
    await admin("save", panel=panel["id"], layout=page_of(card("text", 0, 2, text="Hello")), rev=0)
    waiting = asyncio.create_task(client.post(PAGE, json={**known, "have": (await ask())["seq"]}))
    await asyncio.sleep(0.2)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert (await asyncio.wait_for(waiting, 5)).status in (200, 503)
    assert (await client.post(PAGE, json=known)).status == 503
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert (await admin("get"))["panels"][0]["boards"][0]["layout"]["tabs"][0]["cards"][0]["options"]["text"] == "Hello"
    assert (await client.post(PAGE, json=known)).status == 200
    device = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0]
    from custom_components.stillpanel import async_remove_config_entry_device

    assert await async_remove_config_entry_device(hass, entry, device)
    assert (await client.post(PAGE, json=known)).status == 410
    assert "stillpanel" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "stillpanel" not in hass_storage


async def test_offline(hass, entry, client, admin, freezer):
    """A reader that is silent for a while counts as disconnected."""
    panel, ask, _ = await paired(client, admin)
    await ask()
    session = entry.runtime_data.sessions[panel["id"]]
    assert hass.states.get("binary_sensor.hall_connectivity").state == "on"
    session.seen -= session_module.SEEN_S + 1
    freezer.tick(timedelta(seconds=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.hall_connectivity").state == "off"


async def test_dashboards(hass, entry, client, admin):
    """A reader keeps several dashboards and shows one; an entity and a tap on the reader change it."""
    panel, ask, _ = await paired(client, admin)
    session, first = entry.runtime_data.sessions[panel["id"]], panel["shown"]
    entity = next(state.entity_id for state in hass.states.async_all("select"))
    await admin("save", panel=panel["id"], board=first, rev=0, layout=page_of(card("text", 0, 2, text="Day"), card("tile", 3, 2, entity), tabs=2))
    made = await admin("board", panel=panel["id"], do="add", name="main")
    night = made["board"]
    assert [board["name"] for board in made["panel"]["boards"]] == ["Main", "main 2"] and made["panel"]["shown"] == first
    await admin("board", panel=panel["id"], do="name", board=night, name=" Night ")
    answer = await ask()
    begun = session.seq
    await admin("save", panel=panel["id"], board=night, rev=0, layout=page_of(card("tile", 0, 2, entity)))
    assert session.seq == begun and len(session.layout["tabs"]) == 2, "the other one stays on the screen"
    assert hass.states.get(entity).attributes["options"] == ["Main", "Night"] and hass.states.get(entity).state == "Main"

    # a tap on the reader, from the first tab; then an automation
    answer = await ask(answer["seq"], places(session, "next")[0])
    assert hass.states.get(entity).state == "Night" and len(session.layout["tabs"]) == 1 and answer["parts"]
    answer = await ask(answer["seq"], places(session, "next")[0])
    assert hass.states.get(entity).state == "Main"
    answer = await ask(answer["seq"], places(session, "tab", 1)[0])
    await hass.services.async_call("select", "select_option", {"entity_id": entity, "option": "Night"}, blocking=True)
    answer = await ask(answer["seq"])
    assert session.state.tab == 0 and places(session, "next")

    # kept, deleted, and never without one
    await hass.config_entries.async_reload(entry.entry_id)
    now = (await admin("get"))["panels"][0]
    assert now["shown"] == night and [board["rev"] for board in now["boards"]] == [1, 1]
    now = (await admin("board", panel=panel["id"], do="remove", board=night))["panel"]
    assert now["shown"] == first and len(now["boards"]) == 1 and hass.states.get(entity).state == "Main"
    for bad in ({"do": "remove", "board": first}, {"do": "show", "board": night}, {"do": "name", "board": "x", "name": "y"}):
        with pytest.raises(RuntimeError):
            await admin("board", panel=panel["id"], **bad)
    for _ in range(11):
        await admin("board", panel=panel["id"], do="add", name="More")
    with pytest.raises(RuntimeError):
        await admin("board", panel=panel["id"], do="add", name="Too many")


async def test_saved_before_dashboards(hass, hass_storage):
    """What was saved with one layout for a reader becomes its first dashboard."""
    hass_storage["stillpanel"] = {"version": 1, "minor_version": 1, "key": "stillpanel", "data": {"panels": {"old": {"name": "Hall", "key": "x", "device": {"kind": "pocketbook", "model": "PocketBook", "app": "", "width": 758, "height": 1024, "dpi": 212}, "layout": page_of(tabs=3), "rev": 7}}}}
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain="stillpanel")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    panel = entry.runtime_data.panels["old"]
    assert panel["shown"] == "main" and panel["boards"]["main"]["rev"] == 7 and len(entry.runtime_data.sessions["old"].layout["tabs"]) == 3


async def test_new_code_without_a_restart(hass, hass_storage, entry, client, admin, monkeypatch):
    """After an update all files but __init__.py are loaded again, pages and readers stay."""
    import custom_components.stillpanel as loader

    before = loader._own()
    panel, ask, known = await paired(client, admin)
    await admin("save", panel=panel["id"], layout=page_of(card("text", 0, 2, text="Hello")), rev=0)
    waiting = asyncio.create_task(client.post(PAGE, json={**known, "have": (await ask())["seq"]}))
    await asyncio.sleep(0.2)
    try:
        disk = {"manifest.json": (1, 1), "hub.py": (2, 2)}
        monkeypatch.setattr(loader, "_marks", lambda: dict(disk))
        monkeypatch.setattr(loader.Code, "marks", {"manifest.json": (1, 0)})
        for _ in range(3):  # the first look finds the files, the second finds them complete
            async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
            await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.state.name == "LOADED" and type(entry.runtime_data) is not before["custom_components.stillpanel.hub"].Hub, "it runs the new code"
        assert type(entry.runtime_data) is loader._now("hub").Hub and loader.hub is loader._now("hub")
        assert (await asyncio.wait_for(waiting, 5)).status in (200, 503)
        assert (await ask())["parts"], "the reader goes on with its key"
        assert (await admin("get"))["panels"][0]["boards"][0]["layout"]["tabs"][0]["cards"][0]["options"]["text"] == "Hello"
        assert (await admin("version"))["version"] and hass.states.get("binary_sensor.hall_connectivity").state == "on"

        good, disk["hub.py"] = loader._own(), (3, 3)
        real = loader.importlib.import_module
        monkeypatch.setattr(loader.importlib, "import_module", lambda name, *more: 1 / 0 if name.endswith(".hub") else real(name, *more))
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert loader._own() == good and (await ask())["parts"], "new code that does not load changes nothing"
        assert ir.async_get(hass).async_get_issue(DOMAIN, "restart")
    finally:
        loader._put(before)
