"""Pages and cards that are written as code, and dashboards as YAML."""

import asyncio
from datetime import timedelta
import re

import pytest
from pytest_homeassistant_custom_component.common import async_mock_service
from test_integration import admin, client, entry, paired  # noqa: F401

from custom_components.stillpanel import text as texts
from custom_components.stillpanel.code import FUNCTIONS
from homeassistant.core import SupportsResponse
from homeassistant.util import dt as dt_util

YAML = """
stillpanel: 1
screen: [758, 1024]
vars: {floor: 1}
icons:
  dot: '<circle cx="12" cy="12" r="6"/>'
programs:
  pin:
    - action: script.check
      data: {code: "{{ code }}"}
      response_variable: got
    - if: "{{ got.ok }}"
      then:
        - action: stillpanel.show
          data: {page: cellar, vars: {room: attic}, say: "Right, floor {{ floor }}"}
      else:
        - action: stillpanel.show
          data: {say: Wrong}
shared: |
  {% macro head(name) %}{{ text(24, 10, 600, 90, name, 42) }}{% endmacro %}
tabs:
  - id: home
    name: Home
    full: true
    code: |
      {{ head('Floor ' ~ floor) }}
      {{ icon('dot', 700, 10, 40) }}
      {{ button(24, 120, 300, 90, put(floor=2), 'Up', on=floor == 2) }}
      {{ button(24, 220, 300, 90, [call('light.turn_on', 'light.lamp', brightness_pct=40, expect={'light.lamp': 'on'}, called='Lamp'), go('cellar', room='wine')], states('light.lamp')) }}
      {{ button(24, 320, 300, 90, open('sure', what='x'), 'Open') }}
      {{ button(24, 420, 300, 90, run('pin', code='12'), 'Pin') }}
      {{ button(24, 520, 300, 90, ask('Name', say('It is ' ~ typed), text=''), 'Ask') }}
      {{ text(24, 700, 700, 90, message()) }}
    pages:
      - id: cellar
        name: Cellar
        vars: {room: none}
        code: |
          {{ head(room) }}{{ tap(0, 0, 100, 100, back()) }}
windows:
  - id: sure
    name: Sure
    vars: {what: ''}
    code: |
      {{ box(100, 300, 500, 300, 30, 6, 'black') }}{{ text(120, 320, 400, 60, 'Sure ' ~ what) }}{{ button(120, 450, 200, 90, close(), 'No') }}
"""


@pytest.fixture
async def coded(hass, entry, client, admin):
    """A paired reader with the dashboard above, and a way to touch a button by the text on it."""
    hass.states.async_set("light.lamp", "off", {"supported_color_modes": ["brightness"]})
    panel, ask, _ = await paired(client, admin)
    session = entry.runtime_data.sessions[panel["id"]]

    async def save(text):
        read = await admin("read", panel=panel["id"], text=text)
        rev = entry.runtime_data.panels[panel["id"]]["boards"]["main"]["rev"]
        await admin("save", panel=panel["id"], rev=rev, layout=read["layout"])
        return (await ask())["seq"]

    seq = await save(YAML)

    async def touch(x, y):
        nonlocal seq
        area = next(one for one in reversed(session.areas) if one.x <= x < one.x + one.w and one.y <= y < one.y + one.h)
        seq = (await ask(seq, area.id))["seq"]

    def words(sheet=None):
        sheets = session.state.sheets
        assert not [one.error for one in sheets.values() if one.error]
        return [shape[5] for shape in sheets[sheet or ("window" if "window" in sheets else "page")].shapes if shape[0] == "text"]

    return session, touch, words, save, panel, ask


async def test_a_page_of_code(hass, coded):
    """It draws, keeps its variables, switches, waits for the state, opens pages and goes back."""
    session, touch, words, *_ = coded
    assert session.image.size == (758, 1024) and words()[0] == "Floor 1" and "off" in words()
    await touch(50, 150)
    assert words()[0] == "Floor 2" and session.vars == {"floor": 2}

    async def lamp(call):
        assert call.data == {"entity_id": "light.lamp", "brightness_pct": 40}
        hass.states.async_set("light.lamp", "on")

    hass.services.async_register("light", "turn_on", lamp)
    await touch(50, 250)
    assert session.here["id"] == "cellar" and words() == ["wine"]
    await touch(50, 50)
    assert session.here["id"] == "home" and "on" in words()


async def test_a_call_that_does_not_help(hass, coded):
    """A lamp that does not answer is told, and what comes after it in the list is not done."""
    session, touch, words, *_ = coded
    async_mock_service(hass, "light", "turn_on")
    await touch(50, 250)
    assert session.here["id"] == "home" and "Lamp did not answer" in words()


async def test_window_and_keyboard(hass, coded):
    """A window lies over the faint page, only it can be touched; the keyboard gives its text to an action."""
    session, touch, words, *_ = coded
    await touch(50, 350)
    assert words() == ["Sure x"] == ["Sure x"] or words()[0] == "Sure x"
    assert len(session.areas) == 1 and session.image.getpixel((30, 122)) > 200, "the button below is faint"
    await touch(150, 480)
    assert session.state.window is None and session.image.getpixel((174, 121)) == 0
    await touch(50, 550)
    assert session.state.window["kind"] == "keys"
    for key in "Ok":
        session.state.window["typed"] += key
    await session.tap(("sure",))
    await session._draw()
    assert "It is Ok" in words()


async def test_program(hass, coded):
    """A program runs as a script, and stillpanel.show in it means this reader."""
    session, touch, words, *_ = coded
    answers = [{"ok": False}, {"ok": True}]

    async def check(call):
        assert call.data["code"] in (12, "12")
        return answers.pop(0)

    hass.services.async_register("script", "check", check, supports_response=SupportsResponse.OPTIONAL)
    await touch(50, 450)
    assert session.here["id"] == "home" and "Wrong" in words()
    await touch(50, 450)
    assert session.here["id"] == "cellar" and words() == ["attic"] and session.said[0] == "Right, floor 1"
    await hass.services.async_call("stillpanel", "show", {"reader": session.name, "back": True, "window": "sure", "vars": {"what": "you"}}, blocking=True)
    await session._draw()
    assert words()[0] == "Sure you"


async def test_slow_data(hass, coded):
    """fetch() gives none, then the answer; it refuses a service that may change something; a change asks again."""
    session, touch, words, save, *_ = coded
    asked = []

    async def events(call):
        asked.append(call.data["entity_id"])
        await asyncio.sleep(0.05)
        day = dt_util.now().date()
        return {"calendar.home": {"events": [{"start": day.isoformat(), "end": (day + timedelta(days=2)).isoformat(), "summary": "Trip"}]}}

    hass.services.async_register("calendar", "get_events", events, supports_response=SupportsResponse.ONLY)
    async_mock_service(hass, "calendar", "create_event")
    hass.states.async_set("calendar.home", "off", {"friendly_name": "Family"})
    text = YAML.replace("{{ head('Floor ' ~ floor) }}", "{% set all = events(['calendar.home'], days=3) %}{% for day, rows in (all or {}).items() %}{{ text(0, 0, 300, 40, day ~ rows[0].name ~ rows[0].cal ~ rows[0].text) }}{% endfor %}{{ button(400, 120, 300, 90, call('calendar.create_event', 'calendar.home', summary='x'), 'New') }}")
    await save(text)
    today = dt_util.now().date()
    assert words()[:2] == [f"{today + timedelta(days=i)}TripFamilyAll day" for i in range(2)] and len(asked) == 1
    await touch(450, 150)
    assert len(asked) == 2, "what the domain answered may be old after a call to it"
    await save(YAML.replace("{{ head('Floor ' ~ floor) }}", "{{ fetch('script.check') }}{{ fetch('calendar.create_event') }}"))
    assert "only reads" in session.state.sheets["page"].error


@pytest.mark.parametrize(
    ("old", "new", "say"),
    [
        ("Floor ' ~ floor", "Floor ' ~ flor", "line 1 of “Home”: 'flor' is undefined"),
        ("put(floor=2)", "put(flor=2)", "line 3 of “Home”: There is no variable “flor”"),
        ("open('sure', what='x')", "go('nowhere')", "There is no page “nowhere”"),
        ("icon('dot'", "icon('dit'", "no icon “dit”"),
        ("{{ head(room) }}", "{{ box(1, 2, 'a', 4) }}", None),
    ],
)
async def test_what_does_not_run(hass, coded, old, new, say):
    """A mistake is shown on the reader with its line, and the reader goes on."""
    session, _, _, save, *_ = coded
    assert old in YAML
    await save(YAML.replace(old, new))
    if say:
        assert say in session.state.sheets["page"].error
    assert session.image is not None


@pytest.mark.parametrize(
    ("old", "new", "say"),
    [
        ("on=floor == 2) }}", "on=floor == 2 }}", "[Ll]ine 3 of “Home”"),
        ("{% macro head(name) %}", "{% macro head(name %}", "[Ll]ine 1 of the shared code"),
        ("tabs:", "tubs:", "“tubs” is not known"),
        ("    name: Cellar", "    name: [Cellar", "Line"),
        ("        name: Cellar\n", "        name: Cellar\n        name: Two\n", "there twice"),
        ("action: script.check", "action: 12 34", "The program “pin”"),
        ("vars: {room: none}", "vars: {floor: none}", "Give one another name"),
        ("vars: {room: none}", "vars: {w: none}", "cannot be the name"),
        ("dot: '<circle cx=\"12\" cy=\"12\" r=\"6\"/>'", "dot: '<script>'", "An own icon"),
        ("- id: cellar", "- id: home", "no id of its own"),
        ("vars: {floor: 1}", "vars: {floor: 1, a: &a [1, 1, 1, 1, 1, 1, 1, 1, 1, 1], b: &b [*a, *a, *a, *a, *a, *a, *a, *a, *a, *a], c: &c [*b, *b, *b, *b, *b, *b, *b, *b, *b, *b], d: &d [*c, *c, *c, *c, *c, *c, *c, *c, *c, *c], e: &e [*d, *d, *d, *d, *d, *d, *d, *d, *d, *d], f: [*e, *e, *e, *e, *e]}", "says too much"),
    ],
)
async def test_what_cannot_be_read(hass, coded, admin, old, new, say):
    """A text with a mistake is refused, with words that say where it is."""
    panel = coded[4]
    assert old in YAML
    answer = await admin("read", panel=panel["id"], text=YAML.replace(old, new))
    assert "layout" not in answer and re.search(say, answer["error"]), answer.get("error")


async def test_text_and_back(hass, coded, admin):
    """YAML gives the layout it was made of, tabs with their pages in them; “on” stays a word."""
    panel = coded[4]
    layout = (await admin("read", panel=panel["id"], text=YAML))["layout"]
    layout["tabs"].insert(1, {"id": "two", "name": "Two", "icon": "bed", "cards": [{"id": "c9", "kind": "light", "x": 0, "y": 0, "w": 12, "h": 3, "entities": ["light.lamp"], "options": {"look": "tile", "name": "on"}}, {"id": "c1", "kind": "page", "x": 0, "y": 4, "w": 6, "h": 4, "entities": [], "options": {"goto": "three"}}, {"id": "c2", "kind": "code", "x": 6, "y": 4, "w": 6, "h": 4, "entities": [], "options": {"code": "{{ text(0, 0, w, h, w|int) }}"}}]})
    layout["tabs"].append({"id": "three", "name": "Three", "icon": "bed", "hidden": True, "cards": [{"id": "c3", "kind": "back", "x": 0, "y": 0, "w": 12, "h": 2, "entities": [], "options": {}}]})
    out = await admin("text", panel=panel["id"], layout=layout, name="Mine")
    assert out["code"] and "  - id: two" in out["text"] and "at: [0, 0, 12, 3]" in out["text"] and 'name: \'on\'' in out["text"]
    again = (await admin("read", panel=panel["id"], text=out["text"]))["layout"]
    clean = lambda tabs: sorted(({**tab, "under": tab.get("under"), "cards": [{**card, "id": ""} for card in tab["cards"]]} for tab in tabs), key=lambda tab: tab["id"])
    assert again["code"] == layout["code"]
    for mine, theirs in zip(clean(again["tabs"]), clean(layout["tabs"]), strict=True):
        assert {**mine, "under": 0} == {**theirs, "under": 0}
    assert {tab["id"]: tab.get("under") for tab in again["tabs"]} == {"home": None, "two": None, "cellar": None, "sure": None, "three": None}, "a page that is opened there needs no word about it"
    assert texts.owners(again) == {"cellar": "home", "three": "two"}
    loose = texts.read("tabs:\n  - id: a\n    pages:\n      - id: b\n        code: x\n")[0]
    assert loose["tabs"][1]["under"] == "a" and texts.owners(loose) == {"b": "a"}
    assert "      - id: b\n" in texts.write({**loose, "tabs": [{"name": "", "icon": "home", **tab} for tab in loose["tabs"]]})
    lines, rows = out["lines"], out["text"].split("\n")
    for tab in layout["tabs"]:
        assert rows[lines[tab["id"]]["from"] - 1].strip() == f"- id: {tab['id']}"
        if tab.get("code"):
            assert rows[lines[tab["id"]]["code"]].strip() == tab["code"].split("\n")[0].strip()
    assert lines["two"]["code"] is None and lines["home"]["to"] < lines["two"]["from"] + 1
    with pytest.raises(RuntimeError, match="needs “tabs:”"):
        await admin("read", panel=panel["id"], text='{"a": 1}', loose=True)
    odd = await admin("read", panel=panel["id"], loose=True, text="other: 1\ntabs:\n  - id: a\n    cards:\n      - {kind: hologram, at: [0, 0, 1, 1]}\n")
    assert odd["layout"]["tabs"][0]["cards"][0]["kind"] == "hologram"
    assert texts.read(out["text"])[1] == {"name": "Mine"}


async def test_card_of_code_and_trial(hass, coded, admin):
    """A card can be code too; the trial switches only a copy of the states."""
    session, _, _, _, panel, ask = coded
    layout = {"bar": "bottom", "labels": "both", "position": "up", "tabs": [{"id": "a", "name": "A", "icon": "home", "vars": {"n": 1}, "cards": [{"id": "k", "kind": "code", "x": 0, "y": 0, "w": 6, "h": 4, "entities": [], "options": {"code": "{{ button(0, 0, w, h, [call('light.turn_on', 'light.lamp'), put(n=n + 1)], states('light.lamp') ~ states.light.lamp.state ~ n, on=is_state('light.lamp', 'on')) }}"}}]}, {"id": "b", "name": "B", "icon": "home", "cards": []}]}
    calls = async_mock_service(hass, "light", "turn_on")
    first = await admin("try", panel=panel["id"], layout=layout)
    assert len(first["areas"]) == 3
    second = await admin("try", panel=panel["id"], touch=first["areas"][0][0])
    assert not calls and second["image"] != first["image"] and not second["error"]
    pictures = await admin("draw", panel=panel["id"], layout=layout, tab=0)
    assert set(pictures) == {"k"}
    layout["tabs"][0] = {"id": "a", "name": "A", "icon": "home", "cards": [], "code": "{{ text(0, 0, w, h, 'Hello') }}"}
    layout["tabs"].append({"id": "w", "name": "W", "icon": "home", "cards": [], "window": True, "code": "{{ box(80, 300, 598, 300, 30, 6, 'black') }}{{ button(120, 420, 300, 100, close(), 'No') }}"})
    page = await admin("draw", panel=panel["id"], layout=layout, tab=0)
    window = await admin("draw", panel=panel["id"], layout=layout, tab=2, whole=True)
    assert set(page) == set(window) == {"page"} and page != window
    assert set(await admin("draw", panel=panel["id"], layout=layout, tab=1, whole=True)) == {"page"}, "a page of cards as one picture"
    layout["tabs"][0]["code"] = "{{ nope }}"
    assert "line 1 of “A”" in (await admin("draw", panel=panel["id"], layout=layout, tab=0))["!"]
    trial = await admin("try", panel=panel["id"], layout={**layout, "tabs": [{**layout["tabs"][0], "code": "{{ button(0, 0, 99, 99, open('w'), 'W') }}"}, *layout["tabs"][1:]]})
    assert (await admin("try", panel=panel["id"], touch=trial["areas"][0][0]))["window"] == "w"


async def test_words_that_yaml_takes_for_something_else(hass, coded, admin):
    """Times and numbers with a nought in front stay words; a value that would be left out is refused; odd forms have a sentence."""
    panel = coded[4]["id"]
    base = "vars: {until: 22:30, pin: 007, n: -5, f: 1.5}\ntabs:\n  - id: 0\n    cards:\n      - {kind: slot, at: [0, 0, 4, 3]}\n      - {kind: page, at: [4, 0, 4, 4], goto: 2}\n  - {id: 2, code: x}\n"
    layout = (await admin("read", panel=panel, text=base))["layout"]
    assert layout["code"]["vars"] == {"until": "22:30", "pin": "007", "n": -5, "f": 1.5}
    assert [card["kind"] for card in layout["tabs"][0]["cards"]] == ["slot", "page"] and layout["tabs"][0]["cards"][1]["options"]["goto"] == "2"
    text = (await admin("text", panel=panel, layout=layout))["text"]
    assert (await admin("read", panel=panel, text=text))["layout"] == layout
    for old, new, say in (("goto: 2", "box: no", "true or false"), ("goto: 2", "ask: yes", "true or false"), ("goto: 2", "align: center", "left, centre"), ("tabs:", "bar: buttom\ntabs:", "bottom, top"), ("goto: 2", "look: odd", "no look"), ("kind: page", "kind: [page]", "no card"), ("code: x", "cards: 5", "is a list"), ("code: x", "icon: [home]", "no icon"), ("code: x", "pages: 5", "is a list"), ("code: x", "cards: [{kind: light, at: [a, b, c, d], entities: 5}]", "")):
        answer = await admin("read", panel=panel, text=base.replace(old, new))
        assert re.search(say, answer["error"]), answer
    broken = await admin("read", panel=panel, text="tabs:\n  - {id: a, name: Page, code: x}\n  - {id: b, name: Page, code: '{{ x( }}'}\n")
    assert broken["page"] == "b"
    window = texts.read("tabs:\n  - {id: a, code: \"{{ open('w') }}\"}\npages:\n  - {id: p, code: x}\nwindows:\n  - {id: w, code: \"{{ go('p') }}\"}\n")[0]
    assert texts.owners(window) == {"p": "a"}
    kept = await admin("text", panel=panel, layout={**layout, "source": {"text": "# note", "of": "1"}})
    assert "note" not in kept["text"]


async def test_guide(hass, coded, admin):
    """The guide names every function and every icon, and its example works."""
    guide = (await admin("guide"))["text"]
    for name in FUNCTIONS:
        assert re.search(rf"`[^`\n]*\b{name}\(", guide), name
    assert "ICONS" not in guide and "sofa" in guide.split("## Icons")[1]
    example = guide.split("```yaml\n")[1].split("```")[0]
    answer = await admin("read", panel=coded[4]["id"], text=example)
    assert "error" not in answer, answer["error"]
    for tab in range(len(answer["layout"]["tabs"])):
        assert "!" not in (drawn := await admin("draw", panel=coded[4]["id"], layout=answer["layout"], tab=tab, whole=True)), drawn["!"]


async def test_message_without_help(hass, coded):
    """A page that does not ask for the message still shows it, in a strip that a touch takes away."""
    session, touch, _, save, *_ = coded
    await save(YAML.replace("{{ text(24, 700, 700, 90, message()) }}", ""))
    session.say("Hello")
    await session._draw()
    assert session.state.said == "Hello" and session.image.getpixel((740, 1000)) == 0
    await touch(700, 1000)
    assert not session.state.said and session.image.getpixel((740, 1000)) == 255


async def test_other_screens(hass, entry, client, admin, coded):
    """The same code fills a reader with more pixels, and one of another shape keeps its proportions."""
    session, _, _, _, _, _ = coded
    layout = session.layout
    for size in ((1072, 1448), (1404, 1872), (1000, 2000)):
        session.panel["device"].update(width=size[0], height=size[1], dpi=300)
        session.panel["boards"]["main"]["layout"] = layout
        await session._draw()
        assert session.image.size == size and not session.state.sheets["page"].error
        area = session.areas[0]
        assert abs(area.w / area.h - 300 / 90) < 0.05 and area.x > 24


WIDGETS = """
stillpanel: 1
screen: [758, 1024]
vars: {n: 1}
shared: |
  {% set wide = w - 20 %}
  {% macro frame(words) %}{{ box(0, 0, w, h) }}{{ text(10, 0, wide, h, words) }}{% endmacro %}
  {% macro broken() %}{{ nowhere() }}{% endmacro %}
menu: |
  {{ text(0, 912, 300, 112, 'Menu ' ~ page) }}{{ tap(400, 912, 300, 112, go('b')) }}
widgets:
  words:
    name: Words
    size: [6, 3]
    fields:
      says: {name: Says, default: Hello}
      loud: {type: switch}
      size: {type: number, default: 3}
      how: {type: choice, options: {'on': First, soft: Second}}
      lamp: {type: entity, domains: [light]}
      opens: {type: page}
    code: |
      {{ frame(says ~ card ~ loud ~ size ~ how ~ n) }}
      {{ tap(0, 0, w, h, [put(n=n + 1)] + ([go(opens)] if opens else [])) }}
tabs:
  - id: a
    name: A
    cards:
      - {widget: words, at: [0, 0, 12, 4], exact: [30, 20, 700, 200], with: {says: One, how: soft}}
      - {widget: words, at: [0, 4, 12, 4], exact: [30, 240, 700, 200], with: {opens: c, loud: true}}
  - id: b
    name: B
    cards: [{widget: words, at: [0, 0, 6, 3]}]
  - {id: c, name: C, code: "{{ tap(0, 0, 9, 9, back()) }}"}
"""


async def test_own_widgets(hass, coded, admin):
    """A dashboard brings its own cards with fields, exact places and a menu; a touch reaches the right one."""
    session, touch, _, save, panel, _ = coded
    await save(WIDGETS)
    first, second = (card["id"] for card in session.here["cards"])
    said = lambda key: next(shape[5] for shape in session.state.sheets[key].shapes if shape[0] == "text")
    assert [said(first), said(second), said("menu")] == [f"One{first}False3soft1", f"Hello{second}True3on1", "Menu a"]
    assert {(one.x, one.y, one.w, one.h) for one in session.areas} == {(30, 20, 700, 200), (30, 240, 700, 200), (400, 912, 300, 112)}
    await touch(100, 100)
    assert said(first).endswith("soft2") and session.here["id"] == "a"
    await touch(500, 1000)  # the menu
    assert session.here["id"] == "b" and said("menu") == "Menu b"
    session.turn_to("a", {})
    await session._draw()
    await touch(100, 300)
    assert session.here["id"] == "c"
    # a screen of another form: squares instead of exact places, and the menu at its edge
    session.turn_to("a", {})
    session.panel["device"].update(width=758, height=1300)
    await session._draw()
    boxes = sorted((one.y, one.x, one.h) for one in session.areas)
    assert boxes[0][1] < 20 and boxes[-1][0] + boxes[-1][2] == 1300


async def test_widgets_as_text(hass, coded, admin):
    """They come back from YAML as they were, belong to their pages and are drawn for the editor."""
    panel = coded[4]
    read = await admin("read", panel=panel["id"], text=WIDGETS)
    layout, lines, rows = read["layout"], read["lines"], WIDGETS.split("\n")
    assert rows[lines["widget:words"]["from"] - 1] == "  words:" and rows[lines["menu:"]["code"]].strip().startswith("{{ text(0, 912")
    text = (await admin("text", panel=panel["id"], layout=layout, name="W"))["text"]
    again = (await admin("read", panel=panel["id"], text=text))["layout"]
    assert again["code"] == layout["code"] and [[card["options"] for card in tab["cards"]] for tab in again["tabs"]] == [[card["options"] for card in tab["cards"]] for tab in layout["tabs"]]
    assert "- widget: words" in text and "exact: [30, 20, 700, 200]" in text
    drawn = await admin("draw", panel=panel["id"], layout=layout, tab=0)
    assert set(drawn) == {"bar", *(card["id"] for card in layout["tabs"][0]["cards"])}
    assert texts.owners({**layout, "tabs": [*layout["tabs"][:2], {**layout["tabs"][2], "hidden": True}]}) == {"c": "a"}, "a page chosen in a field"


@pytest.mark.parametrize(("old", "new", "say"), [
    ("widget: words, at: [0, 0, 6", "widget: other, at: [0, 0, 6", "other"),
    ("says: One", "sais: One", "sais"),
    ("how: soft", "how: hard", "hard"),
    ("type: switch", "type: lever", "lever"),
    ("frame(says", "frame(says |", "ine 1 of the widget “Words”"),
    ("'Menu ' ~ page)", "'Menu ' ~ )", "ine 1 of the menu"),
])  # fmt: skip
async def test_wrong_widgets(hass, coded, admin, old, new, say):
    """What is wrong in a widget is told in words."""
    assert old in WIDGETS
    answer = await admin("read", panel=coded[4]["id"], text=WIDGETS.replace(old, new))
    assert say in answer["error"], answer["error"]


async def test_only_what_is_used_is_compiled(hass, coded):
    """A card gets of the shared code only what it calls, with the names that needs, and the lines of mistakes stay right."""
    answers = coded[0].answers
    shared = "{% macro a() %}{{ b }}{% endmacro %}\n{% set b = c() %}\n{% macro c() %}x{% endmacro %}\n{% macro never() %}{{ 1 / 0 }}{% endmacro %}\n{% set lost = 1 / 0 %}\n{% set ns = namespace(v=1) %}{% set ns.v = 2 %}{% if true %}{% set always = 3 %}{% endif %}"
    shared = shared.replace("{% set b = c() %}\n{% macro c() %}x{% endmacro %}", "{% macro c() %}x{% endmacro %}\n{% set b = c() %}")
    made = answers.template(shared, "{{ a() }}{{ ns.v }}{{ always }}")
    assert made.async_render(parse_result=False, strict=True) == "x23" and answers.template(shared, "{{ a() }}{{ ns.v }}{{ always }}") is made
