"""One reader: draws its page, waits for something to change and sends only the changed parts."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import math
import secrets
import time
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from PIL import Image

from homeassistant.core import Context, Event, EventStateChangedData, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.script import Script
from homeassistant.util import dt as dt_util

from . import draw, light
from .code import Answers, CodeError, sequence
from .coded import follows
from .const import DOMAIN, SEEN_S, WAIT_S
from .model import can_turn, screen_for, shown
from .page import State, compose, message, present
from .viewer import Viewer

if TYPE_CHECKING:
    from .hub import Hub

_LOGGER = logging.getLogger(__name__)
WINDOW_S = 60
"""A forgotten window closes after this time, a keyboard after three times as long."""
CALL_S = 3
"""How long a tap waits for its device before the page is answered anyway."""
TOUCH_S = 1.5
"""How long the answer to a touch waits for a slow calendar, list or forecast."""
TRIES = 5
"""After so many wrong PINs a reader waits: a minute, then twice as long each time, a quarter of an hour at most."""


RUNNING: ContextVar[Session | None] = ContextVar("stillpanel_reader", default=None)
"""The reader whose program runs, so that stillpanel.show needs no reader in it."""


class Gone(Exception):
    """The reader was removed or got another key while its question was open."""


class Session(Viewer):
    """The page of one reader."""

    def __init__(self, hub: Hub, panel_id: str, panel: dict[str, Any]) -> None:
        """Begin with nothing drawn."""
        super().__init__(shown(panel))
        self.board = panel["shown"]
        self.hub, self.id, self.panel = hub, panel_id, panel
        self.seq = secrets.randbelow(1_000_000) + 1
        self.image: Image.Image | None = None
        self.areas: list[draw.Area] = []
        self.before: list[draw.Area] = []
        self.sent: dict[int, Image.Image] = {}
        self.fresh = True
        self.clear_from = 0
        self.cleared = 0.0
        self.touched = self.seen = 0.0
        self.battery: int | None = None
        self.charging = False
        self.watched: set[str] = set()
        self.domains: set[str] = set()
        self.keys: set[str] = set()
        self.shown_name: str | None = None
        self.changed = asyncio.Event()
        self.lock = asyncio.Lock()
        self.turn = 0
        self.view: tuple[Any, ...] = ()
        self.wrong = 0
        self.wait_until = 0.0

    # ---- what happens in the home

    @property
    def hass(self) -> HomeAssistant:  # type: ignore[override]
        """Return Home Assistant."""
        return self.hub.hass

    @property
    def answers(self) -> Answers:  # type: ignore[override]
        """Return the slow data of all pages with code."""
        return self.hub.answers

    @property
    def name(self) -> str:  # type: ignore[override]
        """Return the name of the reader."""
        return str(self.panel["name"])

    @property
    def online(self) -> bool:
        """Tell whether the reader asked for its page lately."""
        return time.monotonic() - self.seen < SEEN_S

    @property
    def guard(self) -> str:  # type: ignore[override]
        """Return how doors are opened from this reader."""
        return self.panel["settings"]["guard"]

    @property
    def light(self) -> dict[str, Any]:
        """Return the light settings; a browser has no light to set."""
        return self.panel["settings"]["light"] if self.panel["device"]["kind"] != "browser" else {}

    async def shine(self, changes: dict[str, Any]) -> None:
        """Change the light of this reader."""
        self.panel["settings"]["light"] = light.clean({**self.panel["settings"]["light"], **changes})
        self.hub.tell(self.id)
        await self.hub.save()

    @property
    def hidden(self) -> set[str]:
        """Return the calendars that this reader hides."""
        return set(self.panel.get("off", ()))

    async def hide(self, calendars: set[str]) -> None:
        """Keep which calendars this reader hides."""
        self.panel["off"] = sorted(calendars)
        await self.hub.save()

    def cards(self) -> list[dict[str, Any]]:
        """Return the cards on the screen; the page of a room is made anew, devices come and go."""
        if self.state.area:
            self.state.made = self.hub.home.made(self.state.area, screen_for(self.panel["device"], self.layout["position"]).grid, self.state.view)
        return present(self.layout, self.state)

    def state_changed(self, event: Event[EventStateChangedData]) -> None:
        """Wake up when an entity of the page changed."""
        entity = event.data["entity_id"]
        if entity in self.watched or "*" in self.domains or entity.split(".")[0] in self.domains:
            self.hub.home.forget(entity)
            if not entity.startswith("sensor."):  # a power meter changes every second; the page looks again within 21 s
                self.changed.set()

    def answered(self, key: str) -> None:
        """Wake up when slow data for a page with code came."""
        if key in self.keys:
            self.changed.set()

    def poke(self, *, clear: bool = False) -> None:
        """Draw again: the layout or a setting changed, or somebody asked for it."""
        former, self.layout = self.layout, shown(self.panel)
        if self.board != self.panel["shown"]:
            self.board, self.state = self.panel["shown"], State()
            self.begin()
        elif former is not self.layout:
            self.state = self.state.follow(former, self.layout)
        self.fresh = self.fresh or clear
        self.state.window = None
        self.changed.set()

    async def call(self, domain: str, service: str, entity: str, **data: Any) -> None:
        """Start a service and wait a moment for it, so that the answer already shows the new state."""
        task = self.hub.hass.async_create_task(self.hub.hass.services.async_call(domain, service, {"entity_id": entity, **data}, blocking=True), eager_start=True)
        done, _ = await asyncio.wait([task], timeout=CALL_S)
        if not done:
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
        elif error := task.exception():
            _LOGGER.warning("%s: %s.%s of %s failed: %s", self.panel["name"], domain, service, entity, error)
            self.state.window = {"kind": "note", "title": "This did not work", "text": str(error)[:160] or "Home Assistant could not do it."}
        self.hub.home.forget(entity)

    async def serve(self, one: dict[str, Any]) -> bool:
        """Call a service for a page with code, and wait a moment for what it should bring."""
        domain, service = one["service"].split(".", 1)
        called, until = one["called"], time.monotonic() + one["within"]
        task = self.hass.async_create_task(self.hass.services.async_call(domain, service, one["data"], blocking=True), eager_start=True)

        def ended(done: asyncio.Task[Any]) -> None:
            self.answers.forget(f"{domain}.")
            if not done.cancelled() and (error := done.exception()):
                _LOGGER.warning("%s: %s failed: %s", self.name, one["service"], error)
                self.say(f"{called or 'That'} did not work" if called or not isinstance(error, HomeAssistantError) else str(error) or "That did not work")
            self.changed.set()

        task.add_done_callback(ended)
        while (left := until - time.monotonic()) > 0 and not (task.done() and (task.cancelled() or task.exception() or follows(self.hass, one["expect"]))):
            await (asyncio.wait([task], timeout=left) if not task.done() else asyncio.sleep(min(left, 0.1)))
        await asyncio.sleep(0)
        if task.done() and (task.cancelled() or task.exception()):
            return False
        if one["expect"] and not follows(self.hass, one["expect"]):
            self.say(f"{called or 'It'} did not answer")
            return False
        return True

    async def run_program(self, name: str, values: dict[str, Any]) -> bool:
        """Run a program of the dashboard; one that takes long goes on behind the page."""

        async def work() -> None:
            RUNNING.set(self)
            script = Script(self.hass, await sequence(self.hass, name, self.programs[name]), f"{self.name}: {name}", DOMAIN, log_exceptions=False)
            try:
                await script.async_run({**values, "reader": self.id}, Context())
            finally:
                await script.async_unload()

        def ended(done: asyncio.Task[None]) -> None:
            if not done.cancelled() and (error := done.exception()):  # its text may hold what was typed
                _LOGGER.warning("%s: the program “%s” stopped: %s", self.name, name, error if isinstance(error, CodeError) else type(error).__name__)
                self.say("That did not work")
            self.changed.set()

        task = self.hass.async_create_task(work(), f"stillpanel program {name}", eager_start=False)
        task.add_done_callback(ended)
        await asyncio.wait([task], timeout=CALL_S)
        await asyncio.sleep(0)
        return not task.done() or not task.cancelled() and task.exception() is None

    def show(self, wish: dict[str, Any]) -> None:
        """Turn to a page, open a window, set variables or show a message, for the service stillpanel.show."""
        if wish.get("back"):
            self.state = self.state.before()
        if page := wish.get("page"):
            self.turn_to(page, {})
        if wish.get("close"):
            self.state.window = None
        if window := wish.get("window"):
            if not (there := self.page(window)) or not there.get("window"):
                raise CodeError(f"There is no window “{window[:30]}”.")
            self.state.window = {"kind": "code", "page": window, "vars": {}}
        if values := wish.get("vars"):
            self.put(values)
        if "say" in wish:
            self.say(wish["say"])
        if wish.get("remember"):
            for key, value in wish["remember"].items():
                self.notes[key] = (value, time.monotonic() + wish.get("seconds", 8))
        self.touched = time.monotonic()
        self.changed.set()

    async def right_pin(self, typed: str) -> str:
        """Check the PIN of this reader; after five wrong ones it waits, each time longer."""
        now = time.monotonic()
        if now < self.wait_until:
            minutes = math.ceil((self.wait_until - now) / 60)
            return f"Too many tries. Wait {minutes} minutes." if minutes > 1 else "Too many tries. Wait a minute."
        if await self.hub.pin_is(self.panel, typed):
            self.wrong = 0
            return ""
        self.wrong += 1
        if self.wrong % TRIES == 0:
            pause = min(900, 60 * 2 ** (self.wrong // TRIES - 1))
            self.wait_until = now + pause
            _LOGGER.warning("%s: %s wrong PINs, the next one is taken in %s s", self.panel["name"], self.wrong, pause)
        return "Wrong PIN"

    # ---- the page

    async def _draw(self, patience: float | None = None) -> None:
        """Draw the page; a new number only when it looks different."""
        settings, now = self.panel["settings"], time.monotonic()
        idle = now - self.touched
        if self.state.window and idle > WINDOW_S * (3 if self.state.window["kind"] == "keys" else 1):
            self.state.window = None
        if settings["home_after"] and idle > settings["home_after"] * 60 and self.state.home():
            self.fresh = self.fresh or settings["clear_tabs"]
        if settings["clear_every"] and now - self.cleared > settings["clear_every"] * 60:
            self.fresh = True
        cards = self.cards()
        self.watched = {entity for card in cards for entity in card["entities"]}
        self.facts = await self.hub.home.facts(cards, self.state.window, patience, self.state.view)
        self.facts.off, self.facts.light = self.hidden, self.light
        self.watched |= set(self.facts.things)
        await self.run_code(screen_for(self.panel["device"], self.layout["position"]), patience)
        sheets = self.state.sheets
        self.domains = {domain for sheet in sheets.values() for domain in sheet.domains}
        self.keys = {key for sheet in sheets.values() for key in sheet.keys}
        self.watched |= {entity for sheet in sheets.values() for entity in sheet.entities}
        name = sheets["window"].name if "window" in sheets else " ".join(dict.fromkeys(sheet.name for sheet in sheets.values())) or None
        if name != self.shown_name:
            self.fresh, self.shown_name = self.fresh or settings["clear_tabs"], name
        device, position, layout, state, facts = self.panel["device"], self.layout["position"], self.layout, self.state, self.facts
        screen = screen_for(device, position)
        former, position_turned = self.image, position == "side" and can_turn(device)

        def work() -> tuple[Image.Image, list[draw.Area], bool]:
            with draw.LOCK:
                try:
                    canvas = compose(layout, screen, facts, state)
                except Exception:
                    _LOGGER.exception("A page of %s cannot be drawn", self.panel["name"])
                    canvas = message(screen, "This page cannot be drawn", "The log of Home Assistant says why. Change the page in the editor.")
                image, areas = canvas.picture(), canvas.areas
            if position_turned:
                image, areas = turned(image, areas)
            return image, areas, former is None or image.size != former.size or image.tobytes() != former.tobytes()

        image, areas, other = await self.hub.hass.async_add_executor_job(work)
        view = (layout, state, state.tab, state.window, state.view.pages.get("room", 0) if state.area else 0)
        same, self.view = self._as(view), view
        fresh = self.fresh and layout is self.layout  # saved while it was drawn: the next picture is the fresh one
        if not same:
            self.before = []
        if other or areas != self.areas or fresh:
            self.before = self.areas if same else []
            self.areas, self.image = areas, image
            self.seq += 1
            if fresh:
                self.fresh, self.clear_from, self.cleared = False, self.seq, now

    def _as(self, view: tuple[Any, ...]) -> bool:
        """Tell whether this is the layout, tab and window of the last picture."""
        return len(view) == len(self.view) and all(a is b for a, b in zip(view, self.view, strict=True))

    def _find(self, touch: str) -> draw.Area | None:
        """Return the place that was touched, also when a value changed at that very moment. Another tab, window or layout has no old places."""
        if self.layout is not (self.view[0] if self.view else None):
            return None  # saved a moment ago and not drawn yet
        return next((area for areas in (self.areas, self.before) for area in areas if area.id == touch), None)

    async def answer(self, have: int, touch: str | None, key: str | None = None, at_once: bool = False) -> dict[str, Any]:
        """Return the page: at once after a touch or when asked to, else when it changes or after a while."""
        self.turn += 1
        mine, key, until = self.turn, key or self.panel["key"], time.monotonic() + (0 if at_once else WAIT_S)
        self.seen = time.monotonic()
        self.changed.set()
        if touch:
            async with self.lock:
                self.still(key)
                self.touched = time.monotonic()
                area = self._find(touch)
                if area and self.facts:
                    was = self.state.tab, self.state.area
                    try:
                        await self.tap(area.action)
                    except CodeError as err:
                        self.say(str(err))
                    if (self.state.tab, self.state.area) != was:
                        self.fresh = self.fresh or self.panel["settings"]["clear_tabs"]
                await self._draw(TOUCH_S)
                self.still(key)
                return await self._answer(have)
        while True:
            self.changed.clear()
            await self._ready(mine)
            async with self.lock:
                if self.turn == mine:
                    await self._draw(TOUCH_S)
                self.still(key)
                if self.turn != mine:
                    return self._replaced(have)
                if self.seq != have:
                    out = await self._answer(have)
                    self.still(key)
                    return out if self.turn == mine else self._replaced(have)
            now = dt_util.now()
            minute = (now.replace(second=0, microsecond=0) + timedelta(minutes=1) - now).total_seconds() + 0.05
            left = until - time.monotonic()
            if left <= 0:
                return self._same(have)
            try:
                async with asyncio.timeout(min(left, minute, 21, self.wakes())):
                    await self.changed.wait()
                await asyncio.sleep(0.12)  # several changes often come together
            except TimeoutError:
                pass
            self.still(key)
            if self.turn != mine:
                return self._replaced(have)
            self.seen = time.monotonic()

    async def _ready(self, mine: int) -> None:
        """Fetch what the page needs before the lock is taken, so that a touch never waits behind a slow calendar."""
        task = self.hub.hass.async_create_background_task(self.hub.home.facts(self.cards(), self.state.window, None, self.state.view), "stillpanel looks")
        while self.turn == mine and not task.done():
            await asyncio.wait([task], timeout=0.25)
        if not task.cancel() and not task.cancelled():
            task.exception()

    def still(self, key: str) -> None:
        """Stop a question whose key is of no use any more."""
        if self.panel["key"] != key or self.hub.panels.get(self.id) is not self.panel:
            raise Gone

    def _same(self, have: int) -> dict[str, Any]:
        """Return the answer for a picture that stays."""
        return {"seq": have, "light": self.glow() if self.light else light.levels(self.hub.hass, self.panel["settings"]["light"]), "full": False, "areas": None, "parts": []}

    def _replaced(self, have: int) -> dict[str, Any]:
        """Return the answer for a question that a newer one replaced."""
        return {**self._same(have), "replaced": True}

    async def _answer(self, have: int) -> dict[str, Any]:
        """Return what the reader needs to get from the picture it holds to the present one."""
        assert self.image is not None
        out = self._same(self.seq)
        if have == self.seq:
            return out
        image, (width, height) = self.image, self.image.size
        known = self.sent.get(have)
        out["full"] = known is None or known.size != self.image.size or have < self.clear_from
        boxes = [(0, 0, width, height)] if known is None or out["full"] else await self.hub.hass.async_add_executor_job(draw.changes, known, image)
        out["parts"] = [(x, y, w, h, image.crop((x, y, x + w, y + h))) for x, y, w, h in boxes]
        out["areas"] = self.areas
        self.sent[self.seq] = self.image  # the last few: an answer may get lost when a touch overtakes it
        for old in sorted(self.sent)[:-4]:
            del self.sent[old]
        return out


def turned(image: Image.Image, areas: list[draw.Area]) -> tuple[Image.Image, list[draw.Area]]:
    """Return a page for a reader that hangs on its side, its right edge up."""
    high = image.height
    return image.transpose(Image.Transpose.ROTATE_270), [draw.Area(a.id, high - a.y - a.h, a.x, a.h, a.w, a.r, a.press, a.action) for a in areas]
