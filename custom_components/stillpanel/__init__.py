"""Stillpanel: an e-ink reader as a wall panel for Home Assistant.

The integration draws every page as a grey picture and sends it to the reader, which shows it and reports touches.
A reader holds no access to Home Assistant: only a key that opens its own page.
"""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from . import api
from .code import plain
from .const import DOMAIN, STATIC, TITLE
from .http import HelloView, PageView, ReaderView, running
from .hub import Hub, StillpanelEntry
from .model import LayoutError
from .session import RUNNING

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SELECT, Platform.SENSOR]


SHOW = vol.Schema(
    {
        vol.Optional("reader"): cv.string,
        vol.Optional("page"): cv.string,
        vol.Optional("window"): cv.string,
        vol.Optional("vars"): dict,
        vol.Optional("say"): cv.string,
        vol.Optional("back"): cv.boolean,
        vol.Optional("close"): cv.boolean,
        vol.Optional("remember"): dict,
        vol.Optional("seconds", default=8): vol.All(vol.Coerce(float), vol.Range(1, 86400)),
    }
)


async def _show(call: ServiceCall) -> None:
    """Turn a reader to a page, or tell it something."""
    hub, reader = running(call.hass), call.data.get("reader")
    session = RUNNING.get() if reader is None else None
    if hub and reader is not None:
        device = dr.async_get(call.hass).async_get(reader)
        ids = {one for domain, one in device.identifiers if domain == DOMAIN} if device else {reader}
        session = next((one for key, one in hub.sessions.items() if key in ids or one.name == reader), None)
    if session is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_possible", translation_placeholders={"reason": "No such reader."})
    try:
        session.show(plain(dict(call.data)))
    except LayoutError as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_possible", translation_placeholders={"reason": str(err)}) from err


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what lives as long as Home Assistant itself."""
    for view in (HelloView, PageView, ReaderView):
        hass.http.register_view(view())
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC, str(Path(__file__).parent / "frontend"), cache_headers=False)])
    api.register(hass)
    hass.services.async_register(DOMAIN, "show", _show, SHOW)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: StillpanelEntry) -> bool:
    """Open the readers and show the editor in the sidebar."""
    entry.runtime_data = hub = Hub(hass, entry)
    await hub.start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await panel_custom.async_register_panel(
        hass, frontend_url_path=DOMAIN, webcomponent_name="stillpanel-app", sidebar_title=TITLE, sidebar_icon="mdi:tablet-dashboard", module_url=f"{STATIC}/app.js", require_admin=True, config_panel_domain=DOMAIN
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: StillpanelEntry) -> bool:
    """Close everything."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.stop()
    frontend.async_remove_panel(hass, DOMAIN)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: StillpanelEntry) -> None:
    """Forget all readers and pages."""
    await Store(hass, 1, DOMAIN).async_remove()


async def async_remove_config_entry_device(hass: HomeAssistant, entry: StillpanelEntry, device: dr.DeviceEntry) -> bool:
    """Forget a reader that was deleted on the page of its device."""
    for domain, panel_id in device.identifiers:
        if domain == DOMAIN:
            await entry.runtime_data.remove(panel_id, device_too=False)
    return True
