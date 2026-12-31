"""Whether a reader is connected."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ReaderEntity, add_for_all
from .hub import StillpanelEntry


class Connected(ReaderEntity, BinarySensorEntity):
    """On while the reader asks for its page."""

    entity_description = BinarySensorEntityDescription(key="connected", device_class=BinarySensorDeviceClass.CONNECTIVITY, entity_category=EntityCategory.DIAGNOSTIC)

    @property
    def is_on(self) -> bool:
        """Return whether it asked lately."""
        return self.session is not None and self.session.online


async def async_setup_entry(hass: HomeAssistant, entry: StillpanelEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add one for every reader."""
    add_for_all(hass, entry, async_add_entities, lambda hub, panel_id: [Connected(hub, panel_id)])
