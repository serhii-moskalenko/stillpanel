"""All readers of the home: what is saved about them, pairing, and their sessions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
import hashlib
import hmac
import secrets
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, EVENT_STATE_CHANGED
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from . import light
from .code import Answers, check_all
from .const import DOMAIN, TITLE
from .home import Home
from .icons import CHOICE
from .model import BOARDS, LayoutError, clean_layout, new_board
from .session import Session

SIGNAL_NEW = f"{DOMAIN}_new"
SIGNAL_CHANGED = f"{DOMAIN}_changed"
CODE_S = 600
"""How long a code on a reader is good."""
CODES = 12
CODES_EACH = 4
"""How many readers can wait for their code at the same time."""

USUAL: dict[str, Any] = {"home_after": 2, "clear_tabs": True, "clear_every": 60, "guard": "ask"}
CHOICES = {"home_after": (0, 1, 2, 5, 10), "clear_every": (0, 30, 60, 180), "clear_tabs": (True, False), "guard": ("ask", "pin", "off")}
KINDS = ("browser", "pocketbook")
KNOWN_DPI = {(600, 800): 167, (758, 1024): 212, (1072, 1448): 300, (1236, 1648): 300, (1264, 1680): 300, (1404, 1872): 300, (1200, 1600): 200, (825, 1200): 150}
"""Pixels in an inch of the screens of PocketBook."""


class HubError(ValueError):
    """Something that cannot be done; the text is for the person at the editor."""


def hashed(key: str) -> str:
    """Return what is saved of a key. Keys are long and random, one round is enough."""
    return hashlib.sha256(key.encode()).hexdigest()


def _device(registry: dr.DeviceRegistry, entry_id: str, panel_id: str) -> dr.DeviceEntry | None:
    return next((device for device in dr.async_entries_for_config_entry(registry, entry_id) if (DOMAIN, panel_id) in device.identifiers), None)


def clean_device(raw: dict[str, Any], former: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return what a reader says about itself, within limits."""

    def number(key: str, low: float, high: float, usual: float) -> float:
        value = raw.get(key, (former or {}).get(key, usual))
        return min(high, max(low, value)) if type(value) in (int, float) else usual

    def words(key: str, most: int) -> str:
        return "".join(c for c in str(raw.get(key) or (former or {}).get(key) or "") if c.isprintable())[:most]

    device = {
        "kind": raw.get("kind") if raw.get("kind") in KINDS else (former or {}).get("kind", "browser"),
        "model": words("model", 60) or "E-ink reader",
        "app": words("app", 20),
        "width": int(number("width", 240, 4000, 758)),
        "height": int(number("height", 240, 4000, 1024)),
        "dpi": round(float(number("dpi", 60, 600, 212)), 1),
    }
    if device["width"] * device["height"] > 6_000_000:
        raise HubError("This screen is too large.")
    return device


@dataclass
class Waiting:
    """A reader that shows a code."""

    key: str
    code: str
    device: dict[str, Any]
    until: float
    address: str = ""


@dataclass
class Hub:
    """Everything of this integration while it runs."""

    hass: HomeAssistant
    entry: ConfigEntry
    panels: dict[str, dict[str, Any]] = field(default_factory=dict)
    sessions: dict[str, Session] = field(default_factory=dict)
    waiting: dict[str, Waiting] = field(default_factory=dict)
    trials: dict[int, Any] = field(default_factory=dict)
    """“Try it” of the open editors, by connection."""

    def __post_init__(self) -> None:
        """Prepare the store."""
        self.home = Home(self.hass)
        self.store: Store[dict[str, Any]] = Store(self.hass, 1, DOMAIN, private=True, atomic_writes=True)
        self._was_online: dict[str, bool] = {}
        self.answers = Answers(self.hass, self._answered)

    async def start(self) -> None:
        """Read what is saved and listen to the home."""
        saved = await self.store.async_load() or {"panels": {}}
        for panel_id, panel in saved["panels"].items():
            if "boards" not in panel:  # saved before a reader could have several
                panel["boards"], panel["shown"] = {"main": new_board("Main", panel.pop("layout"), panel.pop("rev"))}, "main"
            panel["settings"] = {**USUAL, **panel.get("settings", {}), "light": light.clean(panel.get("settings", {}).get("light"))}
            self._open(panel_id, panel)
        self.entry.async_on_unload(self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self.stop))
        self.entry.async_on_unload(self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._state_changed))
        self.entry.async_on_unload(async_track_time_interval(self.hass, self._look_around, timedelta(seconds=20)))

    @callback
    def _state_changed(self, event: Any) -> None:
        for session in self.sessions.values():
            session.state_changed(event)

    @callback
    def _answered(self, key: str) -> None:
        for session in self.sessions.values():
            session.answered(key)

    @callback
    def _look_around(self, _now: Any) -> None:
        """Notice readers that came or went, and forget old codes."""
        for panel_id, session in self.sessions.items():
            if self._was_online.get(panel_id) != session.online:
                self._was_online[panel_id] = session.online
                self.tell(panel_id)
        old = [key for key, one in self.waiting.items() if one.until < time.monotonic()]
        for key in old:
            del self.waiting[key]
        if old:
            self.tell(None)

    @callback
    def tell(self, panel_id: str | None) -> None:
        """Tell entities and open editors that something changed."""
        async_dispatcher_send(self.hass, SIGNAL_CHANGED, panel_id)

    async def save(self) -> None:
        """Write everything down."""
        await self.store.async_save({"panels": self.panels})

    # ---- readers

    def _open(self, panel_id: str, panel: dict[str, Any]) -> None:
        self.panels[panel_id] = panel
        self.sessions[panel_id] = Session(self, panel_id, panel)
        dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id, identifiers={(DOMAIN, panel_id)}, name=panel["name"], manufacturer=TITLE, model=panel["device"]["model"], sw_version=panel["device"]["app"] or None, configuration_url=f"homeassistant://{DOMAIN}"
        )

    async def add(self, name: str, device: dict[str, Any], key_hash: str) -> str:
        """Save a new reader. Returns its id."""
        panel_id = secrets.token_hex(4)
        self._open(panel_id, {"name": " ".join(name.split())[:40] or "E-ink panel", "key": key_hash, "device": device, "boards": {"main": new_board("Main")}, "shown": "main", "settings": {**USUAL, "clear_tabs": device["kind"] != "browser", "light": light.clean(None)}})
        await self.save()
        async_dispatcher_send(self.hass, SIGNAL_NEW, panel_id)
        self.tell(panel_id)
        return panel_id

    async def remove(self, panel_id: str, *, device_too: bool = True) -> None:
        """Forget a reader. Its key is of no use from now on."""
        if self.panels.pop(panel_id, None) is None:
            return
        session = self.sessions.pop(panel_id)
        session.turn += 1
        session.state.window = None
        session.changed.set()
        self._was_online.pop(panel_id, None)
        await self.save()
        registry = dr.async_get(self.hass)
        if device_too and (device := _device(registry, self.entry.entry_id, panel_id)):
            registry.async_remove_device(device.id)
        self.tell(None)

    def panel(self, panel_id: str) -> dict[str, Any]:
        """Return a saved reader."""
        if (panel := self.panels.get(panel_id)) is None:
            raise HubError("This reader was removed.")
        return panel

    def allowed(self, panel_id: str, key: str) -> Session | None:
        """Return the session of a reader when its key is right."""
        panel = self.panels.get(panel_id)
        if panel and hmac.compare_digest(panel["key"], hashed(key)):
            return self.sessions[panel_id]
        return None

    async def heard(self, session: Session, raw: dict[str, Any], panel_id: str) -> None:
        """Take over what a reader says about itself with every question."""
        battery = raw.get("battery")
        battery = min(100, max(0, battery)) if type(battery) is int else None
        charging = raw.get("charging") is True
        news = (battery, charging) != (session.battery, session.charging) or not self._was_online.get(panel_id)
        session.battery, session.charging = battery, charging
        app, panel = "".join(c for c in str(raw.get("app") or "") if c.isprintable())[:20], session.panel
        if app and app != panel["device"]["app"]:
            panel["device"]["app"] = app
            registry = dr.async_get(self.hass)
            if device := _device(registry, self.entry.entry_id, panel_id):
                registry.async_update_device(device.id, sw_version=app)
            await self.save()
            news = True
        seen = clean_device({**raw, "kind": panel["device"]["kind"]}, panel["device"])
        other = [seen["width"], seen["height"], seen["dpi"]] if (seen["width"], seen["height"]) != (panel["device"]["width"], panel["device"]["height"]) else None
        if other and panel["device"]["kind"] == "pocketbook" and not any(board["rev"] for board in panel["boards"].values()):
            panel["device"].update(width=other[0], height=other[1], dpi=KNOWN_DPI.get((min(other[:2]), max(other[:2])), other[2]))
            other = None
            await self.save()
            news = True
        model = "".join(c for c in str(raw.get("model") or "") if c.isprintable())[:60]
        if model and panel["device"]["model"] == "PocketBook" != model:
            panel["device"]["model"] = f"PocketBook {model.removeprefix('PocketBook').strip()}"
            await self.save()
            news = True
        if other != panel.get("other_size"):
            panel["other_size"] = other
            news = True
        if news:
            self._was_online[panel_id] = True
            session.seen = time.monotonic()
            self.tell(panel_id)

    def _board(self, panel_id: str, board_id: str) -> dict[str, Any]:
        if (board := self.panel(panel_id)["boards"].get(board_id)) is None:
            raise HubError("This dashboard was deleted.")
        return board

    async def save_layout(self, panel_id: str, board_id: str | None, raw: Any, rev: int) -> None:
        """Check and save the layout of a dashboard; the reader shows it at once if it is the one on the screen."""
        panel = self.panel(panel_id)
        board_id = board_id or panel["shown"]
        board = self._board(panel_id, board_id)
        if rev != board["rev"]:
            raise HubError("This page was changed somewhere else meanwhile. Reload the editor to see it.")
        try:
            layout = clean_layout(raw, panel["device"], set(CHOICE))
            await check_all(self.hass, layout)
        except LayoutError as err:
            raise HubError(str(err)) from err
        if rev != board["rev"]:
            raise HubError("This page was changed somewhere else meanwhile. Reload the editor to see it.")
        board["layout"] = layout
        board["rev"] += 1
        await self.save()
        if board_id == panel["shown"]:
            self.sessions[panel_id].poke(clear=True)
        self.tell(panel_id)

    # ---- the dashboards of a reader

    def _free_name(self, panel_id: str, raw: str, own: str = "") -> str:
        """Return a name that no other dashboard of the reader has: automations know it by its name."""
        name = " ".join(raw.split())[:30] or "Dashboard"
        used = {board["name"].casefold() for key, board in self.panel(panel_id)["boards"].items() if key != own}
        free, n = name, 2
        while free.casefold() in used:
            free, n = f"{name} {n}", n + 1
        return free

    async def add_board(self, panel_id: str, name: str) -> str:
        """Add an empty dashboard. Returns its id."""
        boards = self.panel(panel_id)["boards"]
        if len(boards) >= BOARDS:
            raise HubError(f"A reader keeps {BOARDS} dashboards at most. Delete one first.")
        board_id = secrets.token_hex(4)
        boards[board_id] = new_board(self._free_name(panel_id, name))
        await self.save()
        self.tell(panel_id)
        return board_id

    async def name_board(self, panel_id: str, board_id: str, name: str) -> None:
        """Give a dashboard another name."""
        self._board(panel_id, board_id)["name"] = self._free_name(panel_id, name, board_id)
        await self.save()
        self.tell(panel_id)

    async def show_board(self, panel_id: str, board_id: str) -> None:
        """Show another dashboard on the reader, from its first tab."""
        self._board(panel_id, board_id)
        panel = self.panel(panel_id)
        if panel["shown"] == board_id:
            return
        panel["shown"] = board_id
        self.sessions[panel_id].poke(clear=panel["settings"]["clear_tabs"])
        self.tell(panel_id)
        await self.save()

    async def remove_board(self, panel_id: str, board_id: str) -> None:
        """Delete a dashboard. A reader always keeps one."""
        self._board(panel_id, board_id)
        panel = self.panel(panel_id)
        if len(panel["boards"]) == 1:
            raise HubError("A reader needs one dashboard.")
        del panel["boards"][board_id]
        if panel["shown"] == board_id:
            panel["shown"] = next(iter(panel["boards"]))
            self.sessions[panel_id].poke(clear=True)
        await self.save()
        self.tell(panel_id)

    async def change(self, panel_id: str, raw: dict[str, Any]) -> None:
        """Change the name, the settings, the PIN or the size of a reader."""
        panel = self.panel(panel_id)
        settings = panel["settings"]
        if "pin" in raw:
            pin = str(raw["pin"])
            if not (pin.isascii() and pin.isdigit() and 4 <= len(pin) <= 12):
                raise HubError("A PIN has 4 to 12 digits.")
            salt = secrets.token_hex(16)
            panel["pin"] = {"salt": salt, "hash": await self.hass.async_add_executor_job(_slow_hash, pin, salt)}
            self.sessions[panel_id].wrong, self.sessions[panel_id].wait_until = 0, 0.0
        for key, allowed in CHOICES.items():
            if raw.get(key) in allowed and type(raw.get(key)) is type(allowed[0]):
                if key == "guard" and raw[key] == "pin" and "pin" not in panel:
                    raise HubError("Set a PIN first.")
                settings[key] = raw[key]
        if "light" in raw:
            settings["light"] = light.clean({**settings["light"], **raw["light"]})
        if raw.get("name") and (name := " ".join(str(raw["name"]).split())[:40]):
            panel["name"] = name
            registry = dr.async_get(self.hass)
            if device := _device(registry, self.entry.entry_id, panel_id):
                registry.async_update_device(device.id, name=name)
        if raw.get("use_size") and (other := panel.get("other_size")):
            panel["device"].update(width=other[0], height=other[1], dpi=other[2])
            panel["other_size"] = None
        if type(raw.get("inches")) in (int, float) and 3 <= raw["inches"] <= 40:
            device = panel["device"]
            device["dpi"] = round((device["width"] ** 2 + device["height"] ** 2) ** 0.5 / raw["inches"], 1)
        self.sessions[panel_id].state.window = None  # an open question belongs to the former rules
        await self.save()
        self.sessions[panel_id].poke(clear="use_size" in raw or "inches" in raw)
        self.tell(panel_id)

    async def new_key(self, panel_id: str, key_hash: str) -> None:
        """Give a reader another key; the former one is of no use from now on."""
        self.panel(panel_id)["key"] = key_hash
        self.sessions[panel_id].turn += 1
        self.sessions[panel_id].state.window = None
        self.sessions[panel_id].changed.set()
        await self.save()

    async def pin_is(self, panel: dict[str, Any], typed: str) -> bool:
        """Compare a typed PIN with the saved one."""
        if not (saved := panel.get("pin")):
            return False
        return hmac.compare_digest(saved["hash"], await self.hass.async_add_executor_job(_slow_hash, typed, saved["salt"]))

    # ---- pairing with a code

    def hello(self, raw: dict[str, Any], address: str = "") -> dict[str, Any]:
        """Answer a reader without a home: its code, or its number once somebody typed the code."""
        key, new = raw.get("key"), {}
        if key is None:  # an old browser has no good random numbers of its own
            key = secrets.token_hex(32)
            new = {"key": key}
        if not isinstance(key, str) or not 32 <= len(key) <= 100 or not key.isascii() or not key.isalnum():
            raise HubError("bad key")
        mine = hashed(key)
        for panel_id, panel in self.panels.items():
            if hmac.compare_digest(panel["key"], mine):
                return {"panel": panel_id}
        now = time.monotonic()
        one = self.waiting.get(mine)
        if one is None or one.until < now:
            alive = {k: w for k, w in self.waiting.items() if w.until >= now and k != mine}
            own = sorted((w for w in alive.values() if w.address == address), key=lambda w: w.until)
            if len(own) >= CODES_EACH:  # one device must not take all the places
                del alive[own[0].key]
            if len(alive) >= CODES:
                raise HubError("busy")
            used = {w.code for w in alive.values()}
            while (code := f"{secrets.randbelow(1_000_000):06d}") in used:
                pass
            one = Waiting(mine, code, clean_device(raw), now + CODE_S, address)
            self.waiting = {**alive, mine: one}
            self.tell(None)
        return {"code": one.code, **new}

    async def pair(self, code: str, name: str) -> str:
        """Connect the reader that shows this code. Returns its id."""
        code = "".join(c for c in code if c.isdigit())
        now = time.monotonic()
        for mine, one in list(self.waiting.items()):
            if one.until >= now and hmac.compare_digest(one.code, code):
                del self.waiting[mine]
                return await self.add(name, one.device, mine)
        raise HubError("No reader shows this code. Look at it again: a code changes after ten minutes.")

    @callback
    def stop(self, _event: Any = None) -> None:
        """Let every waiting reader go."""
        for session in self.sessions.values():
            session.turn += 1
            session.changed.set()


def _slow_hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 200_000).hex()


type StillpanelEntry = ConfigEntry[Hub]
