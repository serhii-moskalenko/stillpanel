"""Stillpanel: an e-ink reader as a wall panel for Home Assistant.

The integration draws every page as a grey picture and sends it to the reader, which shows it and reports touches.
A reader holds no access to Home Assistant: only a key that opens its own page.

This file stays in memory for as long as Home Assistant runs. All others are loaded again when they changed on the disk,
so an update needs no restart of Home Assistant: a minute after it the integration reloads itself. When the new code
cannot be loaded, the old one goes on. Only a change of this file itself needs a restart. So keep it small.
"""

from __future__ import annotations

import ast
from datetime import timedelta
import importlib
import logging
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr, issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import DATA_COMPONENTS, DATA_MISSING_PLATFORMS

from . import run  # noqa: F401 - brings all the others

_LOGGER = logging.getLogger(__name__)
DOMAIN = "stillpanel"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
HERE = Path(__file__).parent
VIEWS = ("HelloView", "PageView", "ReaderView")
LOOK = timedelta(seconds=30)

type Marks = dict[str, tuple[int, int]]


def _marks() -> Marks:
    """Return size and time of every file: another set of them is another version."""
    out = {}
    for path in HERE.rglob("*"):
        if "__pycache__" not in path.parts and not path.name.startswith(".") and path.is_file():
            info = path.stat()
            out[str(path.relative_to(HERE))] = info.st_size, info.st_mtime_ns
    return out


def _loader() -> str:
    """Return the code of this file without its comments."""
    return ast.dump(ast.parse((HERE / "__init__.py").read_text("utf-8")))


class Code:
    """The code that is loaded, and what the disk looked like then."""

    marks: Marks = _marks()
    loader: str = _loader()
    seen: Marks | None = None
    """What the last look found, while files are still being written."""


def _now(name: str) -> ModuleType:
    """Return a module of the version that runs."""
    return sys.modules[f"{__name__}.{name}"]


def _own() -> dict[str, ModuleType]:
    return {name: module for name, module in sys.modules.items() if name.startswith(f"{__name__}.")}


def _put(modules: dict[str, ModuleType]) -> None:
    """Make these the modules of the package, and no others."""
    package = sys.modules[__name__]
    for name in _own():
        del sys.modules[name]
        package.__dict__.pop(name.rpartition(".")[2], None)  # or "from . import x" would find the old one
    for name, module in modules.items():
        sys.modules[name] = module
        setattr(package, name.rpartition(".")[2], module)


def _load() -> str:
    """Load all files again. Returns what is wrong; then the old code is back."""
    old = _own()
    try:
        importlib.invalidate_caches()
        _put({})
        for path in sorted(HERE.glob("*.py")):
            if path.stem != "__init__":
                importlib.import_module(f"{__name__}.{path.stem}")
        if not all(hasattr(_now("http"), view) for view in VIEWS):
            return "http.py is incomplete"  # the finally below brings the old code back
        old = _own()
    except Exception as err:  # noqa: BLE001 - whatever is wrong with the new files, the panel on the wall goes on
        return f"{type(err).__name__}: {err}"
    finally:
        _put(old)
    return ""


async def _renew(hass: HomeAssistant) -> None:
    """Take over the files on the disk when they are others than the loaded ones. Nothing of Stillpanel runs now."""
    marks = await hass.async_add_executor_job(_marks)
    if marks == Code.marks:
        return
    trouble = await hass.async_add_import_executor_job(_load)
    Code.marks = marks  # also when it failed: the same files would fail again
    if not trouble:
        for cache in (hass.data[DATA_COMPONENTS], hass.data[DATA_MISSING_PLATFORMS]):
            for name in [name for name in cache if name.startswith(f"{DOMAIN}.")]:
                del cache[name]
        if await hass.async_add_executor_job(_loader) != Code.loader:
            trouble = "the part that loads the others changed"
    if trouble:
        _LOGGER.warning("The new version needs a restart of Home Assistant: %s", trouble)
        ir.async_create_issue(hass, DOMAIN, "restart", is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key="restart")
    else:
        _LOGGER.info("Took over version %s without a restart", _now("const").VERSION)
        ir.async_delete_issue(hass, DOMAIN, "restart")


class Door(HomeAssistantView):
    """An address for readers. Home Assistant keeps it for good, so it only passes on to the code that runs."""

    requires_auth = False

    def __init__(self, view: str) -> None:
        """Take address and methods from a view of http.py."""
        kind = getattr(_now("http"), view)
        self.url, self.name = kind.url, kind.name
        for method in ("get", "post"):
            if hasattr(kind, method):
                setattr(self, method, self._way(view, method))

    @staticmethod
    def _way(view: str, method: str) -> Any:
        async def through(request: web.Request) -> web.StreamResponse:
            if (http := sys.modules.get(f"{__name__}.http")) is None or not hasattr(http, view):
                raise web.HTTPServiceUnavailable  # it is being loaded
            return await getattr(getattr(http, view)(), method)(request)

        return through


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Open the addresses that live as long as Home Assistant itself."""
    for view in VIEWS:
        hass.http.register_view(Door(view))
    await _now("run").register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Any]) -> bool:
    """Open the readers with the newest code, and watch for a newer one."""
    await _renew(hass)
    await _now("run").register(hass)

    def changed() -> bool:
        """Tell whether another version lies there, complete: two looks found the same."""
        try:
            if (HERE / "manifest.json").stat().st_mtime_ns == Code.marks.get("manifest.json", (0, 0))[1]:
                return False
            marks = _marks()
        except OSError:  # it is just being replaced
            return False
        same, Code.seen = marks == Code.seen, marks
        return same and marks != Code.marks

    async def look(_now: Any) -> None:
        if await hass.async_add_executor_job(changed):
            hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(async_track_time_interval(hass, look, LOOK))
    return bool(await _now("run").start(hass, entry))


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Any]) -> bool:
    """Close everything."""
    return bool(await _now("run").stop(hass, entry))


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Forget all readers and pages."""
    await _now("run").remove(hass, entry)


async def async_remove_config_entry_device(hass: HomeAssistant, entry: ConfigEntry[Any], device: dr.DeviceEntry) -> bool:
    """Forget a reader that was deleted on the page of its device."""
    return bool(await _now("run").remove_reader(hass, entry, device))
