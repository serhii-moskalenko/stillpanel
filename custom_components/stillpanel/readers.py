"""The readers Stillpanel knows: their screens, and what is known to work.

Sizes are those of the makers' data sheets. Which model has a touch screen, a light and colours was compared with the
list of devices of KOReader. A reader that is missing here works too: its owner types the size of its screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot
import re
from typing import Any


@dataclass(frozen=True)
class Model:
    """A PocketBook with a touch screen."""

    number: str
    name: str
    width: int
    height: int
    dpi: int
    light: bool = True
    colour: bool = False
    tested: bool = False
    """Somebody has it on the wall. Everything else follows from the data sheet and the tests with its system library."""

    @property
    def title(self) -> str:
        """Return the name as people know it."""
        return f"PocketBook {self.number} {self.name}"

    @property
    def inches(self) -> float:
        """Return the diagonal."""
        return hypot(self.width, self.height) / self.dpi

    def public(self) -> dict[str, Any]:
        """Return it as the editor reads it."""
        return {"number": self.number, "name": self.name, "width": self.width, "height": self.height, "inches": round(self.inches, 1), "light": self.light, "colour": self.colour, "tested": self.tested}


_OLD, _USUAL, _FINE, _SEVEN, _PAD = (600, 800, 167), (758, 1024, 212), (1072, 1448, 300), (1264, 1680, 300), (1404, 1872, 300)
MODELS = {
    model.number: model
    for model in (
        Model("618", "Basic Lux 4", *_USUAL),
        Model("619", "Verse Lite", *_USUAL),
        Model("622", "Touch", *_OLD, light=False),
        Model("623", "Touch Lux", *_USUAL, tested=True),
        Model("624", "Basic Touch", *_OLD, light=False),
        Model("625", "Basic Touch 2", *_OLD, light=False),
        Model("626", "Touch Lux 2, Touch Lux 3", *_USUAL),
        Model("627", "Touch Lux 4", *_USUAL),
        Model("628", "Touch Lux 5", *_USUAL),
        Model("629", "Verse", *_USUAL),
        Model("630", "Sense", *_USUAL),
        Model("631", "Touch HD, Touch HD 2", *_FINE),
        Model("632", "Touch HD 3", *_FINE),
        Model("633", "Color", *_FINE, colour=True),
        Model("634", "Verse Pro", *_FINE),
        Model("634K3", "Verse Pro Color", *_FINE, colour=True),
        Model("635", "Verta", *_FINE),
        Model("635K3", "Verta Color", *_FINE, colour=True),
        Model("640", "Aqua", *_OLD, light=False),
        Model("641", "Aqua 2", *_USUAL),
        Model("650", "Ultra", *_USUAL),
        Model("700", "Era", *_SEVEN),
        Model("700K3", "Era Color", *_SEVEN, colour=True),
        Model("710", "Era Lite", *_SEVEN),
        Model("740", "InkPad 3", *_PAD),
        Model("740-2", "InkPad 3 Pro", *_PAD),
        Model("741", "InkPad Color", *_PAD, colour=True),
        Model("743C", "InkPad Color 2", *_PAD, colour=True),
        Model("743G", "InkPad 4", *_PAD),
        Model("743K3", "InkPad Color 3", *_PAD, colour=True),
        Model("801", "Color Lux", 600, 800, 125, colour=True),
        Model("840", "InkPad, InkPad 2", 1200, 1600, 250),
        Model("970", "InkPad Lite", 825, 1200, 150),
        Model("1030", "InkPad One", 1404, 1872, 227),
        Model("1040", "InkPad X", 1404, 1872, 227),
        Model("5084", "Q", 788, 1576, 302),
    )
}
NO_TOUCH = {"515": "Mini", "606": "Basic 4", "611": "Basic", "613": "Basic New", "614": "Basic 2, Basic 3", "615": "Basic Lux", "616": "Basic Lux 2", "617": "Basic Lux 3"}
"""A page needs a finger, so these cannot be a panel."""


def find(told: str) -> Model | None:
    """Return the model that a reader names: “623”, “PocketBook 615 (PB615)”, “626(2)-TL3”, “Color Lux”."""
    text = told.upper()
    if "COLOR LUX" in text:
        return MODELS["801"]
    if "READER INKPAD" in text:
        return MODELS["840"]
    if not (number := re.search(r"\d{3,4}[A-Z0-9]*(?:-\d)?", text)):
        return None
    return MODELS.get({"740-3": "740-2"}.get(number[0], number[0]))
