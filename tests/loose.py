"""Loads the drawing part of the integration without Home Assistant."""

import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).parent.parent / "custom_components" / "stillpanel"


def load(name: str):
    """Return one module of the integration."""
    if "stillpanel_loose" not in sys.modules:
        spec = importlib.util.spec_from_loader("stillpanel_loose", None, is_package=True)
        package = importlib.util.module_from_spec(spec)
        package.__path__ = [str(HERE)]
        sys.modules["stillpanel_loose"] = package
    return importlib.import_module(f"stillpanel_loose.{name}")
