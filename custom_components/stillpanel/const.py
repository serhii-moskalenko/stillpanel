"""Names and numbers used in several files."""

from typing import Final

DOMAIN: Final = "stillpanel"
VERSION: Final = "0.2.0"
READER_APP: Final = "0.1.0"
"""The version of the app in reader/."""
TITLE: Final = "Stillpanel"

READER_PAGE: Final = "/stillpanel-reader"
STATIC: Final = f"/stillpanel-files/{VERSION}"
"""Another address for every version, or a browser mixes old and new files."""

WAIT_S: Final = 25
"""How long a reader's question stays open when nothing changes."""

SEEN_S: Final = 75
"""A reader that asked nothing for this long counts as disconnected."""
