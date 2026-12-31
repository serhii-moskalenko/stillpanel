"""What the editor in the sidebar talks to. Administrators only."""

from __future__ import annotations

import base64
from collections.abc import Awaitable, Callable
from functools import wraps
from ipaddress import IPv4Address
from math import hypot
from pathlib import Path
import secrets
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.network import NoURLAvailableError, get_url

from . import draw, sample
from .cards import ASK, View, draw_card, needs
from .code import CodeError, check, check_all
from .const import BUILD, READER_APP, VERSION
from .facts import Facts
from .http import package, running
from .hub import SIGNAL_CHANGED, Hub, HubError, hashed
from .icons import CHOICE, ICONS
from .model import BAR, GAP, GROUPS, KINDS, PAGES, TABS, LayoutError, Screen, bar_of, clean_layout, has_code, place_of, screen_for, shown
from .readers import MODELS, NO_TOUCH, find
from . import text as texts
from .page import State, cards_of, compose, in_time, names, present
from .trial import Trial

type Command = Callable[[HomeAssistant, Hub, websocket_api.ActiveConnection, dict[str, Any]], Awaitable[Any]]
COMMANDS: list[Any] = []


def command(name: str, fields: dict[Any, Any] | None = None) -> Callable[[Command], Command]:
    """Register a command that returns its answer; a HubError becomes the message in the editor."""

    def wrap(work: Command) -> Command:
        @websocket_api.websocket_command({vol.Required("type"): f"stillpanel/{name}", **(fields or {})})
        @websocket_api.require_admin
        @websocket_api.async_response
        @wraps(work)
        async def handle(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
            if (hub := running(hass)) is None:
                connection.send_error(msg["id"], "not_running", "Stillpanel is not running.")
                return
            try:
                connection.send_result(msg["id"], await work(hass, hub, connection, msg))
            except (HubError, LayoutError) as err:
                connection.send_error(msg["id"], "not_possible", str(err))

        COMMANDS.append(handle)
        return work

    return wrap


def picture(image: Any) -> str:
    """Return a picture as the browser shows it."""
    return "data:image/png;base64," + base64.b64encode(draw.png(image)).decode()


def _grids(device: dict[str, Any]) -> dict[str, Any]:
    """The squares of a device for every position and bar, so that the editor need not know the rules."""
    out = {}
    for position in ("up", "side"):
        screen = screen_for(device, position)
        width, height = screen.size
        out[position] = {"width": width, "height": height, "columns": screen.grid[0], "rows": screen.grid[1], "areas": {str(bar).lower(): screen.area(bar) for bar in (None, "bottom", "top")}}
    return out


def describe(hub: Hub, panel_id: str) -> dict[str, Any]:
    """Return a reader as the editor sees it, without its keys."""
    panel, session = hub.panels[panel_id], hub.sessions[panel_id]
    device = panel["device"]
    return {
        "id": panel_id,
        "name": panel["name"],
        "device": {**device, "inches": round((device["width"] ** 2 + device["height"] ** 2) ** 0.5 / device["dpi"], 1)},
        "model": found.public() if (found := find(device["model"])) else None,
        "boards": [{"id": key, **board} for key, board in panel["boards"].items()],
        "shown": panel["shown"],
        "settings": panel["settings"],
        "has_pin": "pin" in panel,
        "other_size": panel.get("other_size"),
        "online": session.online,
        "known": bool(session.seen),
        "battery": session.battery,
        "charging": session.charging,
        "grids": _grids(device),
    }


@command("get")
async def get(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return all readers and what a page can be made of."""
    return {
        "version": VERSION,
        "build": BUILD,
        "reader_app": READER_APP,
        "panels": [describe(hub, panel_id) for panel_id in hub.panels],
        "models": [model.public() for model in MODELS.values()],
        "no_touch": NO_TOUCH,
        "kinds": {key: {**kind.public(), "ask": ASK.get(key, "Choose a device")} for key, kind in KINDS.items() if key != "slot"},
        "groups": GROUPS,
        "tabs": TABS,
        "pages": PAGES,
        "bar": BAR,
        "gap": GAP,
        "icons": ICONS,
        "choice": CHOICE,
        "address": address(hass),
    }


@websocket_api.websocket_command({vol.Required("type"): "stillpanel/watch"})
@websocket_api.require_admin
@callback
def watch(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Tell an open editor when a reader changes, comes or goes."""

    @callback
    def tell(panel_id: str | None) -> None:
        if hub := running(hass):
            news = {"panels": [describe(hub, one) for one in hub.panels]}
            connection.send_message(websocket_api.event_message(msg["id"], news))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_CHANGED, tell)
    connection.send_result(msg["id"])
    tell(None)


COMMANDS.append(watch)


@command("version")
async def version(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return what runs: an open editor asks, because an update does not reload its page."""
    return {"version": VERSION, "build": BUILD}


@command("entities")
async def entities(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return the devices and rooms to choose from."""
    rooms = hub.home.rooms()
    names = {one.id: one for room in rooms.values() for entity in room.lights if (one := hub.home.thing(entity))}
    return {
        "entities": hub.home.entities(),
        "rooms": sorted(({"id": room.id, "name": room.name, "lights": [names[one].name for one in room.lights if one in names]} for room in rooms.values()), key=lambda room: (not room["lights"], room["name"].casefold())),
    }


@command("samples")
async def samples(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return a small picture of every kind of card, and the templates of whole pages."""
    sizes = {"clock": (40, 16), "date": (24, 22), "agenda": (54, 22), "weather": (46, 16), "list": (54, 34), "graph": (54, 26), "section": (54, 18), "media": (54, 21), "room": (62, 18), "light": (54, 21), "climate": (54, 16), "cover": (54, 21), "vacuum": (54, 21), "sensor": (38, 18), "action": (36, 16), "line": (46, 8), "page": (30, 24), "back": (54, 14), "bars": (54, 34), "log": (54, 34), "screen": (74, 62)}

    def work() -> dict[str, Any]:
        out, facts = {}, sample.facts()
        with draw.LOCK:
            for kind in KINDS:
                if kind == "slot":
                    continue
                width, height = sizes.get(kind, (46, 14))
                canvas = draw.Canvas(width, height, 6)
                draw_card(canvas, sample.card(kind), facts, View(), 6.5)
                if kind == "code":
                    canvas.box(0.8, 0.8, width - 1.6, height - 1.6, 2, line=0.2, edge=draw.GREY)
                    canvas.icon("code", 3, (height - 7) / 2, 7)
                    canvas.text(12, 0, width - 14, height, "Your own", 4, bold=True)
                out[kind] = picture(canvas.picture())
            screen = Screen(758, 1024, 212)
            shown = [{**one, "image": picture(compose(sample.filled(one["tabs"]), screen, facts, State()).picture().reduce(3))} for one in sample.TEMPLATES]
        return {"kinds": out, "templates": shown}

    return await hass.async_add_executor_job(work)


@command("text", {vol.Required("panel"): str, vol.Required("layout"): dict, vol.Optional("name", default=""): str, vol.Optional("more"): dict})
async def as_text(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return a layout as YAML, for the code of the editor and for a file."""
    layout = clean_layout(msg["layout"], hub.panel(msg["panel"])["device"], set(CHOICE))

    def work() -> dict[str, Any]:
        text = texts.write(layout, msg["name"], msg.get("more"))
        return {"text": text, "code": has_code(layout), "lines": texts.lines(text)}

    return await hass.async_add_executor_job(work)


@command("read", {vol.Required("panel"): str, vol.Required("text"): str, vol.Optional("loose", default=False): bool})
async def from_text(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return the layout of a YAML or JSON text, or what is wrong in it. loose: it is a file for a screen of any size, so only what is in it is looked at."""
    if msg["loose"]:
        try:
            layout, more = await hass.async_add_executor_job(texts.read, msg["text"], True)
        except LayoutError:
            raise
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise LayoutError("This is no dashboard of Stillpanel.") from err
        return {"layout": layout, "more": more}
    lines = await hass.async_add_executor_job(texts.lines, msg["text"])
    try:
        layout, more = await hass.async_add_executor_job(texts.read, msg["text"])
        layout = clean_layout(layout, hub.panel(msg["panel"])["device"], set(CHOICE))
        await check_all(hass, layout)
    except LayoutError as err:
        return {"error": str(err), "page": getattr(err, "page", ""), "lines": lines}
    except (AttributeError, KeyError, TypeError, ValueError) as err:
        return {"error": f"Something here has another form than it should: {str(err)[:200]}", "page": "", "lines": lines}
    return {"layout": layout, "more": more, "lines": lines}


@command("guide")
async def guide(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return how code is written, for people and for an AI."""
    text = await hass.async_add_executor_job((Path(__file__).parent / "guide.md").read_text, "utf-8")
    return {"text": text.replace("\nICONS\n", "\n" + ", ".join(CHOICE) + "\n").replace("\nMORE\n", "\n" + ", ".join(one for one in ICONS if one not in CHOICE) + "\n")}


@command("draw", {vol.Required("panel"): str, vol.Required("layout"): dict, vol.Required("tab"): int, vol.Optional("whole", default=False): bool})
async def draw_cards(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return a picture of every card of a tab that is being edited, or of the whole page. A card without a device shows the made-up home: only here, never on a reader."""
    panel = hub.panel(msg["panel"])
    layout = clean_layout(msg["layout"], panel["device"], set(CHOICE))
    screen = screen_for(panel["device"], layout["position"])
    cards = cards_of(layout, max(0, msg["tab"]))
    facts = await hub.home.facts(cards)
    facts.light = panel["settings"]["light"]
    in_time(layout, facts)
    here = layout["tabs"][min(max(0, msg["tab"]), len(layout["tabs"]) - 1)]
    view = View(back=bool(here.get("hidden")), title=here["name"], names=names(layout))
    _, _, wide, high = screen.area(bar_of(layout))

    here_code = any(card["kind"] == "code" for card in cards) or "code" in here
    looker = Trial(hub, layout, "ask")
    looker.state = opened(layout, layout["tabs"].index(here))
    if not here.get("window"):
        looker.state.view = view
    looker.facts = facts
    if here_code:
        check(hass, layout)
        await looker.shine(panel["settings"]["light"])
        await looker.hide(set(panel.get("off", ())))
        await looker.run_code(screen, 3)

    def work() -> dict[str, str]:
        out = {}
        with draw.LOCK:
            if here_code or msg["whole"]:
                whole = compose(layout, screen, facts, looker.state).picture()
                if "code" in here or msg["whole"]:
                    out["page"] = picture(whole)
                if error := next((sheet.error for sheet in looker.state.sheets.values() if sheet.error), ""):
                    out["!"] = error
                for card in cards:
                    if card["kind"] == "code":
                        x, y, w, h = place_of(card, layout, screen)
                        out[card["id"]] = picture(whole.crop([round(n * screen.scale) for n in (x, y, x + w, y + h)]))
                if "menu" in looker.state.sheets:
                    high_ = round((BAR + 1) * screen.scale)
                    out["bar"] = picture(whole.crop((0, 0, whole.width, high_) if bar_of(layout) == "top" else (0, whole.height - high_, whole.width, whole.height)))
            made_up, lamps = sample.facts(), 0
            in_time(layout, made_up)
            for card in cards:
                if card["kind"] == "code" or msg["whole"]:
                    continue
                canvas = draw.Canvas(card["w"] * wide, card["h"] * high, screen.scale)
                bare = bool(needs(card))
                draw_card(canvas, sample.stand_in(card, lamps) if bare else card, made_up if bare else facts, view, high)
                lamps += card["kind"] == "light"
                out[card["id"]] = picture(canvas.picture())
        return out

    return await hass.async_add_executor_job(work)


def opened(layout: dict[str, Any], tab: int) -> State:
    """Return how a reader stands when it shows a page; a window lies over the page that opens it."""
    here = layout["tabs"][tab]
    if not here.get("window"):
        return State().forward(tab) if here.get("hidden") else State(tab)
    below = next((i for i, one in enumerate(layout["tabs"]) if here["id"] in texts.windows(layout, one)), 0)
    state = State() if layout["tabs"][below].get("window") else opened(layout, below)
    state.window = {"kind": "code", "page": here["id"], "vars": {}}
    return state


async def _whole(hass: HomeAssistant, layout: dict[str, Any], device: dict[str, Any], facts: Facts, state: State) -> tuple[str, list[draw.Area]]:
    screen = screen_for(device, layout["position"])

    def work() -> tuple[str, list[draw.Area]]:
        with draw.LOCK:
            canvas = compose(layout, screen, facts, state)
        return picture(canvas.picture()), canvas.areas

    return await hass.async_add_executor_job(work)


@command("preview", {vol.Required("panel"): str})
async def preview(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return what a reader shows now."""
    panel, session = hub.panel(msg["panel"]), hub.sessions[msg["panel"]]
    layout, state = shown(panel), session.state
    facts = await hub.home.facts(session.cards(), state.window, None, state.view)
    facts.off, facts.light = session.hidden, session.light
    await session.run_code(screen_for(panel["device"], layout["position"]), None)
    image, _ = await _whole(hass, layout, panel["device"], facts, state)
    return {"image": image}


@command("try", {vol.Required("panel"): str, vol.Optional("layout"): dict, vol.Optional("tab"): int, vol.Optional("touch"): str})
async def try_it(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Let a page be tried without switching anything. A layout begins a new trial."""
    panel = hub.panel(msg["panel"])
    trials: dict[int, tuple[Trial, list[draw.Area]]] = hub.trials
    if "layout" in msg:
        trial = Trial(hub, clean_layout(msg["layout"], panel["device"], set(CHOICE)), panel["settings"]["guard"])
        check(hass, trial.layout)
        await trial.shine(panel["settings"]["light"])
        await trial.hide(set(panel.get("off", ())))
        tab = min(max(0, msg.get("tab", 0)), len(trial.layout["tabs"]) - 1)
        trial.state = opened(trial.layout, tab)
        if id(connection) not in trials:
            connection.subscriptions[f"stillpanel-trial-{id(connection)}"] = lambda: trials.pop(id(connection), None)
    elif found := trials.get(id(connection)):
        trial = found[0]
        area = next((area for area in found[1] if area.id == msg.get("touch")), None)
        if area:
            try:
                await trial.tap(area.action)
            except CodeError as err:
                trial.say(str(err))
    else:
        raise HubError("The trial is over. Start it again.")
    state = trial.state
    if state.area:
        state.made = hub.home.made(state.area, screen_for(panel["device"], trial.layout["position"]).grid, state.view)
    trial.use(await hub.home.facts(present(trial.layout, state), state.window, None, state.view))
    await trial.run_code(screen_for(panel["device"], trial.layout["position"]), None)
    image, areas = await _whole(hass, trial.layout, panel["device"], trial.facts, trial.state)
    trials[id(connection)] = (trial, areas)
    window, errors = trial.state.window, [sheet.error for sheet in trial.state.sheets.values() if sheet.error]
    return {"image": image, "tab": trial.state.tab, "window": window["page"] if window and window["kind"] == "code" else "", "error": errors[0] if errors else "", "areas": [[a.id, a.x, a.y, a.w, a.h, a.r, int(a.press)] for a in areas]}


@command("save", {vol.Required("panel"): str, vol.Optional("board"): str, vol.Required("layout"): dict, vol.Required("rev"): int})
async def save(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Save the layout of a dashboard, by itself of the one on the screen."""
    await hub.save_layout(msg["panel"], msg.get("board"), msg["layout"], msg["rev"])
    return describe(hub, msg["panel"])


@command("board", {vol.Required("panel"): str, vol.Required("do"): vol.In(("add", "name", "show", "remove")), vol.Optional("board", default=""): str, vol.Optional("name", default=""): str})
async def board(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Add, rename, show or delete a dashboard of a reader."""
    panel_id, board_id = msg["panel"], msg["board"]
    if msg["do"] == "add":
        board_id = await hub.add_board(panel_id, msg["name"])
    elif msg["do"] == "name":
        await hub.name_board(panel_id, board_id, msg["name"])
    elif msg["do"] == "show":
        await hub.show_board(panel_id, board_id)
    else:
        await hub.remove_board(panel_id, board_id)
    return {"panel": describe(hub, panel_id), "board": board_id}


@command("room", {vol.Required("panel"): str, vol.Required("area"): str, vol.Optional("position", default="up"): str})
async def room(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return the page that Stillpanel makes of a room, for an own page that begins with it."""
    grid = screen_for(hub.panel(msg["panel"])["device"], msg["position"]).grid
    return {"pages": hub.home.room_page(msg["area"], grid)}


@command("change", {vol.Required("panel"): str, vol.Required("changes"): dict})
async def change(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Change the name or a setting of a reader."""
    await hub.change(msg["panel"], msg["changes"])
    return describe(hub, msg["panel"])


@command("remove", {vol.Required("panel"): str})
async def remove(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Forget a reader."""
    hub.panel(msg["panel"])
    await hub.remove(msg["panel"])


@command("refresh", {vol.Required("panel"): str})
async def refresh(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Clear the screen of a reader and draw it again."""
    hub.panel(msg["panel"])
    hub.sessions[msg["panel"]].poke(clear=True)


SIDE = vol.All(int, vol.Range(240, 4000))
SCREEN = vol.Schema({vol.Required("width"): SIDE, vol.Required("height"): SIDE, vol.Required("inches"): vol.All(vol.Coerce(float), vol.Range(3, 40))})
"""What somebody types about a reader that is not in the list."""


@command("package", {vol.Required("host"): str, vol.Optional("name", default=""): str, vol.Optional("model"): vol.In(MODELS), vol.Optional("screen"): SCREEN, vol.Optional("panel"): str})
async def make_package(hass: HomeAssistant, hub: Hub, connection: Any, msg: dict[str, Any]) -> Any:
    """Return the ZIP for a new PocketBook, or a new one for a reader that is there. It holds the only copy of the key."""
    if hass.config.api and hass.config.api.use_ssl:
        raise HubError("Home Assistant answers only over https here. The app for PocketBook cannot speak it yet.")
    try:
        host = str(IPv4Address(msg["host"].strip()))
    except ValueError as err:
        raise HubError("The address must be a number such as 192.168.1.10.") from err
    key = secrets.token_hex(32)
    if panel_id := msg.get("panel"):
        hub.panel(panel_id)
        await hub.new_key(panel_id, hashed(key))
    else:
        if model := MODELS.get(msg.get("model", "")):
            title, width, height, dpi = model.title, model.width, model.height, float(model.dpi)
        elif screen := msg.get("screen"):
            title, width, height = "PocketBook", screen["width"], screen["height"]
            dpi = round(hypot(width, height) / screen["inches"], 1)
            if not 60 <= dpi <= 600 or width * height > 6_000_000:
                raise HubError("These numbers do not make a screen. Look at them again.")
        else:
            raise HubError("Choose your reader first.")
        panel_id = await hub.add(msg["name"], {"kind": "pocketbook", "model": title, "app": "", "width": width, "height": height, "dpi": dpi}, hashed(key))
    data = await hass.async_add_executor_job(package, host, address(hass)["port"], panel_id, key)
    return {"panel": describe(hub, panel_id), "zip": base64.b64encode(data).decode()}


def address(hass: HomeAssistant) -> dict[str, Any]:
    """Return how a reader in this home reaches Home Assistant."""
    port = hass.config.api.port if hass.config.api else 8123
    try:
        url = get_url(hass, allow_external=False, allow_cloud=False, prefer_external=False)
    except NoURLAvailableError:
        url = f"http://homeassistant.local:{port}"
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme == "http":  # a container may answer on another port than the one inside it
        port = parts.port or 80
    try:
        numeric = str(IPv4Address(host))
    except ValueError:
        numeric = hass.config.api.local_ip if hass.config.api else ""
    return {"host": numeric, "port": port}


@callback
def register(hass: HomeAssistant) -> None:
    """Make the commands known."""
    for one in COMMANDS:
        websocket_api.async_register_command(hass, one)
