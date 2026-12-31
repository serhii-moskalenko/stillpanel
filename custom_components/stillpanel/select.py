"""Which dashboard a reader shows."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ReaderEntity, add_for_all
from .hub import StillpanelEntry


class Dashboard(ReaderEntity, SelectEntity):
    """Changes the dashboard, by hand or from an automation."""

    entity_description = SelectEntityDescription(key="dashboard", translation_key="dashboard")

    @property
    def options(self) -> list[str]:
        """Return the names of the saved dashboards."""
        return [board["name"] for board in self.hub.panels[self.panel_id]["boards"].values()] if self.session else []

    @property
    def current_option(self) -> str | None:
        """Return the one on the screen."""
        if not self.session:
            return None
        panel = self.hub.panels[self.panel_id]
        return panel["boards"][panel["shown"]]["name"]

    async def async_select_option(self, option: str) -> None:
        """Show another one."""
        if self.session:
            boards = self.hub.panels[self.panel_id]["boards"]
            await self.hub.show_board(self.panel_id, next(key for key, board in boards.items() if board["name"] == option))


async def async_setup_entry(hass: HomeAssistant, entry: StillpanelEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add one for every reader."""
    add_for_all(hass, entry, async_add_entities, lambda hub, panel_id: [Dashboard(hub, panel_id)])
