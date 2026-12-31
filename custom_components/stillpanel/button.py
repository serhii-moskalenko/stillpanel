"""Draws the screen of a reader afresh."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ReaderEntity, add_for_all
from .hub import StillpanelEntry


class Refresh(ReaderEntity, ButtonEntity):
    """Clears shadows on the e-ink."""

    entity_description = ButtonEntityDescription(key="refresh", translation_key="refresh", entity_category=EntityCategory.CONFIG)

    async def async_press(self) -> None:
        """Draw everything again."""
        if self.session:
            self.session.poke(clear=True)


async def async_setup_entry(hass: HomeAssistant, entry: StillpanelEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add one for every reader."""
    add_for_all(hass, entry, async_add_entities, lambda hub, panel_id: [Refresh(hub, panel_id)])
