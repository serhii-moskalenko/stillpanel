"""What the entities of a reader have in common."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .hub import SIGNAL_CHANGED, SIGNAL_NEW, Hub, StillpanelEntry


class ReaderEntity(Entity):
    """An entity of one reader."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: Hub, panel_id: str) -> None:
        """Belong to the device of the reader."""
        self.hub, self.panel_id = hub, panel_id
        self._attr_unique_id = f"{panel_id}_{self.entity_description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, panel_id)})

    @property
    def session(self) -> Any:
        """Return the session, None once the reader is removed."""
        return self.hub.sessions.get(self.panel_id)

    @property
    def available(self) -> bool:
        """Tell whether the reader still exists."""
        return self.session is not None

    async def async_added_to_hass(self) -> None:
        """Follow the news of the reader."""

        @callback
        def news(panel_id: str | None) -> None:
            if panel_id == self.panel_id:
                self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_CHANGED, news))


def add_for_all(hass: HomeAssistant, entry: StillpanelEntry, add: AddConfigEntryEntitiesCallback, make: Callable[[Hub, str], list[Entity]]) -> None:
    """Add the entities of every reader, also of those that come later."""
    hub = entry.runtime_data

    @callback
    def new(panel_id: str) -> None:
        add(make(hub, panel_id))

    for panel_id in hub.panels:
        new(panel_id)
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_NEW, new))
