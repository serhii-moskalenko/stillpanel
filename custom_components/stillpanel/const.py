"""Names and numbers used in several files."""

import hashlib
from pathlib import Path
from typing import Final

DOMAIN: Final = "stillpanel"
VERSION: Final = "0.2.0"
READER_APP: Final = "0.2.0"
"""The version of the app in reader/."""
TITLE: Final = "Stillpanel"



def _build() -> str:
    """Return a mark of all files: the branch develop changes many times under the same version."""
    mark, here = hashlib.sha256(), Path(__file__).parent
    for path in sorted((*here.glob("*.py"), *here.glob("frontend/*"))):
        mark.update(path.read_bytes())
    return mark.hexdigest()[:8]


BUILD: Final = _build()
STATIC: Final = f"/stillpanel-files/{VERSION}-{BUILD}"
"""Another address for every build, or a browser mixes old and new files."""

WAIT_S: Final = 25
"""How long a reader's question stays open when nothing changes."""

SEEN_S: Final = 75
"""A reader that asked nothing for this long counts as disconnected."""
