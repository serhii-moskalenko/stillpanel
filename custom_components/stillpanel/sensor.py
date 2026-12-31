"""The battery of a reader."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ReaderEntity, add_for_all
from .hub import StillpanelEntry


class Battery(ReaderEntity, SensorEntity):
    """What the reader says about its battery."""

    entity_description = SensorEntityDescription(key="battery", device_class=SensorDeviceClass.BATTERY, native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT, entity_category=EntityCategory.DIAGNOSTIC)

    @property
    def native_value(self) -> int | None:
        """Return the charge; a browser does not tell it."""
        return self.session.battery if self.session else None


async def async_setup_entry(hass: HomeAssistant, entry: StillpanelEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add one for every reader that is not a browser."""
    add_for_all(hass, entry, async_add_entities, lambda hub, panel_id: [Battery(hub, panel_id)] if hub.panels[panel_id]["device"]["kind"] != "browser" else [])
